"""Sensor / binary sensor tests."""
import pytest

from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er

from custom_components.sensihydro.const import DOMAIN


@pytest.fixture
async def setup_integration(hass: HomeAssistant, mock_api, mock_config_entry):
    mock_config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()
    return er.async_get(hass)


def _eid(registry, platform, uid):
    return registry.async_get_entity_id(platform, DOMAIN, uid)


async def test_device_mode_sensor(hass: HomeAssistant, setup_integration) -> None:
    eid = _eid(setup_integration, "sensor", "sensihydro_device_mode_101")
    assert hass.states.get(eid).state == "normal"


async def test_system_mode_sensor(hass: HomeAssistant, setup_integration) -> None:
    eid = _eid(setup_integration, "sensor", "sensihydro_system_mode_101")
    assert hass.states.get(eid).state == "heating"


async def test_unit_temperature(hass: HomeAssistant, setup_integration) -> None:
    eid = _eid(setup_integration, "sensor", "sensihydro_current_temp_201")
    state = hass.states.get(eid)
    assert state.state == "24.5"
    assert state.attributes["unit_of_measurement"] == "°C"


async def test_param_sensors(hass: HomeAssistant, setup_integration) -> None:
    eid = _eid(
        setup_integration, "sensor",
        "sensihydro_param_DTU000000001_paramDeviceDtoList_0_T_WATER",
    )
    state = hass.states.get(eid)
    assert state.state == "35.5"
    assert state.attributes["unit_of_measurement"] == "°C"
    assert state.attributes["alarm"] is False

    eid_freq = _eid(
        setup_integration, "sensor",
        "sensihydro_param_DTU000000001_paramDeviceDtoList_0_FREQ",
    )
    assert hass.states.get(eid_freq).state == "60.0"

    eid_err = _eid(
        setup_integration, "sensor",
        "sensihydro_param_DTU000000001_paramDeviceDtoList_0_ERR",
    )
    state = hass.states.get(eid_err)
    assert state.state == "E03"
    assert state.attributes["alarm"] is True

    eid_coil = _eid(
        setup_integration, "sensor",
        "sensihydro_param_DTU000000001_paramUnitDtoList_0_COIL",
    )
    assert hass.states.get(eid_coil).state == "28.0"


async def test_binary_sensors(hass: HomeAssistant, setup_integration) -> None:
    online = _eid(setup_integration, "binary_sensor", "sensihydro_online_101")
    assert hass.states.get(online).state == "on"
    power = _eid(setup_integration, "binary_sensor", "sensihydro_power_101")
    assert hass.states.get(power).state == "on"
    fault1 = _eid(setup_integration, "binary_sensor", "sensihydro_fault_201")
    assert hass.states.get(fault1).state == "off"
    fault2 = _eid(setup_integration, "binary_sensor", "sensihydro_fault_202")
    assert hass.states.get(fault2).state == "on"
