"""Button: one-key all-off for a host."""
from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import SensiHydroConfigEntry
from .entity import SensiHydroEntity, handle_api_errors


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SensiHydroConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data.coordinator
    async_add_entities(
        SensiHydroAllOffButton(coordinator, device_id)
        for device_id in coordinator.data.devices
    )


class SensiHydroAllOffButton(SensiHydroEntity, ButtonEntity):
    """Turn off the whole system (all indoor units), like the app's 一键关机."""

    _attr_translation_key = "all_off"
    _attr_icon = "mdi:power-off"

    def __init__(self, coordinator, device_id: str) -> None:
        super().__init__(coordinator, device_id)
        self._attr_unique_id = f"sensihydro_all_off_{device_id}"

    @property
    def available(self) -> bool:
        return super().available and self.host_online

    @handle_api_errors
    async def async_press(self) -> None:
        dev = self.device
        if dev is None or dev.get("status") != 1:
            raise HomeAssistantError("设备当前未开机,无需一键关机")
        await self.coordinator.async_device_all_off(self.device_id)
