"""Setup / unload tests."""
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er

from custom_components.sensihydro.const import DOMAIN


async def test_setup_and_unload(hass: HomeAssistant, mock_api, mock_config_entry) -> None:
    mock_config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()
    assert mock_config_entry.state == ConfigEntryState.LOADED

    registry = er.async_get(hass)
    climate_id = registry.async_get_entity_id("climate", DOMAIN, "sensihydro_climate_201")
    assert climate_id is not None
    assert registry.async_get_entity_id("climate", DOMAIN, "sensihydro_climate_202")
    assert registry.async_get_entity_id("switch", DOMAIN, "sensihydro_sleep_201")
    assert registry.async_get_entity_id("button", DOMAIN, "sensihydro_all_off_101")
    assert registry.async_get_entity_id("number", DOMAIN, "sensihydro_fan_gear_201")

    assert await hass.config_entries.async_unload(mock_config_entry.entry_id)
    await hass.async_block_till_done()
    assert mock_config_entry.state == ConfigEntryState.NOT_LOADED


async def test_setup_auth_failed(hass: HomeAssistant, mock_api, mock_config_entry) -> None:
    from custom_components.sensihydro.api import SensiHydroAuthError

    mock_api["login"].side_effect = SensiHydroAuthError("登录失效")
    mock_config_entry.add_to_hass(hass)
    assert not await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()
    assert mock_config_entry.state == ConfigEntryState.SETUP_ERROR


async def test_setup_not_ready(hass: HomeAssistant, mock_api, mock_config_entry) -> None:
    from custom_components.sensihydro.api import SensiHydroApiError

    mock_api["login"].side_effect = SensiHydroApiError("网络不通")
    mock_config_entry.add_to_hass(hass)
    assert not await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()
    assert mock_config_entry.state == ConfigEntryState.SETUP_RETRY
