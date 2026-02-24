"""Binary sensor platform for Jira Tracker."""

from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceEntryType
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import ATTR_CHANGED_KEYS, ATTR_ENTRY_ID, DOMAIN
from .coordinator import JiraTrackerCoordinator


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Jira Tracker binary sensors from a config entry."""
    coordinator: JiraTrackerCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([JiraQueueChangedBinarySensor(coordinator, entry)])


class JiraQueueChangedBinarySensor(CoordinatorEntity[JiraTrackerCoordinator], BinarySensorEntity):
    """Binary sensor that turns on when queue changed since the previous poll."""

    _attr_icon = "mdi:swap-horizontal-bold"

    def __init__(self, coordinator: JiraTrackerCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator)
        self._entry = entry
        self._attr_unique_id = f"{entry.entry_id}_queue_changed"
        self._attr_name = f"{entry.title} Queue Changed"

    @property
    def is_on(self) -> bool:
        """Return true when Jira queue changed since the last poll."""
        return bool(self.coordinator.data.get("changed", False))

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

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return changed issue keys."""
        return {
            ATTR_CHANGED_KEYS: self.coordinator.data.get(ATTR_CHANGED_KEYS, []),
            ATTR_ENTRY_ID: self._entry.entry_id,
        }
