"""Base entities for the Sensi Hydro integration."""
from __future__ import annotations

from collections.abc import Awaitable, Callable
from functools import wraps
from typing import Any, Concatenate

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .api import SensiHydroApiError, SensiHydroAuthError
from .const import DOMAIN, MANUFACTURER
from .coordinator import SensiHydroCoordinator

# HA 2026.12 made DeviceInfo a dataclass and replaced the deprecated
# `via_device` identifier tuple with `via_device_id` (a registry device id;
# the old key stops working in 2027.8). Support both APIs.
_HAS_VIA_DEVICE_ID = "via_device_id" in getattr(DeviceInfo, "__annotations__", {})


def via_host_kwargs(
    hass: HomeAssistant | None, host_serial: str, config_entry_id: str | None = None
) -> dict[str, Any]:
    """Return DeviceInfo kwargs linking a child device to its host device."""
    if _HAS_VIA_DEVICE_ID:
        if hass is None:
            return {}
        reg = dr.async_get(hass)
        identifier = (DOMAIN, f"host_{host_serial}")
        # HA 2026.12 also deprecated identifier lookup via async_get_device;
        # use the per-config-entry scoped lookup when available.
        if config_entry_id is not None and hasattr(
            reg, "async_get_device_by_identifier"
        ):
            host = reg.async_get_device_by_identifier(identifier, config_entry_id)
        else:
            host = reg.async_get_device(identifiers={identifier})
        return {"via_device_id": host.id} if host is not None else {}
    return {"via_device": (DOMAIN, f"host_{host_serial}")}



def handle_api_errors[_EntityT: "SensiHydroEntity", **_P, _R](
    func: Callable[Concatenate[_EntityT, _P], Awaitable[_R]],
) -> Callable[Concatenate[_EntityT, _P], Awaitable[_R]]:
    """Translate API errors into HomeAssistantError (and start reauth on 998)."""

    @wraps(func)
    async def wrapper(self: _EntityT, *args: _P.args, **kwargs: _P.kwargs) -> _R:
        try:
            return await func(self, *args, **kwargs)
        except SensiHydroAuthError as err:
            self.coordinator.config_entry.async_start_reauth(self.hass)
            raise HomeAssistantError(f"登录已失效,请重新认证: {err}") from err
        except SensiHydroApiError as err:
            raise HomeAssistantError(str(err)) from err

    return wrapper


class SensiHydroEntity(CoordinatorEntity[SensiHydroCoordinator]):
    """Base entity attached to a host (outdoor unit)."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: SensiHydroCoordinator, device_id: str) -> None:
        super().__init__(coordinator)
        self.device_id = device_id

    @property
    def device(self) -> dict[str, Any] | None:
        """Return the current host snapshot."""
        if self.coordinator.data is None:
            return None
        return self.coordinator.data.devices.get(self.device_id)

    @property
    def available(self) -> bool:
        return super().available and self.device is not None

    @property
    def host_online(self) -> bool:
        dev = self.device
        return dev is not None and dev.get("status") != 2

    @property
    def device_info(self) -> DeviceInfo:
        dev = self.device or {}
        serial = dev.get("serialno") or self.device_id
        return DeviceInfo(
            identifiers={(DOMAIN, f"host_{serial}")},
            name=dev.get("name") or f"Sensi Hydro {serial}",
            manufacturer=MANUFACTURER,
            model=dev.get("deviceType") or "Sensi Hydro 热泵机组",
            serial_number=dev.get("serialno"),
        )


class SensiHydroUnitEntity(SensiHydroEntity):
    """Base entity attached to an indoor unit (zone)."""

    def __init__(
        self, coordinator: SensiHydroCoordinator, device_id: str, unit_id: str
    ) -> None:
        super().__init__(coordinator, device_id)
        self.unit_id = unit_id

    @property
    def unit(self) -> dict[str, Any] | None:
        if self.coordinator.data is None:
            return None
        return self.coordinator.data.units.get(self.unit_id)

    @property
    def available(self) -> bool:
        return super().available and self.unit is not None

    @property
    def unit_on(self) -> bool:
        unit = self.unit
        return unit is not None and unit.get("status") == "1"

    @property
    def device_info(self) -> DeviceInfo:
        unit = self.unit or {}
        dev = self.device or {}
        serial = dev.get("serialno") or self.device_id
        return DeviceInfo(
            identifiers={(DOMAIN, f"unit_{self.unit_id}")},
            name=unit.get("name") or f"室内机 {self.unit_id}",
            manufacturer=MANUFACTURER,
            model="室内机 / 温控器",
            **via_host_kwargs(self.hass, serial, self.coordinator.config_entry.entry_id),
        )
