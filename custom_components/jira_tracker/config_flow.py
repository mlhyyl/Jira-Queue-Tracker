"""Config flow for Jira Tracker."""

from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol

from homeassistant import config_entries
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .const import (
    CONF_API_TOKEN,
    CONF_CLOUD_ID,
    CONF_JQL,
    CONF_USE_SCOPED_TOKEN,
    DEFAULT_JQL,
    DEFAULT_NAME,
    DOMAIN,
)
from .jira_client import JiraApiClient, JiraApiError, JiraAuthenticationError, JiraQueryError

_LOGGER = logging.getLogger(__name__)
CONF_BASE_URL = "base_url"
CONF_EMAIL = "email"
CONF_NAME = "name"
CONF_VERIFY_SSL = "verify_ssl"


def _user_schema(user_input: dict[str, Any] | None = None) -> vol.Schema:
    """Return the data schema for the config flow."""
    user_input = user_input or {}

    return vol.Schema(
        {
            vol.Required(CONF_NAME, default=user_input.get(CONF_NAME, DEFAULT_NAME)): str,
            vol.Required(CONF_BASE_URL, default=user_input.get(CONF_BASE_URL, "")): str,
            vol.Required(CONF_EMAIL, default=user_input.get(CONF_EMAIL, "")): str,
            vol.Required(CONF_API_TOKEN, default=user_input.get(CONF_API_TOKEN, "")): str,
            vol.Required(CONF_JQL, default=user_input.get(CONF_JQL, DEFAULT_JQL)): str,
            vol.Required(
                CONF_USE_SCOPED_TOKEN,
                default=user_input.get(CONF_USE_SCOPED_TOKEN, False),
            ): bool,
            vol.Optional(
                CONF_CLOUD_ID,
                default=user_input.get(CONF_CLOUD_ID, ""),
            ): str,
            vol.Required(
                CONF_VERIFY_SSL,
                default=user_input.get(CONF_VERIFY_SSL, True),
            ): bool,
        }
    )


class JiraTrackerConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Jira Tracker."""

    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> config_entries.OptionsFlow:
        """Get the options flow for this handler."""
        return JiraTrackerOptionsFlow(config_entry)

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> dict[str, Any]:
        """Handle the initial step."""
        errors: dict[str, str] = {}

        if user_input is not None:
            user_input[CONF_BASE_URL] = user_input[CONF_BASE_URL].strip().rstrip("/")
            user_input[CONF_EMAIL] = user_input[CONF_EMAIL].strip()
            user_input[CONF_CLOUD_ID] = user_input.get(CONF_CLOUD_ID, "").strip()
            normalized_jql = " ".join(user_input[CONF_JQL].split()).lower()
            scoped = "scoped" if user_input.get(CONF_USE_SCOPED_TOKEN, False) else "classic"
            cloud_id_part = user_input.get(CONF_CLOUD_ID, "") or "auto"

            unique_id = (
                f"{user_input[CONF_BASE_URL]}::"
                f"{user_input[CONF_EMAIL].lower()}::"
                f"{scoped}::"
                f"{cloud_id_part}::"
                f"{normalized_jql}"
            )
            await self.async_set_unique_id(unique_id)
            self._abort_if_unique_id_configured()

            session = async_get_clientsession(
                self.hass,
                verify_ssl=user_input.get(CONF_VERIFY_SSL, True),
            )
            api_client = JiraApiClient(
                session=session,
                base_url=user_input[CONF_BASE_URL],
                email=user_input[CONF_EMAIL],
                api_token=user_input[CONF_API_TOKEN],
                verify_ssl=user_input[CONF_VERIFY_SSL],
                use_scoped_token=user_input.get(CONF_USE_SCOPED_TOKEN, False),
                cloud_id=user_input.get(CONF_CLOUD_ID),
            )

            try:
                await api_client.async_validate_connection(user_input[CONF_JQL])
            except JiraAuthenticationError:
                errors["base"] = "invalid_auth"
            except JiraQueryError:
                errors["base"] = "invalid_query"
            except JiraApiError as err:
                _LOGGER.error("Jira connection validation failed: %s", err)
                errors["base"] = "cannot_connect"
            except Exception:  # pragma: no cover - defensive guard
                _LOGGER.exception("Unexpected exception while validating Jira configuration")
                errors["base"] = "unknown"
            else:
                return self.async_create_entry(title=user_input[CONF_NAME], data=user_input)

        return self.async_show_form(
            step_id="user",
            data_schema=_user_schema(user_input),
            errors=errors,
        )


class JiraTrackerOptionsFlow(config_entries.OptionsFlow):
    """Handle Jira Tracker options."""

    def __init__(self, config_entry: ConfigEntry) -> None:
        self._config_entry = config_entry

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> dict[str, Any]:
        """Manage Jira Tracker options."""
        if user_input is not None:
            return self.async_create_entry(title="", data=user_input)

        jql = self._config_entry.options.get(CONF_JQL, self._config_entry.data[CONF_JQL])

        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema({vol.Required(CONF_JQL, default=jql): str}),
        )
