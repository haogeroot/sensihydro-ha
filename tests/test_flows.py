"""Options flow and reauth flow tests."""
from datetime import timedelta

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType

from custom_components.sensihydro.const import (
    CONF_ENABLE_PARAMS,
    CONF_SCAN_INTERVAL,
    DOMAIN,
)

from .conftest import PASSWORD


async def test_options_flow(hass: HomeAssistant, mock_api, mock_config_entry) -> None:
    mock_config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    result = await hass.config_entries.options.async_init(mock_config_entry.entry_id)
    assert result["type"] == FlowResultType.FORM
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {CONF_SCAN_INTERVAL: 60, CONF_ENABLE_PARAMS: False},
    )
    await hass.async_block_till_done()
    assert result["type"] == FlowResultType.CREATE_ENTRY
    assert mock_config_entry.options[CONF_SCAN_INTERVAL] == 60
    assert mock_config_entry.options[CONF_ENABLE_PARAMS] is False
    assert mock_config_entry.state == ConfigEntryState.LOADED
    coordinator = mock_config_entry.runtime_data.coordinator
    assert coordinator.update_interval == timedelta(seconds=60)
    assert coordinator.enable_params is False


async def test_reauth_flow(hass: HomeAssistant, mock_api, mock_config_entry) -> None:
    mock_config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    mock_config_entry.async_start_reauth(hass)
    await hass.async_block_till_done()
    flows = hass.config_entries.flow.async_progress_by_handler(DOMAIN)
    assert len(flows) == 1
    result = await hass.config_entries.flow.async_configure(
        flows[0]["flow_id"], {"password": "NewPass1234"}
    )
    await hass.async_block_till_done()
    assert result["type"] == FlowResultType.ABORT
    assert result["reason"] == "reauth_successful"
    assert mock_config_entry.data["password"] == "NewPass1234"
    assert mock_config_entry.state == ConfigEntryState.LOADED


async def test_coordinator_auth_failure_triggers_reauth(
    hass: HomeAssistant, mock_api, mock_config_entry
) -> None:
    from custom_components.sensihydro.api import SensiHydroAuthError

    mock_config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    # Simulate token expiry that even re-login cannot fix (e.g. password changed)
    mock_api["login"].side_effect = SensiHydroAuthError("登录失效")
    mock_api["devices"].side_effect = SensiHydroAuthError("998")
    coordinator = mock_config_entry.runtime_data.coordinator
    await coordinator.async_refresh()
    await hass.async_block_till_done()
    flows = hass.config_entries.flow.async_progress_by_handler(DOMAIN)
    assert len(flows) == 1
    assert flows[0]["context"]["source"] == "reauth"
