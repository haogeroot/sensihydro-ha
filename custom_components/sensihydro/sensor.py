"""Sensors: host mode, unit temperatures and live running parameters."""
from __future__ import annotations

import re
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.const import UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import SensiHydroConfigEntry
from .const import (
    DEVICE_MODE_OPTION,
    DOMAIN,
    MANUFACTURER,
    DEVICE_MODE_OPTIONS,
    SYSTEM_MODE_OPTION,
    SYSTEM_MODE_OPTIONS,
)
from .coordinator import SensiHydroCoordinator
from .entity import SensiHydroEntity, SensiHydroUnitEntity, via_host_kwargs

_NUMBER_RE = re.compile(r"^(-?\d+(?:\.\d+)?)\s*(.*)$")

# suffix -> (unit_of_measurement, device_class)
_UNIT_MAP: dict[str, tuple[str, SensorDeviceClass | None]] = {
    "℃": (UnitOfTemperature.CELSIUS, SensorDeviceClass.TEMPERATURE),
    "°C": (UnitOfTemperature.CELSIUS, SensorDeviceClass.TEMPERATURE),
    "C": (UnitOfTemperature.CELSIUS, SensorDeviceClass.TEMPERATURE),
    "%": ("%", None),
    "Hz": ("Hz", SensorDeviceClass.FREQUENCY),
    "V": ("V", SensorDeviceClass.VOLTAGE),
    "A": ("A", SensorDeviceClass.CURRENT),
    "kW": ("kW", SensorDeviceClass.POWER),
    "kWh": ("kWh", SensorDeviceClass.ENERGY),
    "MPa": ("MPa", SensorDeviceClass.PRESSURE),
    "kPa": ("kPa", SensorDeviceClass.PRESSURE),
    "bar": ("bar", SensorDeviceClass.PRESSURE),
    "rpm": ("rpm", None),
    "h": ("h", None),
    "min": ("min", None),
    "s": ("s", None),
}


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SensiHydroConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data.coordinator
    entities: list[SensorEntity] = []
    for device_id in coordinator.data.devices:
        entities.append(SensiHydroDeviceModeSensor(coordinator, device_id))
        entities.append(SensiHydroSystemModeSensor(coordinator, device_id))
    for unit_id, unit in coordinator.data.units.items():
        entities.append(
            SensiHydroUnitTemperatureSensor(coordinator, unit["deviceId"], unit_id)
        )
        entities.append(
            SensiHydroUnitTargetTemperatureSensor(coordinator, unit["deviceId"], unit_id)
        )

    # Dynamic running-parameter sensors from customservice/selectConfigById.
    for device_id, dev in coordinator.data.devices.items():
        serial = dev["serialno"]
        params = coordinator.data.params.get(serial) or {}
        units_by_name = {
            coordinator.data.units[uid].get("name"): uid
            for uid in coordinator.data.device_units.get(device_id, [])
        }
        for tab_idx, tab in enumerate(params.get("paramDeviceDtoList") or []):
            for p_idx, param in enumerate(tab.get("deviceParamValueList") or []):
                entities.append(
                    SensiHydroParamSensor(
                        coordinator, device_id, None, serial,
                        "paramDeviceDtoList", "deviceParamValueList",
                        tab_idx, p_idx, param,
                    )
                )
        for tab_idx, tab in enumerate(params.get("paramUnitDtoList") or []):
            unit_id = units_by_name.get(tab.get("name"))
            for p_idx, param in enumerate(tab.get("unitParamValueList") or []):
                entities.append(
                    SensiHydroParamSensor(
                        coordinator, device_id, unit_id, serial,
                        "paramUnitDtoList", "unitParamValueList",
                        tab_idx, p_idx, param,
                        tab_name=tab.get("name"),
                    )
                )
    async_add_entities(entities)


class SensiHydroDeviceModeSensor(SensiHydroEntity, SensorEntity):
    """Host running mode: 常规/节能/静音/强热 combination."""

    _attr_translation_key = "device_mode"
    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = DEVICE_MODE_OPTIONS
    _attr_icon = "mdi:tune-variant"

    def __init__(self, coordinator: SensiHydroCoordinator, device_id: str) -> None:
        super().__init__(coordinator, device_id)
        self._attr_unique_id = f"sensihydro_device_mode_{device_id}"

    @property
    def native_value(self) -> str | None:
        dev = self.device or {}
        return DEVICE_MODE_OPTION.get(dev.get("deviceMode", "0"))


class SensiHydroSystemModeSensor(SensiHydroEntity, SensorEntity):
    """Aggregated system mode: off/cooling/fan/heating/drying/offline."""

    _attr_translation_key = "system_mode"
    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = SYSTEM_MODE_OPTIONS
    _attr_icon = "mdi:heat-pump"

    def __init__(self, coordinator: SensiHydroCoordinator, device_id: str) -> None:
        super().__init__(coordinator, device_id)
        self._attr_unique_id = f"sensihydro_system_mode_{device_id}"

    @property
    def native_value(self) -> str | None:
        dev = self.device
        if dev is None:
            return None
        if dev.get("status") == 2:
            return "offline"
        if dev.get("status") == 0:
            return "off"
        return SYSTEM_MODE_OPTION.get(dev.get("mode"), "unknown")


class SensiHydroUnitTemperatureSensor(SensiHydroUnitEntity, SensorEntity):
    """Current room temperature of a zone."""

    _attr_translation_key = "current_temperature"
    _attr_device_class = SensorDeviceClass.TEMPERATURE
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS

    def __init__(self, coordinator, device_id: str, unit_id: str) -> None:
        super().__init__(coordinator, device_id, unit_id)
        self._attr_unique_id = f"sensihydro_current_temp_{unit_id}"

    @property
    def native_value(self) -> float | None:
        try:
            return float((self.unit or {}).get("actualTemperature"))
        except (TypeError, ValueError):
            return None


class SensiHydroUnitTargetTemperatureSensor(SensiHydroUnitEntity, SensorEntity):
    """Target temperature of a zone (also visible on the climate entity)."""

    _attr_translation_key = "target_temperature"
    _attr_device_class = SensorDeviceClass.TEMPERATURE
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
    _attr_entity_registry_enabled_default = False

    def __init__(self, coordinator, device_id: str, unit_id: str) -> None:
        super().__init__(coordinator, device_id, unit_id)
        self._attr_unique_id = f"sensihydro_target_temp_{unit_id}"

    @property
    def native_value(self) -> float | None:
        try:
            return float((self.unit or {}).get("targetTemperature"))
        except (TypeError, ValueError):
            return None


class SensiHydroParamSensor(SensiHydroEntity, SensorEntity):
    """One live running parameter (water temp, frequency, ...)."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(
        self,
        coordinator: SensiHydroCoordinator,
        device_id: str,
        unit_id: str | None,
        serial: str,
        list_key: str,
        item_key: str,
        tab_idx: int,
        param_idx: int,
        param: dict[str, Any],
        tab_name: str | None = None,
    ) -> None:
        super().__init__(coordinator, device_id)
        self._unit_id = unit_id
        self._serial = serial
        self._list_key = list_key
        self._item_key = item_key
        self._tab_idx = tab_idx
        self._param_idx = param_idx
        code = param.get("code") or f"idx{param_idx}"
        self._attr_unique_id = f"sensihydro_param_{serial}_{list_key}_{tab_idx}_{code}"
        name = param.get("name") or f"参数{param_idx + 1}"
        if unit_id is None and tab_name:
            name = f"{tab_name} {name}"
        self._attr_name = name
        self._code = code

    @property
    def device_info(self):
        if self._unit_id is not None:
            unit = (self.coordinator.data.units if self.coordinator.data else {}).get(
                self._unit_id
            )
            if unit is not None:
                dev = self.device or {}
                serial = dev.get("serialno") or self.device_id
                return DeviceInfo(
                    identifiers={(DOMAIN, f"unit_{self._unit_id}")},
                    name=unit.get("name") or f"室内机 {self._unit_id}",
                    manufacturer=MANUFACTURER,
                    model="室内机 / 温控器",
                    **via_host_kwargs(self.hass, serial, self.coordinator.config_entry.entry_id),
                )
        return super().device_info

    def _param(self) -> dict[str, Any] | None:
        data = self.coordinator.data
        if data is None:
            return None
        params = data.params.get(self._serial) or {}
        tabs = params.get(self._list_key) or []
        if self._tab_idx >= len(tabs):
            return None
        items = tabs[self._tab_idx].get(self._item_key) or []
        if self._param_idx >= len(items):
            return None
        return items[self._param_idx]

    @property
    def available(self) -> bool:
        return super().available and self._param() is not None

    @property
    def native_value(self) -> float | str | None:
        param = self._param()
        if param is None:
            return None
        raw = str(param.get("value", "")).strip()
        if not raw or raw == "--":
            return None
        match = _NUMBER_RE.match(raw)
        if match:
            return float(match.group(1))
        return raw

    @property
    def native_unit_of_measurement(self) -> str | None:
        param = self._param()
        if param is None:
            return None
        match = _NUMBER_RE.match(str(param.get("value", "")).strip())
        if not match:
            return None
        suffix = match.group(2).strip()
        if suffix in _UNIT_MAP:
            return _UNIT_MAP[suffix][0]
        return suffix if 0 < len(suffix) <= 6 else None

    @property
    def device_class(self) -> SensorDeviceClass | None:
        param = self._param()
        if param is None:
            return None
        match = _NUMBER_RE.match(str(param.get("value", "")).strip())
        if not match:
            return None
        return _UNIT_MAP.get(match.group(2).strip(), (None, None))[1]

    @property
    def state_class(self) -> SensorStateClass | None:
        param = self._param()
        if param is None:
            return None
        if _NUMBER_RE.match(str(param.get("value", "")).strip()):
            return SensorStateClass.MEASUREMENT
        return None

    @property
    def icon(self) -> str:
        param = self._param() or {}
        if str(param.get("label")) == "1":
            return "mdi:alert-circle-outline"
        return "mdi:gauge"

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        param = self._param() or {}
        return {
            "code": self._code,
            "alarm": str(param.get("label")) == "1",
            "raw_value": param.get("value"),
        }
