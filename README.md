# Jira Tracker for Home Assistant

A custom Home Assistant integration that polls a Jira queue every 15 minutes and exposes queue/ticket entities for Lovelace.

## Features

- Jira Cloud authentication with `email + API token`
- Queue polling every 15 minutes
- Change detection between polls
- Ticket-level entities (one sensor per open ticket)
- SLA-aware color metadata:
  - `green` for low
  - `yellow` for medium
  - `orange` for high
  - `red` if ticket age is more than 14 days (overrides priority)

## Installation (manual)

1. Copy `custom_components/jira_tracker` into your Home Assistant `custom_components` directory.
2. Restart Home Assistant.
3. Go to `Settings -> Devices & services -> Add integration`.
4. Search for `Jira Tracker`.

## Installation (HACS)

1. Push this repository to GitHub.
2. In HACS, add it as a custom repository of type `Integration`.
3. Install `Jira Tracker` from HACS.
4. Restart Home Assistant and add the integration.

## Configuration fields

- `Name`: Display name in Home Assistant.
- `Jira URL`: Example `https://your-domain.atlassian.net` or your custom Jira domain.
- `Email`: Jira account email.
- `API token`: Jira API token.
- `JQL query`: Queue query to monitor.
- `Use scoped API token`: Enable if your Atlassian org only allows scoped tokens.
- `Cloud ID (optional)`: Required for scoped-token mode if auto-detection fails.
- `Verify SSL certificate`: Disable only for trusted/self-hosted setups.

If scoped-token mode is enabled, the integration calls Atlassian gateway APIs at
`https://api.atlassian.com/ex/jira/<cloud_id>/...`. Cloud ID is auto-detected from
`<jira_url>/_edge/tenant_info` when possible.

## Recommended JQL

```jql
status IN (Open, "In Progress", "Waiting for customer")
AND "assigned group[group picker (single group)]" = ESM-IC-CoSpace
ORDER BY created ASC
```

## Exposed entities

- `sensor.<integration_name>_queue_count`
- `sensor.<integration_name>_queue`
- `binary_sensor.<integration_name>_queue_changed`
- `sensor.<integration_name>_<ticket_key>` for each open ticket

Each ticket entity includes attributes for:
- `work` (ticket number + title)
- `reporter`
- `status`
- `assignee`
- `priority`
- `created`
- `updated`
- `priority_color`
- `sla_breached`
- `url`

## Card UI with standard More Info

This repository includes `/www/jira-ticket-queue-card.js`, a lightweight custom card that:
- displays each row as `{work} - {status}`
- applies the required color mapping
- opens Home Assistant's standard More Info panel on click

### 1) Add card resource

Copy `www/jira-ticket-queue-card.js` into `/config/www/jira-ticket-queue-card.js` and add this Lovelace resource:

```yaml
url: /local/jira-ticket-queue-card.js
type: module
```

### 2) Add the card

```yaml
type: custom:jira-ticket-queue-card
title: Collaboration Space Tickets
entity: sensor.jira_tracker_queue
```

Use your actual queue entity ID.

## Security

Do not commit API tokens to git. If a token has been shared in plain text, revoke and regenerate it.
