"""Climate entities for Sensi Hydro indoor units (zones).

Mapping between the app's 6 unit modes and HA HVAC modes:
    0 冷风  -> cool
    1 送风  -> fan_only
    2 热风  -> heat  (preset none)
    3 地暖  -> heat  (preset floor_heat)
    4 热+暖 -> heat  (preset heat_floor)
    5 除湿  -> dry
Sleep is exposed as a separate switch entity.
"""
from __future__ import annotations

import logging
from typing import Any

from homeassistant.components.climate import (
    ATTR_TEMPERATURE,
    PRESET_NONE,
    ClimateEntity,
    ClimateEntityFeature,
    HVACMode,
)
from homeassistant.const import UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import SensiHydroConfigEntry
from .const import (
    MODIFY_MODE,
    MODIFY_STATUS,
    MODIFY_TEMPERATURE,
    MODIFY_WIND,
    PRESET_FLOOR_HEAT,
    PRESET_HEAT_FLOOR,
    TEMP_MAX,
    TEMP_MIN,
    TEMP_STEP,
    UNIT_MODE_COOL,
    UNIT_MODE_DRY,
    UNIT_MODE_FAN,
    UNIT_MODE_FLOOR,
    UNIT_MODE_HEAT,
    UNIT_MODE_HEAT_FLOOR,
)
from .coordinator import SensiHydroCoordinator
from .entity import SensiHydroUnitEntity, handle_api_errors

_LOGGER = logging.getLogger(__name__)

MODE_TO_HVAC = {
    UNIT_MODE_COOL: HVACMode.COOL,
    UNIT_MODE_FAN: HVACMode.FAN_ONLY,
    UNIT_MODE_HEAT: HVACMode.HEAT,
    UNIT_MODE_FLOOR: HVACMode.HEAT,
    UNIT_MODE_HEAT_FLOOR: HVACMode.HEAT,
    UNIT_MODE_DRY: HVACMode.DRY,
}
HVAC_TO_MODE = {
    HVACMode.COOL: UNIT_MODE_COOL,
    HVACMode.FAN_ONLY: UNIT_MODE_FAN,
    HVACMode.DRY: UNIT_MODE_DRY,
}


def _to_float(value: Any) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SensiHydroConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data.coordinator
    async_add_entities(
        SensiHydroClimate(coordinator, unit["deviceId"], unit_id)
        for unit_id, unit in coordinator.data.units.items()
    )


class SensiHydroClimate(SensiHydroUnitEntity, ClimateEntity):
    """One thermostat zone of the heat-pump system."""

    _attr_name = None
    # Enables entity translations for the custom preset names below
    # (floor_heat / heat_floor); the entity name still comes from the device.
    _attr_translation_key = "unit"
    _attr_target_temperature_step = TEMP_STEP
    _attr_min_temp = TEMP_MIN
    _attr_max_temp = TEMP_MAX
    _attr_hvac_modes = [
        HVACMode.OFF,
        HVACMode.COOL,
        HVACMode.HEAT,
        HVACMode.DRY,
        HVACMode.FAN_ONLY,
    ]
    _attr_preset_modes = [PRESET_NONE, PRESET_FLOOR_HEAT, PRESET_HEAT_FLOOR]
    _attr_supported_features = (
        ClimateEntityFeature.TARGET_TEMPERATURE
        | ClimateEntityFeature.FAN_MODE
        | ClimateEntityFeature.PRESET_MODE
        | ClimateEntityFeature.TURN_ON
        | ClimateEntityFeature.TURN_OFF
    )

    # HA 2026.12 introduced the native_* temperature API and deprecated the
    # old properties/attrs (removal in 2027.11). Pick the right API at import
    # time so the integration runs warning-free on both old and new cores.
    # NOTE: attrs must live in this class' namespace: HA's entity metaclass
    # moves own-namespace _attr_* values into the cached-property backing
    # store, which does not happen for inherited mixin attributes.
    if hasattr(ClimateEntity, "native_current_temperature"):
        _attr_native_temperature_unit = UnitOfTemperature.CELSIUS

        @property
        def native_current_temperature(self) -> float | None:
            return _to_float((self.unit or {}).get("actualTemperature"))

        @property
        def native_target_temperature(self) -> float | None:
            return _to_float((self.unit or {}).get("targetTemperature"))

    else:
        _attr_temperature_unit = UnitOfTemperature.CELSIUS

        @property
        def current_temperature(self) -> float | None:
            return _to_float((self.unit or {}).get("actualTemperature"))

        @property
        def target_temperature(self) -> float | None:
            return _to_float((self.unit or {}).get("targetTemperature"))

    def __init__(
        self, coordinator: SensiHydroCoordinator, device_id: str, unit_id: str
    ) -> None:
        super().__init__(coordinator, device_id, unit_id)
        self._attr_unique_id = f"sensihydro_climate_{unit_id}"

    # ---- availability ----------------------------------------------------

    @property
    def available(self) -> bool:
        return super().available and self.host_online

    # ---- state -----------------------------------------------------------

    @property
    def hvac_mode(self) -> HVACMode | None:
        unit = self.unit
        if unit is None:
            return None
        if unit.get("status") != "1":
            return HVACMode.OFF
        return MODE_TO_HVAC.get(unit.get("mode"))

    @property
    def preset_mode(self) -> str | None:
        unit = self.unit or {}
        if unit.get("status") != "1":
            return PRESET_NONE
        mode = unit.get("mode")
        if mode == UNIT_MODE_FLOOR:
            return PRESET_FLOOR_HEAT
        if mode == UNIT_MODE_HEAT_FLOOR:
            return PRESET_HEAT_FLOOR
        return PRESET_NONE

    def _fan_range(self) -> tuple[int, int]:
        """Return (min_gear, max_gear) for this indoor unit's fan."""
        unit = self.unit or {}
        if unit.get("alternatingFlag") == "1":  # AC fan: 3 or 5 gears
            max_gear = 5 if unit.get("alternatingMaxGear") == "1" else 3
            min_gear = 0 if unit.get("minGear") == "0" else 1
        else:  # DC fan: 1..10
            min_gear, max_gear = 1, 10
        return min_gear, max_gear

    @property
    def fan_modes(self) -> list[str]:
        min_gear, max_gear = self._fan_range()
        return ["auto", *[str(i) for i in range(min_gear, max_gear + 1)]]

    @property
    def fan_mode(self) -> str | None:
        unit = self.unit or {}
        if unit.get("windModel") == "1":
            return "auto"
        speed = unit.get("windSpeed")
        return None if speed is None else str(speed)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        unit = self.unit or {}
        return {
            "sleep": unit.get("sleep") == "1",
            "wind_model": "auto" if unit.get("windModel") == "1" else "manual",
            "unit_mode_code": unit.get("mode"),
            "fault_alarm": unit.get("connectFlg") == "1",
            "sequence": unit.get("sequence"),
            "device_serialno": unit.get("deviceSerialno"),
        }

    # ---- commands --------------------------------------------------------

    @handle_api_errors
    async def async_set_hvac_mode(self, hvac_mode: HVACMode) -> None:
        unit = self.unit
        if unit is None:
            raise HomeAssistantError("室内机不可用")
        if hvac_mode == HVACMode.OFF:
            await self.coordinator.async_update_unit(
                self.unit_id, MODIFY_STATUS, status="0"
            )
            return
        if hvac_mode == HVACMode.HEAT:
            current = unit.get("mode")
            target = (
                current
                if current in (UNIT_MODE_HEAT, UNIT_MODE_FLOOR, UNIT_MODE_HEAT_FLOOR)
                else UNIT_MODE_HEAT
            )
        else:
            target = HVAC_TO_MODE[hvac_mode]

        if unit.get("status") != "1":
            # Power on first; the server picks the last used mode.
            result = await self.coordinator.async_update_unit(
                self.unit_id, MODIFY_STATUS, status="1"
            )
            unit = self.coordinator.data.units.get(self.unit_id, unit)
            if str(result) == target:
                return
        if unit.get("mode") != target:
            await self.coordinator.async_update_unit(
                self.unit_id, MODIFY_MODE, mode=target
            )

    @handle_api_errors
    async def async_turn_on(self) -> None:
        await self.coordinator.async_update_unit(
            self.unit_id, MODIFY_STATUS, status="1"
        )

    @handle_api_errors
    async def async_turn_off(self) -> None:
        await self.coordinator.async_update_unit(
            self.unit_id, MODIFY_STATUS, status="0"
        )

    @handle_api_errors
    async def async_set_temperature(self, **kwargs: Any) -> None:
        temperature = kwargs.get(ATTR_TEMPERATURE)
        if temperature is None:
            return
        unit = self.unit
        if unit is None or unit.get("status") != "1":
            raise HomeAssistantError("开机后才能设定温度")
        if unit.get("mode") == UNIT_MODE_FAN:
            raise HomeAssistantError("送风模式下不能设定温度")

        target = round(float(temperature) / TEMP_STEP) * TEMP_STEP
        target = max(TEMP_MIN, min(TEMP_MAX, target))
        current = _to_float(unit.get("targetTemperature"))
        if current is None:
            raise HomeAssistantError("无法读取当前设定温度")

        # The cloud API only supports ±0.5℃ steps (flag 0=up, 1=down),
        # exactly like the official app. Walk towards the target.
        steps = 0
        while abs(target - current) >= TEMP_STEP / 2 and steps < 60:
            flag = "0" if target > current else "1"
            await self.coordinator.async_update_unit(
                self.unit_id,
                MODIFY_TEMPERATURE,
                flag=flag,
                targetTemperature=f"{current:.1f}",
            )
            current += TEMP_STEP if flag == "0" else -TEMP_STEP
            steps += 1
        if steps >= 60:
            _LOGGER.warning("温度设定步进次数超限,目标 %s,当前 %s", target, current)

    @handle_api_errors
    async def async_set_fan_mode(self, fan_mode: str) -> None:
        unit = self.unit
        if unit is None or unit.get("status") != "1":
            raise HomeAssistantError("开机后才能设定风速")
        if unit.get("mode") == UNIT_MODE_FAN:
            raise HomeAssistantError("送风模式下风速不可调节")
        if fan_mode == "auto":
            await self.coordinator.async_update_unit(
                self.unit_id,
                MODIFY_WIND,
                windSpeed=unit.get("windSpeed"),
                windModel="1",
            )
        else:
            await self.coordinator.async_update_unit(
                self.unit_id,
                MODIFY_WIND,
                windSpeed=int(fan_mode),
                windModel="0",
            )

    @handle_api_errors
    async def async_set_preset_mode(self, preset_mode: str) -> None:
        unit = self.unit
        if unit is None or unit.get("status") != "1":
            raise HomeAssistantError("开机后才能切换模式")
        if preset_mode == PRESET_FLOOR_HEAT:
            target = UNIT_MODE_FLOOR
        elif preset_mode == PRESET_HEAT_FLOOR:
            target = UNIT_MODE_HEAT_FLOOR
        elif preset_mode == PRESET_NONE:
            if unit.get("mode") not in (UNIT_MODE_FLOOR, UNIT_MODE_HEAT_FLOOR):
                return
            target = UNIT_MODE_HEAT
        else:
            raise HomeAssistantError(f"不支持的预设: {preset_mode}")
        if unit.get("mode") != target:
            await self.coordinator.async_update_unit(
                self.unit_id, MODIFY_MODE, mode=target
            )
