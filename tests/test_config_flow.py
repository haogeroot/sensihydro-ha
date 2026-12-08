"""Config flow tests."""
from unittest.mock import AsyncMock

from homeassistant.config_entries import SOURCE_USER
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType

from custom_components.sensihydro.api import SensiHydroApiError, SensiHydroAuthError
from custom_components.sensihydro.const import CONF_MOBILE_PHONE, DOMAIN

from .conftest import PASSWORD, PHONE


async def test_user_flow_success(hass: HomeAssistant, mock_api) -> None:
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    assert result["type"] == FlowResultType.FORM
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_MOBILE_PHONE: PHONE, "password": PASSWORD}
    )
    assert result["type"] == FlowResultType.CREATE_ENTRY
    assert result["title"] == f"心海悦 {PHONE}"
    assert result["data"][CONF_MOBILE_PHONE] == PHONE


async def test_user_flow_invalid_auth(hass: HomeAssistant, mock_api) -> None:
    mock_api["login"].side_effect = SensiHydroApiError(
        "用户密码错误", code="message.info.1007"
    )
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_MOBILE_PHONE: PHONE, "password": "bad"}
    )
    assert result["type"] == FlowResultType.FORM
    assert result["errors"] == {"base": "invalid_auth"}

    mock_api["login"].side_effect = None
    mock_api["login"].return_value = {"userId": "1"}
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_MOBILE_PHONE: PHONE, "password": PASSWORD}
    )
    assert result["type"] == FlowResultType.CREATE_ENTRY


async def test_user_flow_cannot_connect(hass: HomeAssistant, mock_api) -> None:
    mock_api["login"].side_effect = SensiHydroApiError("与服务器通信失败")
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_MOBILE_PHONE: PHONE, "password": PASSWORD}
    )
    assert result["errors"] == {"base": "cannot_connect"}


async def test_user_flow_auth_error(hass: HomeAssistant, mock_api) -> None:
    mock_api["login"].side_effect = SensiHydroAuthError("998")
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_MOBILE_PHONE: PHONE, "password": PASSWORD}
    )
    assert result["errors"] == {"base": "invalid_auth"}


async def test_duplicate_entry(hass: HomeAssistant, mock_api, mock_config_entry) -> None:
    mock_config_entry.add_to_hass(hass)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_MOBILE_PHONE: PHONE, "password": PASSWORD}
    )
    assert result["type"] == FlowResultType.ABORT
    assert result["reason"] == "already_configured"
