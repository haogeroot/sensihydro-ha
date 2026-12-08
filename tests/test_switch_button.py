"""Switch / button / number tests."""
import pytest

from homeassistant.components.number import DOMAIN as NUMBER_DOMAIN
from homeassistant.components.switch import DOMAIN as SWITCH_DOMAIN
from homeassistant.const import ATTR_ENTITY_ID, SERVICE_TURN_ON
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

    def eid(platform, uid):
        return registry.async_get_entity_id(platform, DOMAIN, uid)

    return {
        "sleep": eid("switch", "sensihydro_sleep_201"),
        "eco": eid("switch", "sensihydro_eco_101"),
        "silent": eid("switch", "sensihydro_silent_101"),
        "boost": eid("switch", "sensihydro_boost_heat_101"),
        "all_off": eid("button", "sensihydro_all_off_101"),
        "fan_gear": eid("number", "sensihydro_fan_gear_201"),
    }


async def test_sleep_switch(hass: HomeAssistant, mock_api, setup_integration) -> None:
    assert hass.states.get(setup_integration["sleep"]).state == "off"
    await hass.services.async_call(
        SWITCH_DOMAIN, SERVICE_TURN_ON,
        {ATTR_ENTITY_ID: setup_integration["sleep"]}, blocking=True,
    )
    payload = mock_api["update_unit"].await_args.args[0]
    assert payload["modifyVal"] == 3
    assert payload["sleep"] == "1"


async def test_sleep_unavailable_when_off(hass: HomeAssistant, setup_integration) -> None:
    registry = er.async_get(hass)
    sleep2 = registry.async_get_entity_id("switch", DOMAIN, "sensihydro_sleep_202")
    assert hass.states.get(sleep2).state == "unavailable"


async def test_eco_switch(hass: HomeAssistant, mock_api, setup_integration) -> None:
    assert hass.states.get(setup_integration["eco"]).state == "off"
    await hass.services.async_call(
        SWITCH_DOMAIN, SERVICE_TURN_ON,
        {ATTR_ENTITY_ID: setup_integration["eco"]}, blocking=True,
    )
    mock_api["update_mode"].assert_awaited_with("101", "1")


async def test_boost_switch(hass: HomeAssistant, mock_api, setup_integration) -> None:
    # device.mode == "2" (heating) -> boost available
    assert hass.states.get(setup_integration["boost"]).state == "off"
    await hass.services.async_call(
        SWITCH_DOMAIN, SERVICE_TURN_ON,
        {ATTR_ENTITY_ID: setup_integration["boost"]}, blocking=True,
    )
    mock_api["update_mode"].assert_awaited_with("101", "5")


async def test_all_off_button(hass: HomeAssistant, mock_api, setup_integration) -> None:
    await hass.services.async_call(
        "button", "press", {ATTR_ENTITY_ID: setup_integration["all_off"]}, blocking=True
    )
    mock_api["toggle"].assert_awaited_with("101", "DTU000000001", 1)


async def test_all_off_rejected_when_off(hass: HomeAssistant, mock_api, setup_integration) -> None:
    mock_api["devices"].return_value = [{**mock_api["devices"].return_value[0], "status": 0}]
    entry = next(iter(hass.config_entries.async_entries(DOMAIN)))
    coordinator = entry.runtime_data.coordinator
    await coordinator.async_refresh()
    await hass.async_block_till_done()
    with pytest.raises(HomeAssistantError):
        await hass.services.async_call(
            "button", "press", {ATTR_ENTITY_ID: setup_integration["all_off"]}, blocking=True
        )


async def test_fan_gear_number(hass: HomeAssistant, mock_api, setup_integration) -> None:
    state = hass.states.get(setup_integration["fan_gear"])
    assert float(state.state) == 3
    assert state.attributes["min"] == 1
    assert state.attributes["max"] == 10
    await hass.services.async_call(
        NUMBER_DOMAIN, "set_value",
        {ATTR_ENTITY_ID: setup_integration["fan_gear"], "value": 6}, blocking=True,
    )
    payload = mock_api["update_unit"].await_args.args[0]
    assert payload["modifyVal"] == 5
    assert payload["windSpeed"] == 6
    assert payload["windModel"] == "0"


async def test_consecutive_flag_toggles_combine(
    hass: HomeAssistant, mock_api, setup_integration
) -> None:
    """Rapid eco+silent toggles must combine even with stale polling data.

    The mocked device list always reports deviceMode "0"; the second toggle
    must still send combination code "2" (eco+silent), not "3" (silent only).
    """
    await hass.services.async_call(
        SWITCH_DOMAIN, SERVICE_TURN_ON,
        {ATTR_ENTITY_ID: setup_integration["eco"]}, blocking=True,
    )
    mock_api["update_mode"].assert_awaited_with("101", "1")
    await hass.services.async_call(
        SWITCH_DOMAIN, SERVICE_TURN_ON,
        {ATTR_ENTITY_ID: setup_integration["silent"]}, blocking=True,
    )
    mock_api["update_mode"].assert_awaited_with("101", "2")
    # UI reflects the optimistic combined state immediately
    assert hass.states.get(setup_integration["eco"]).state == "on"
    assert hass.states.get(setup_integration["silent"]).state == "on"
