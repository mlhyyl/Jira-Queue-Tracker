"""Coordinator for Jira Tracker."""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import (
    ATTR_CHANGED_KEYS,
    ATTR_DISPLAY,
    ATTR_FETCH_INFO,
    ATTR_ISSUES,
    ATTR_ISSUES_BY_KEY,
    ATTR_JQL,
    ATTR_PRIORITY_COLOR,
    ATTR_SLA_BREACHED,
    ATTR_WORK,
    CONF_JQL,
    DEFAULT_SCAN_INTERVAL_MINUTES,
    DOMAIN,
)
from .jira_client import JiraApiClient, JiraApiError

_LOGGER = logging.getLogger(__name__)


class JiraTrackerCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Coordinate Jira queue polling and change detection."""

    def __init__(
        self,
        hass: HomeAssistant,
        config_entry: ConfigEntry,
        api_client: JiraApiClient,
    ) -> None:
        super().__init__(
            hass,
            logger=_LOGGER,
            name=f"{DOMAIN}_{config_entry.entry_id}",
            update_method=self._async_update_data,
            update_interval=timedelta(minutes=DEFAULT_SCAN_INTERVAL_MINUTES),
            always_update=False,
        )
        self._config_entry = config_entry
        self._api_client = api_client
        self._previous_index: dict[str, str] | None = None

    async def _async_update_data(self) -> dict[str, Any]:
        """Fetch data from Jira and detect queue changes."""
        jql = self._config_entry.options.get(CONF_JQL, self._config_entry.data[CONF_JQL])

        try:
            issues = await self._api_client.async_get_issues(jql=jql)
        except JiraApiError as err:
            raise UpdateFailed(str(err)) from err

        for issue in issues:
            issue[ATTR_WORK] = f"{issue.get('key', '')} - {issue.get('summary', '')}".strip(" -")
            issue[ATTR_SLA_BREACHED] = self._is_sla_breached(issue.get("created"))
            issue[ATTR_PRIORITY_COLOR] = self._priority_color(
                issue.get("priority", ""),
                issue[ATTR_SLA_BREACHED],
            )
            issue[ATTR_DISPLAY] = (
                f"{issue.get(ATTR_WORK, issue.get('key', ''))} - {issue.get('status', 'Unknown')}"
            )

        issue_index = {
            issue["key"]: f"{issue.get('updated', '')}|{issue.get('status_id', '')}"
            for issue in issues
        }
        issues_by_key = {issue["key"]: issue for issue in issues}

        changed_keys: list[str] = []
        if self._previous_index is not None:
            current_keys = set(issue_index)
            previous_keys = set(self._previous_index)

            changed_keys.extend(
                sorted(
                    key
                    for key in current_keys
                    if self._previous_index.get(key) != issue_index.get(key)
                )
            )
            changed_keys.extend(sorted(previous_keys - current_keys))

        changed = bool(changed_keys)
        self._previous_index = issue_index

        return {
            "count": len(issues),
            ATTR_ISSUES: issues,
            ATTR_ISSUES_BY_KEY: issues_by_key,
            "changed": changed,
            ATTR_CHANGED_KEYS: changed_keys,
            ATTR_JQL: jql,
            ATTR_FETCH_INFO: self._api_client.last_fetch_info,
        }

    @staticmethod
    def _is_sla_breached(created_at: str | None) -> bool:
        """Return True when ticket age exceeds 14 calendar days."""
        if not created_at:
            return False

        try:
            created = datetime.fromisoformat(created_at.replace("Z", "+00:00"))
        except ValueError:
            return False

        if created.tzinfo is None:
            created = created.replace(tzinfo=timezone.utc)

        return (datetime.now(timezone.utc) - created) > timedelta(days=14)

    @staticmethod
    def _priority_color(priority: str, sla_breached: bool) -> str:
        """Map Jira priority + SLA status to a card color."""
        if sla_breached:
            return "red"

        normalized = priority.strip().lower()
        if normalized in {"low", "lowest"}:
            return "green"
        if normalized in {"medium"}:
            return "yellow"
        if normalized in {"high", "highest"}:
            return "orange"
        return "yellow"
