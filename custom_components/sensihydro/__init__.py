"""The Emerson Sensi Hydro (艾默生心海悦) integration."""
from __future__ import annotations

from dataclasses import dataclass

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_PASSWORD
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed, ConfigEntryNotReady
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import SensiHydroApiClient, SensiHydroApiError, SensiHydroAuthError
from .const import CONF_MOBILE_PHONE, DOMAIN, MANUFACTURER, PLATFORMS
from .coordinator import SensiHydroCoordinator


@dataclass
class SensiHydroRuntimeData:
    """Runtime data stored on the config entry."""

    api: SensiHydroApiClient
    coordinator: SensiHydroCoordinator


type SensiHydroConfigEntry = ConfigEntry[SensiHydroRuntimeData]


async def async_setup_entry(hass: HomeAssistant, entry: SensiHydroConfigEntry) -> bool:
    """Set up Sensi Hydro from a config entry."""
    session = async_get_clientsession(hass)
    api = SensiHydroApiClient(
        session, entry.data[CONF_MOBILE_PHONE], entry.data[CONF_PASSWORD]
    )
    try:
        await api.async_login()
    except SensiHydroAuthError as err:
        raise ConfigEntryAuthFailed(str(err)) from err
    except SensiHydroApiError as err:
        raise ConfigEntryNotReady(str(err)) from err

    coordinator = SensiHydroCoordinator(hass, entry, api)
    await coordinator.async_config_entry_first_refresh()

    entry.runtime_data = SensiHydroRuntimeData(api=api, coordinator=coordinator)

    # Register host devices up front so unit entities can reference them
    # the parent-device link regardless of platform setup order.
    dev_reg = dr.async_get(hass)
    for dev in coordinator.data.devices.values():
        serial = dev["serialno"] or dev["id"]
        dev_reg.async_get_or_create(
            config_entry_id=entry.entry_id,
            identifiers={(DOMAIN, f"host_{serial}")},
            name=dev.get("name") or f"Sensi Hydro {serial}",
            manufacturer=MANUFACTURER,
            model=dev.get("deviceType") or "Sensi Hydro 热泵机组",
            serial_number=dev.get("serialno"),
        )

    entry.async_on_unload(entry.add_update_listener(_async_update_listener))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def _async_update_listener(
    hass: HomeAssistant, entry: SensiHydroConfigEntry
) -> None:
    """Reload when options change."""
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(
    hass: HomeAssistant, entry: SensiHydroConfigEntry
) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
