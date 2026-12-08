"""DataUpdateCoordinator for the Sensi Hydro cloud API."""
from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import SensiHydroApiClient, SensiHydroApiError, SensiHydroAuthError
from .const import (
    CONF_ENABLE_PARAMS,
    CONF_SCAN_INTERVAL,
    DEFAULT_ENABLE_PARAMS,
    DEFAULT_SCAN_INTERVAL,
    DEVICE_MODE_TO_FLAGS,
    DOMAIN,
    FLAGS_TO_DEVICE_MODE,
)

_LOGGER = logging.getLogger(__name__)


@dataclass
class SensiHydroData:
    """Normalized snapshot of the whole account."""

    devices: dict[str, dict[str, Any]] = field(default_factory=dict)
    units: dict[str, dict[str, Any]] = field(default_factory=dict)
    device_units: dict[str, list[str]] = field(default_factory=dict)
    # serialno -> raw customservice/selectConfigById payload
    params: dict[str, dict[str, Any]] = field(default_factory=dict)


def _as_str(value: Any, default: str = "") -> str:
    return default if value is None else str(value)


def _normalize_device(dev: dict[str, Any]) -> dict[str, Any]:
    dev["id"] = _as_str(dev.get("id"))
    dev["serialno"] = _as_str(dev.get("serialno"))
    try:
        dev["status"] = int(dev.get("status", 2))
    except (TypeError, ValueError):
        dev["status"] = 2
    dev["mode"] = _as_str(dev.get("mode"))
    dev["deviceMode"] = _as_str(dev.get("deviceMode"), "0")
    return dev


def _normalize_unit(unit: dict[str, Any]) -> dict[str, Any]:
    unit["id"] = _as_str(unit.get("id"))
    for key in ("status", "mode", "sleep", "windModel", "connectFlg",
                "alternatingFlag", "alternatingMaxGear", "minGear"):
        if key in unit and unit[key] is not None:
            unit[key] = str(unit[key])
    return unit


class SensiHydroCoordinator(DataUpdateCoordinator[SensiHydroData]):
    """Poll device list + unit lists (+ running parameters)."""

    config_entry: ConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        api: SensiHydroApiClient,
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            config_entry=entry,
            update_interval=timedelta(
                seconds=entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)
            ),
        )
        self.api = api
        self.enable_params = entry.options.get(CONF_ENABLE_PARAMS, DEFAULT_ENABLE_PARAMS)
        # Serialize host flag read-modify-write and keep optimistic state so
        # rapid consecutive toggles (eco/silent/boost) combine correctly even
        # before the next polling refresh lands.
        self._flag_lock = asyncio.Lock()
        self._pending_flags: dict[str, tuple[tuple[bool, bool, bool], float]] = {}

    async def _async_update_data(self) -> SensiHydroData:
        try:
            return await self._fetch()
        except SensiHydroAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except SensiHydroApiError as err:
            raise UpdateFailed(str(err)) from err

    async def _fetch(self) -> SensiHydroData:
        data = SensiHydroData()
        for raw_dev in await self.api.async_get_devices():
            dev = _normalize_device(dict(raw_dev))
            dev_id = dev["id"]
            if not dev_id:
                continue
            data.devices[dev_id] = dev
            pending = self._pending_flags.get(dev_id)
            if (
                pending is not None
                and FLAGS_TO_DEVICE_MODE.get(pending[0]) == dev["deviceMode"]
            ):
                del self._pending_flags[dev_id]
            unit_ids: list[str] = []
            for raw_unit in await self.api.async_get_units(dev_id):
                unit = _normalize_unit(dict(raw_unit))
                unit_id = unit["id"]
                if not unit_id:
                    continue
                unit["deviceId"] = dev_id
                unit["deviceSerialno"] = dev["serialno"]
                data.units[unit_id] = unit
                unit_ids.append(unit_id)
            data.device_units[dev_id] = unit_ids

            if self.enable_params and dev["serialno"]:
                try:
                    data.params[dev["serialno"]] = await self.api.async_get_device_params(
                        dev["serialno"]
                    )
                except SensiHydroAuthError:
                    raise
                except SensiHydroApiError as err:
                    # Parameter endpoint is auxiliary; keep last good values.
                    _LOGGER.debug("参数查询失败 %s: %s", dev["serialno"], err)
                    if self.data and dev["serialno"] in self.data.params:
                        data.params[dev["serialno"]] = self.data.params[dev["serialno"]]
        return data

    # ---- command helpers -------------------------------------------------

    async def async_update_unit(
        self, unit_id: str, modify_val: int, **fields: Any
    ) -> Any:
        """Send unit/update for a unit and refresh afterwards."""
        unit = (self.data.units if self.data else {}).get(unit_id)
        if unit is None:
            raise SensiHydroApiError("未找到该室内机,请刷新后重试")
        sequence = unit.get("sequence")
        if sequence is None:
            # Some firmwares only expose `sequence` on the detail endpoint.
            detail = await self.api.async_get_unit_detail(unit_id)
            sequence = detail.get("sequence")
        payload = {
            "id": unit_id,
            "deviceId": unit["deviceId"],
            "deviceSerialno": unit["deviceSerialno"],
            "sequence": sequence,
            "modifyVal": modify_val,
            **fields,
        }
        result = await self.api.async_update_unit(payload)
        await self.async_request_refresh()
        return result

    async def async_device_all_off(self, device_id: str) -> Any:
        """One-key off: send current status (1) and the server flips it."""
        dev = (self.data.devices if self.data else {}).get(device_id)
        if dev is None:
            raise SensiHydroApiError("未找到该设备,请刷新后重试")
        result = await self.api.async_device_toggle(device_id, dev["serialno"], 1)
        await self.async_request_refresh()
        return result

    def effective_flags(self, device_id: str) -> tuple[bool, bool, bool]:
        """Return host (eco, silent, boost) flags, preferring recent commands.

        Optimistic state expires after 30s or as soon as a poll confirms it,
        so the UI stays responsive without masking later external changes.
        """
        pending = self._pending_flags.get(device_id)
        if pending is not None:
            flags, ts = pending
            if time.monotonic() - ts < 30:
                return flags
            del self._pending_flags[device_id]
        dev = (self.data.devices if self.data else {}).get(device_id) or {}
        return DEVICE_MODE_TO_FLAGS.get(
            dev.get("deviceMode", "0"), (False, False, False)
        )

    async def async_device_set_flag(
        self, device_id: str, index: int, on: bool
    ) -> Any:
        """Set one host flag with a serialized read-modify-write.

        The cloud API takes a single combination code, so concurrent toggles
        must not read stale coordinator data and overwrite each other.
        """
        async with self._flag_lock:
            flags = list(self.effective_flags(device_id))
            flags[index] = on
            new_flags = tuple(flags)
            mode = FLAGS_TO_DEVICE_MODE.get(new_flags)
            if mode is None:
                raise SensiHydroApiError("无效的运行模式组合")
            result = await self.api.async_device_update_mode(device_id, mode)
            self._pending_flags[device_id] = (new_flags, time.monotonic())
        await self.async_request_refresh()
        return result
