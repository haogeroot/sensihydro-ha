"""Binary sensors: host online/power, unit fault alarm."""
from __future__ import annotations

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import SensiHydroConfigEntry
from .entity import SensiHydroEntity, SensiHydroUnitEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SensiHydroConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data.coordinator
    entities: list[BinarySensorEntity] = []
    for device_id in coordinator.data.devices:
        entities.append(SensiHydroOnlineSensor(coordinator, device_id))
        entities.append(SensiHydroPowerSensor(coordinator, device_id))
    for unit_id, unit in coordinator.data.units.items():
        entities.append(
            SensiHydroUnitFaultSensor(coordinator, unit["deviceId"], unit_id)
        )
    async_add_entities(entities)


class SensiHydroOnlineSensor(SensiHydroEntity, BinarySensorEntity):
    """DTU online (device status 2 = offline)."""

    _attr_translation_key = "online"
    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY

    def __init__(self, coordinator, device_id: str) -> None:
        super().__init__(coordinator, device_id)
        self._attr_unique_id = f"sensihydro_online_{device_id}"

    @property
    def is_on(self) -> bool | None:
        dev = self.device
        return None if dev is None else dev.get("status") != 2


class SensiHydroPowerSensor(SensiHydroEntity, BinarySensorEntity):
    """Host running state (status 1 = running)."""

    _attr_translation_key = "power"
    _attr_device_class = BinarySensorDeviceClass.POWER

    def __init__(self, coordinator, device_id: str) -> None:
        super().__init__(coordinator, device_id)
        self._attr_unique_id = f"sensihydro_power_{device_id}"

    @property
    def is_on(self) -> bool | None:
        dev = self.device
        return None if dev is None else dev.get("status") == 1


class SensiHydroUnitFaultSensor(SensiHydroUnitEntity, BinarySensorEntity):
    """Unit fault alarm (connectFlg == 1 shows the alarm icon in the app)."""

    _attr_translation_key = "fault"
    _attr_device_class = BinarySensorDeviceClass.PROBLEM

    def __init__(self, coordinator, device_id: str, unit_id: str) -> None:
        super().__init__(coordinator, device_id, unit_id)
        self._attr_unique_id = f"sensihydro_fault_{unit_id}"

    @property
    def is_on(self) -> bool | None:
        unit = self.unit
        return None if unit is None else unit.get("connectFlg") == "1"
