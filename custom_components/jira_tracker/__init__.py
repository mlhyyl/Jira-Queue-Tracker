"""The Jira Tracker integration."""

from __future__ import annotations

from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .const import CONF_API_TOKEN, CONF_CLOUD_ID, CONF_USE_SCOPED_TOKEN, DOMAIN, PLATFORMS
from .coordinator import JiraTrackerCoordinator
from .jira_client import JiraApiClient

CONF_BASE_URL = "base_url"
CONF_EMAIL = "email"
CONF_VERIFY_SSL = "verify_ssl"


async def async_setup(hass: HomeAssistant, config: dict[str, Any]) -> bool:
    """Set up the Jira Tracker component."""
    hass.data.setdefault(DOMAIN, {})
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up Jira Tracker from a config entry."""
    verify_ssl = entry.data.get(CONF_VERIFY_SSL, True)
    session = async_get_clientsession(hass, verify_ssl=verify_ssl)

    api_client = JiraApiClient(
        session=session,
        base_url=entry.data[CONF_BASE_URL],
        email=entry.data[CONF_EMAIL],
        api_token=entry.data[CONF_API_TOKEN],
        verify_ssl=verify_ssl,
        use_scoped_token=entry.data.get(CONF_USE_SCOPED_TOKEN, False),
        cloud_id=entry.data.get(CONF_CLOUD_ID),
    )

    coordinator = JiraTrackerCoordinator(hass, entry, api_client)
    await coordinator.async_config_entry_first_refresh()

    hass.data.setdefault(DOMAIN, {})
    hass.data[DOMAIN][entry.entry_id] = coordinator

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(async_reload_entry))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        hass.data[DOMAIN].pop(entry.entry_id, None)
        if not hass.data[DOMAIN]:
            hass.data.pop(DOMAIN)
    return unload_ok


async def async_reload_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Reload a config entry."""
    await async_unload_entry(hass, entry)
    await async_setup_entry(hass, entry)
