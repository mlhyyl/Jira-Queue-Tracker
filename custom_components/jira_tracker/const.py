"""Constants for Jira Tracker."""

from __future__ import annotations

DOMAIN = "jira_tracker"
PLATFORMS: list[str] = ["sensor", "binary_sensor"]

CONF_API_TOKEN = "api_token"
CONF_JQL = "jql"
CONF_USE_SCOPED_TOKEN = "use_scoped_token"
CONF_CLOUD_ID = "cloud_id"

DEFAULT_NAME = "Jira Tracker"
DEFAULT_JQL = "assignee = currentUser() AND resolution = Unresolved ORDER BY updated DESC"
DEFAULT_SCAN_INTERVAL_MINUTES = 15

ATTR_CHANGED_KEYS = "changed_keys"
ATTR_ISSUES = "issues"
ATTR_JQL = "jql"
ATTR_ENTRY_ID = "jira_tracker_entry_id"
ATTR_ISSUES_BY_KEY = "issues_by_key"
ATTR_WORK = "work"
ATTR_DISPLAY = "display"
ATTR_PRIORITY_COLOR = "priority_color"
ATTR_SLA_BREACHED = "sla_breached"
ATTR_FETCH_INFO = "fetch_info"
