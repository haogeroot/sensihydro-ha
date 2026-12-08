"""Number entity: exact fan gear of an indoor unit."""
from __future__ import annotations

from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import SensiHydroConfigEntry
from .const import MODIFY_WIND, UNIT_MODE_FAN
from .coordinator import SensiHydroCoordinator
from .entity import SensiHydroUnitEntity, handle_api_errors


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SensiHydroConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data.coordinator
    async_add_entities(
        SensiHydroFanGearNumber(coordinator, unit["deviceId"], unit_id)
        for unit_id, unit in coordinator.data.units.items()
    )


class SensiHydroFanGearNumber(SensiHydroUnitEntity, NumberEntity):
    """Fan gear slider (DC 1-10, AC 0/1-3 or 1-5)."""

    _attr_translation_key = "fan_gear"
    _attr_icon = "mdi:fan"
    _attr_mode = NumberMode.SLIDER
    _attr_native_step = 1

    def __init__(
        self, coordinator: SensiHydroCoordinator, device_id: str, unit_id: str
    ) -> None:
        super().__init__(coordinator, device_id, unit_id)
        self._attr_unique_id = f"sensihydro_fan_gear_{unit_id}"

    def _range(self) -> tuple[int, int]:
        unit = self.unit or {}
        if unit.get("alternatingFlag") == "1":
            max_gear = 5 if unit.get("alternatingMaxGear") == "1" else 3
            min_gear = 0 if unit.get("minGear") == "0" else 1
        else:
            min_gear, max_gear = 1, 10
        return min_gear, max_gear

    @property
    def native_min_value(self) -> float:
        return self._range()[0]

    @property
    def native_max_value(self) -> float:
        return self._range()[1]

    @property
    def available(self) -> bool:
        return (
            super().available
            and self.host_online
            and self.unit_on
            and (self.unit or {}).get("mode") != UNIT_MODE_FAN
        )

    @property
    def native_value(self) -> float | None:
        unit = self.unit or {}
        try:
            return float(unit.get("windSpeed"))
        except (TypeError, ValueError):
            return None

    @handle_api_errors
    async def async_set_native_value(self, value: float) -> None:
        await self.coordinator.async_update_unit(
            self.unit_id,
            MODIFY_WIND,
            windSpeed=int(value),
            windModel="0",
        )
