"""Climate entity behaviour tests."""
import pytest

from homeassistant.components.climate import (
    ATTR_FAN_MODE,
    ATTR_HVAC_MODE,
    ATTR_PRESET_MODE,
    ATTR_TEMPERATURE,
    DOMAIN as CLIMATE_DOMAIN,
    HVACMode,
)
from homeassistant.const import ATTR_ENTITY_ID
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er

from custom_components.sensihydro.const import DOMAIN


@pytest.fixture
async def setup_integration(hass: HomeAssistant, mock_api, mock_config_entry):
    mock_config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()
    registry = er.async_get(hass)
    return {
        "living": registry.async_get_entity_id("climate", DOMAIN, "sensihydro_climate_201"),
        "bedroom": registry.async_get_entity_id("climate", DOMAIN, "sensihydro_climate_202"),
    }


async def test_state(hass: HomeAssistant, setup_integration) -> None:
    state = hass.states.get(setup_integration["living"])
    assert state.state == HVACMode.HEAT
    assert state.attributes["current_temperature"] == 24.5
    assert state.attributes["temperature"] == 26.0
    assert state.attributes[ATTR_FAN_MODE] == "3"
    assert state.attributes[ATTR_PRESET_MODE] == "none"
    assert "auto" in state.attributes["fan_modes"]
    assert "10" in state.attributes["fan_modes"]

    bedroom = hass.states.get(setup_integration["bedroom"])
    assert bedroom.state == HVACMode.OFF
    # AC fan with 3 gears, min gear 1
    assert bedroom.attributes["fan_modes"] == ["auto", "1", "2", "3"]


async def test_set_hvac_off(hass: HomeAssistant, mock_api, setup_integration) -> None:
    await hass.services.async_call(
        CLIMATE_DOMAIN,
        "set_hvac_mode",
        {ATTR_ENTITY_ID: setup_integration["living"], ATTR_HVAC_MODE: HVACMode.OFF},
        blocking=True,
    )
    payload = mock_api["update_unit"].await_args.args[0]
    assert payload["modifyVal"] == 1
    assert payload["status"] == "0"
    assert payload["id"] == "201"
    assert payload["deviceId"] == "101"
    assert payload["deviceSerialno"] == "DTU000000001"
    assert payload["sequence"] == 7


async def test_set_hvac_cool_from_off(hass: HomeAssistant, mock_api, setup_integration) -> None:
    await hass.services.async_call(
        CLIMATE_DOMAIN,
        "set_hvac_mode",
        {ATTR_ENTITY_ID: setup_integration["bedroom"], ATTR_HVAC_MODE: HVACMode.COOL},
        blocking=True,
    )
    # unit2 mode is already "0" (cool): only power-on needed
    payload = mock_api["update_unit"].await_args.args[0]
    assert payload["modifyVal"] == 1
    assert payload["status"] == "1"


async def test_set_temperature_steps(hass: HomeAssistant, mock_api, setup_integration) -> None:
    await hass.services.async_call(
        CLIMATE_DOMAIN,
        "set_temperature",
        {ATTR_ENTITY_ID: setup_integration["living"], ATTR_TEMPERATURE: 27.0},
        blocking=True,
    )
    calls = mock_api["update_unit"].await_args_list
    assert len(calls) == 2
    p1, p2 = calls[0].args[0], calls[1].args[0]
    assert p1["modifyVal"] == 4 and p1["flag"] == "0" and p1["targetTemperature"] == "26.0"
    assert p2["modifyVal"] == 4 and p2["flag"] == "0" and p2["targetTemperature"] == "26.5"


async def test_set_temperature_down(hass: HomeAssistant, mock_api, setup_integration) -> None:
    await hass.services.async_call(
        CLIMATE_DOMAIN,
        "set_temperature",
        {ATTR_ENTITY_ID: setup_integration["living"], ATTR_TEMPERATURE: 25.0},
        blocking=True,
    )
    calls = mock_api["update_unit"].await_args_list
    assert len(calls) == 2
    assert all(c.args[0]["flag"] == "1" for c in calls)


async def test_set_temperature_rejected_when_off(
    hass: HomeAssistant, mock_api, setup_integration
) -> None:
    with pytest.raises(HomeAssistantError):
        await hass.services.async_call(
            CLIMATE_DOMAIN,
            "set_temperature",
            {ATTR_ENTITY_ID: setup_integration["bedroom"], ATTR_TEMPERATURE: 25.0},
            blocking=True,
        )


async def test_set_preset_floor_heat(hass: HomeAssistant, mock_api, setup_integration) -> None:
    await hass.services.async_call(
        CLIMATE_DOMAIN,
        "set_preset_mode",
        {ATTR_ENTITY_ID: setup_integration["living"], ATTR_PRESET_MODE: "floor_heat"},
        blocking=True,
    )
    payload = mock_api["update_unit"].await_args.args[0]
    assert payload["modifyVal"] == 2
    assert payload["mode"] == "3"


async def test_set_fan_auto(hass: HomeAssistant, mock_api, setup_integration) -> None:
    await hass.services.async_call(
        CLIMATE_DOMAIN,
        "set_fan_mode",
        {ATTR_ENTITY_ID: setup_integration["living"], ATTR_FAN_MODE: "auto"},
        blocking=True,
    )
    payload = mock_api["update_unit"].await_args.args[0]
    assert payload["modifyVal"] == 5
    assert payload["windModel"] == "1"


async def test_set_fan_gear(hass: HomeAssistant, mock_api, setup_integration) -> None:
    await hass.services.async_call(
        CLIMATE_DOMAIN,
        "set_fan_mode",
        {ATTR_ENTITY_ID: setup_integration["living"], ATTR_FAN_MODE: "7"},
        blocking=True,
    )
    payload = mock_api["update_unit"].await_args.args[0]
    assert payload["modifyVal"] == 5
    assert payload["windSpeed"] == 7
    assert payload["windModel"] == "0"
