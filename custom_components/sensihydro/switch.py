"""Switches: unit sleep mode + host eco/silent/boost flags."""
from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import SensiHydroConfigEntry
from .const import DEVICE_MODE_TO_FLAGS, MODIFY_SLEEP, UNIT_MODE_FAN
from .coordinator import SensiHydroCoordinator
from .entity import SensiHydroEntity, SensiHydroUnitEntity, handle_api_errors


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SensiHydroConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data.coordinator
    entities: list[SwitchEntity] = []
    for unit_id, unit in coordinator.data.units.items():
        entities.append(SensiHydroSleepSwitch(coordinator, unit["deviceId"], unit_id))
    for device_id in coordinator.data.devices:
        entities.extend(
            cls(coordinator, device_id)
            for cls in (
                SensiHydroEcoSwitch,
                SensiHydroSilentSwitch,
                SensiHydroBoostSwitch,
            )
        )
    async_add_entities(entities)


class SensiHydroSleepSwitch(SensiHydroUnitEntity, SwitchEntity):
    """Sleep mode of an indoor unit (only when on and not fan-only)."""

    _attr_translation_key = "sleep"
    _attr_icon = "mdi:power-sleep"

    def __init__(
        self, coordinator: SensiHydroCoordinator, device_id: str, unit_id: str
    ) -> None:
        super().__init__(coordinator, device_id, unit_id)
        self._attr_unique_id = f"sensihydro_sleep_{unit_id}"

    @property
    def available(self) -> bool:
        return (
            super().available
            and self.host_online
            and self.unit_on
            and (self.unit or {}).get("mode") != UNIT_MODE_FAN
        )

    @property
    def is_on(self) -> bool | None:
        unit = self.unit
        return None if unit is None else unit.get("sleep") == "1"

    @handle_api_errors
    async def async_turn_on(self, **kwargs: Any) -> None:
        await self.coordinator.async_update_unit(
            self.unit_id, MODIFY_SLEEP, sleep="1"
        )

    @handle_api_errors
    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.coordinator.async_update_unit(
            self.unit_id, MODIFY_SLEEP, sleep="0"
        )


class SensiHydroFlagSwitch(SensiHydroEntity, SwitchEntity):
    """Base for the host eco/silent/boost combination flags."""

    _flag_index: int = 0

    def __init__(self, coordinator: SensiHydroCoordinator, device_id: str) -> None:
        super().__init__(coordinator, device_id)
        self._attr_unique_id = (
            f"sensihydro_{self._attr_translation_key}_{device_id}"
        )

    @property
    def _flags(self) -> tuple[bool, bool, bool]:
        dev = self.device or {}
        return DEVICE_MODE_TO_FLAGS.get(dev.get("deviceMode", "0"), (False, False, False))

    @property
    def available(self) -> bool:
        return super().available and self.host_online

    @property
    def is_on(self) -> bool | None:
        if self.device is None:
            return None
        return self._flags[self._flag_index]

    async def _async_set(self, on: bool) -> None:
        flags = list(self._flags)
        flags[self._flag_index] = on
        await self.coordinator.async_device_set_flags(self.device_id, tuple(flags))

    @handle_api_errors
    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._async_set(True)

    @handle_api_errors
    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._async_set(False)


class SensiHydroEcoSwitch(SensiHydroFlagSwitch):
    """节能 (energy saving)."""

    _attr_translation_key = "eco"
    _attr_icon = "mdi:leaf"
    _flag_index = 0


class SensiHydroSilentSwitch(SensiHydroFlagSwitch):
    """静音 (quiet)."""

    _attr_translation_key = "silent"
    _attr_icon = "mdi:volume-off"
    _flag_index = 1


class SensiHydroBoostSwitch(SensiHydroFlagSwitch):
    """强热 (boost heating, only meaningful while heating)."""

    _attr_translation_key = "boost_heat"
    _attr_icon = "mdi:fire"
    _flag_index = 2

    @property
    def available(self) -> bool:
        dev = self.device or {}
        return super().available and dev.get("mode") == "2"
