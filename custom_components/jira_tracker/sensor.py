"""Sensor platform for Jira Tracker."""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceEntryType
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import slugify

from .const import (
    ATTR_CHANGED_KEYS,
    ATTR_DISPLAY,
    ATTR_ENTRY_ID,
    ATTR_FETCH_INFO,
    ATTR_ISSUES,
    ATTR_ISSUES_BY_KEY,
    ATTR_JQL,
    ATTR_PRIORITY_COLOR,
    ATTR_SLA_BREACHED,
    ATTR_WORK,
    DOMAIN,
)
from .coordinator import JiraTrackerCoordinator


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Jira Tracker sensors from a config entry."""
    coordinator: JiraTrackerCoordinator = hass.data[DOMAIN][entry.entry_id]

    queue_entities = [
        JiraQueueCountSensor(coordinator, entry),
        JiraQueueSensor(coordinator, entry),
    ]
    async_add_entities(queue_entities)

    ticket_entities: dict[str, JiraTicketSensor] = {}

    @callback
    def _sync_ticket_entities() -> None:
        issues_by_key = coordinator.data.get(ATTR_ISSUES_BY_KEY, {})
        if not isinstance(issues_by_key, dict):
            return

        current_keys = set(issues_by_key)
        new_entities: list[JiraTicketSensor] = []

        for issue_key in sorted(current_keys):
            if issue_key in ticket_entities:
                continue
            ticket_entity = JiraTicketSensor(coordinator, entry, issue_key)
            ticket_entities[issue_key] = ticket_entity
            new_entities.append(ticket_entity)

        if new_entities:
            async_add_entities(new_entities)

        removed_keys = [key for key in ticket_entities if key not in current_keys]
        for issue_key in removed_keys:
            removed = ticket_entities.pop(issue_key)
            hass.async_create_task(removed.async_remove())

    _sync_ticket_entities()
    entry.async_on_unload(coordinator.async_add_listener(_sync_ticket_entities))


class JiraBaseCoordinatorEntity(CoordinatorEntity[JiraTrackerCoordinator]):
    """Base class for Jira Tracker coordinator entities."""

    def __init__(self, coordinator: JiraTrackerCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator)
        self._entry = entry

    @property
    def device_info(self) -> dict[str, Any]:
        """Return device info for grouping entities."""
        return {
            "identifiers": {(DOMAIN, self._entry.entry_id)},
            "name": self._entry.title,
            "manufacturer": "Atlassian",
            "model": "Jira Queue",
            "entry_type": DeviceEntryType.SERVICE,
        }


class JiraQueueCountSensor(JiraBaseCoordinatorEntity, SensorEntity):
    """Sensor representing queue count."""

    _attr_icon = "mdi:counter"

    def __init__(self, coordinator: JiraTrackerCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator, entry)
        self._attr_unique_id = f"{entry.entry_id}_queue_count"
        self._attr_name = f"{entry.title} Queue Count"

    @property
    def native_value(self) -> int:
        """Return queue size."""
        return int(self.coordinator.data.get("count", 0))

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return count sensor metadata."""
        return {
            ATTR_JQL: self.coordinator.data.get(ATTR_JQL, ""),
            ATTR_ENTRY_ID: self._entry.entry_id,
            ATTR_FETCH_INFO: self.coordinator.data.get(ATTR_FETCH_INFO, {}),
        }


class JiraQueueSensor(JiraBaseCoordinatorEntity, SensorEntity):
    """Sensor representing queue details."""

    _attr_icon = "mdi:view-list"

    def __init__(self, coordinator: JiraTrackerCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator, entry)
        self._attr_unique_id = f"{entry.entry_id}_queue"
        self._attr_name = f"{entry.title} Queue"

    @property
    def native_value(self) -> int:
        """Return queue size for easy card display."""
        return int(self.coordinator.data.get("count", 0))

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return issue details."""
        return {
            ATTR_ISSUES: self.coordinator.data.get(ATTR_ISSUES, []),
            ATTR_CHANGED_KEYS: self.coordinator.data.get(ATTR_CHANGED_KEYS, []),
            ATTR_JQL: self.coordinator.data.get(ATTR_JQL, ""),
            ATTR_ENTRY_ID: self._entry.entry_id,
            ATTR_FETCH_INFO: self.coordinator.data.get(ATTR_FETCH_INFO, {}),
        }


class JiraTicketSensor(JiraBaseCoordinatorEntity, SensorEntity):
    """Sensor representing a single Jira ticket."""

    _attr_icon = "mdi:ticket-outline"

    def __init__(
        self,
        coordinator: JiraTrackerCoordinator,
        entry: ConfigEntry,
        issue_key: str,
    ) -> None:
        super().__init__(coordinator, entry)
        self._issue_key = issue_key
        self._attr_unique_id = f"{entry.entry_id}_ticket_{slugify(issue_key)}"
        self._attr_name = issue_key

    @property
    def available(self) -> bool:
        """Return availability based on whether the issue still exists in queue."""
        return self._issue_key in self.coordinator.data.get(ATTR_ISSUES_BY_KEY, {})

    @property
    def name(self) -> str:
        """Return ticket display name."""
        issue = self._issue
        return str(issue.get(ATTR_WORK, self._issue_key))

    @property
    def native_value(self) -> str:
        """Return issue status."""
        issue = self._issue
        return str(issue.get("status", "Unknown"))

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return ticket details for more-info panel."""
        issue = self._issue
        return {
            "ticket_key": issue.get("key", self._issue_key),
            ATTR_WORK: issue.get(ATTR_WORK, ""),
            ATTR_DISPLAY: issue.get(ATTR_DISPLAY, ""),
            "reporter": issue.get("reporter", "Unknown"),
            "status": issue.get("status", "Unknown"),
            "assignee": issue.get("assignee", "Unassigned"),
            "priority": issue.get("priority", ""),
            ATTR_PRIORITY_COLOR: issue.get(ATTR_PRIORITY_COLOR, "yellow"),
            ATTR_SLA_BREACHED: issue.get(ATTR_SLA_BREACHED, False),
            "created": issue.get("created", ""),
            "updated": issue.get("updated", ""),
            "url": issue.get("url", ""),
            ATTR_ENTRY_ID: self._entry.entry_id,
        }

    @property
    def _issue(self) -> dict[str, Any]:
        """Return the latest issue payload for this entity."""
        issues_by_key = self.coordinator.data.get(ATTR_ISSUES_BY_KEY, {})
        if not isinstance(issues_by_key, dict):
            return {}
        issue = issues_by_key.get(self._issue_key)
        if not isinstance(issue, dict):
            return {}
        return issue
