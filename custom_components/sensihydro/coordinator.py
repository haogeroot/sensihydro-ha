"""DataUpdateCoordinator for the Sensi Hydro cloud API."""
from __future__ import annotations

import logging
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
    DOMAIN,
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

    async def async_device_set_flags(
        self, device_id: str, flags: tuple[bool, bool, bool]
    ) -> Any:
        """Set the (eco, silent, boost) combination on the host."""
        from .const import FLAGS_TO_DEVICE_MODE

        mode = FLAGS_TO_DEVICE_MODE.get(flags)
        if mode is None:
            raise SensiHydroApiError("无效的运行模式组合")
        result = await self.api.async_device_update_mode(device_id, mode)
        await self.async_request_refresh()
        return result
