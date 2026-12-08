"""Config flow for the Sensi Hydro integration."""
from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.const import CONF_PASSWORD
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import SensiHydroApiClient, SensiHydroApiError, SensiHydroAuthError
from .const import (
    AUTH_ERROR_CODES,
    CONF_ENABLE_PARAMS,
    CONF_MOBILE_PHONE,
    CONF_SCAN_INTERVAL,
    DEFAULT_ENABLE_PARAMS,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
)

_LOGGER = logging.getLogger(__name__)

USER_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_MOBILE_PHONE): str,
        vol.Required(CONF_PASSWORD): str,
    }
)


class SensiHydroConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle the initial setup and re-authentication."""

    VERSION = 1

    async def _async_validate(self, mobile_phone: str, password: str) -> str | None:
        """Return an error key, or None on success."""
        api = SensiHydroApiClient(
            async_get_clientsession(self.hass), mobile_phone, password
        )
        try:
            await api.async_login()
            await api.async_get_devices()
        except SensiHydroAuthError:
            return "invalid_auth"
        except SensiHydroApiError as err:
            if err.code in AUTH_ERROR_CODES:
                return "invalid_auth"
            _LOGGER.error("Sensi Hydro 登录失败: %s", err)
            return "cannot_connect"
        except Exception:  # noqa: BLE001
            _LOGGER.exception("Sensi Hydro 配置时发生未知错误")
            return "unknown"
        return None

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            phone = user_input[CONF_MOBILE_PHONE].strip()
            await self.async_set_unique_id(phone)
            self._abort_if_unique_id_configured()
            error = await self._async_validate(phone, user_input[CONF_PASSWORD])
            if error is None:
                return self.async_create_entry(
                    title=f"心海悦 {phone}",
                    data={
                        CONF_MOBILE_PHONE: phone,
                        CONF_PASSWORD: user_input[CONF_PASSWORD],
                    },
                )
            errors["base"] = error
        return self.async_show_form(
            step_id="user", data_schema=USER_SCHEMA, errors=errors
        )

    async def async_step_reauth(
        self, entry_data: dict[str, Any]
    ) -> ConfigFlowResult:
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        entry = self._get_reauth_entry()
        if user_input is not None:
            password = user_input[CONF_PASSWORD]
            error = await self._async_validate(
                entry.data[CONF_MOBILE_PHONE], password
            )
            if error is None:
                return self.async_update_reload_and_abort(
                    entry,
                    data={**entry.data, CONF_PASSWORD: password},
                )
            errors["base"] = error
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema({vol.Required(CONF_PASSWORD): str}),
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> SensiHydroOptionsFlow:
        return SensiHydroOptionsFlow()


class SensiHydroOptionsFlow(OptionsFlow):
    """Scan interval and parameter-sensor options."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(data=user_input)
        options = self.config_entry.options
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_SCAN_INTERVAL,
                        default=options.get(
                            CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL
                        ),
                    ): vol.All(vol.Coerce(int), vol.Range(min=10, max=600)),
                    vol.Required(
                        CONF_ENABLE_PARAMS,
                        default=options.get(
                            CONF_ENABLE_PARAMS, DEFAULT_ENABLE_PARAMS
                        ),
                    ): bool,
                }
            ),
        )
