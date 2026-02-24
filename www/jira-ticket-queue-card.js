class JiraTicketQueueCard extends HTMLElement {
  setConfig(config) {
    if (!config.entity) {
      throw new Error('You need to define an entity (queue sensor)')
    }

    this._config = {
      title: 'Jira Queue',
      ...config,
    }

    if (!this._card) {
      this._card = document.createElement('ha-card')
      this._content = document.createElement('div')
      this._content.className = 'content'
      this._card.appendChild(this._content)
      this.appendChild(this._card)
    }
  }

  set hass(hass) {
    this._hass = hass
    if (!this._config) {
      return
    }

    const queueState = hass.states[this._config.entity]
    if (!queueState) {
      this._renderMissingEntity()
      return
    }

    const entryId = queueState.attributes.jira_tracker_entry_id
    const tickets = this._collectTicketEntities(entryId)
    this._renderTickets(tickets, queueState)
  }

  getCardSize() {
    return 5
  }

  _collectTicketEntities(entryId) {
    const states = this._hass ? this._hass.states : {}

    return Object.entries(states)
      .filter(([entityId, state]) => {
        if (!entityId.startsWith('sensor.')) {
          return false
        }

        return (
          state.attributes &&
          state.attributes.ticket_key &&
          state.attributes.jira_tracker_entry_id === entryId
        )
      })
      .map(([entityId, state]) => ({
        entityId,
        state,
      }))
      .sort((a, b) => this._sortByCreated(a.state, b.state))
  }

  _sortByCreated(aState, bState) {
    const a = Date.parse(aState.attributes.created || '')
    const b = Date.parse(bState.attributes.created || '')

    if (Number.isNaN(a) && Number.isNaN(b)) {
      return 0
    }

    if (Number.isNaN(a)) {
      return 1
    }

    if (Number.isNaN(b)) {
      return -1
    }

    return a - b
  }

  _renderMissingEntity() {
    this._card.header = this._config.title
    this._content.innerHTML = `
      <style>${this._styles()}</style>
      <div class="empty">Entity not found: ${this._escapeHtml(this._config.entity)}</div>
    `
  }

  _renderTickets(tickets, queueState) {
    const total = Number(queueState.state) || tickets.length
    const rows = tickets
      .map(({ entityId, state }) => {
        const attributes = state.attributes || {}
        const work = attributes.work || attributes.ticket_key || entityId
        const status = attributes.status || state.state || 'Unknown'
        const line = `${work} - ${status}`
        const color = this._normalizeColor(attributes.priority_color)

        return `
          <button class="ticket-row ${color}" data-entity="${this._escapeAttr(entityId)}">
            <div class="line">${this._escapeHtml(line)}</div>
            <div class="meta">${this._escapeHtml(this._formatMeta(attributes))}</div>
          </button>
        `
      })
      .join('')

    this._card.header = `${this._config.title} (${total})`
    this._content.innerHTML = `
      <style>${this._styles()}</style>
      <div class="legend">
        <span class="legend-item green">Low</span>
        <span class="legend-item yellow">Medium</span>
        <span class="legend-item orange">High</span>
        <span class="legend-item red">SLA breached</span>
      </div>
      <div class="tickets">
        ${rows || '<div class="empty">No tickets in queue.</div>'}
      </div>
    `

    this._content.querySelectorAll('.ticket-row').forEach((button) => {
      button.addEventListener('click', () => {
        const entityId = button.getAttribute('data-entity')
        if (!entityId) {
          return
        }

        this.dispatchEvent(
          new CustomEvent('hass-more-info', {
            bubbles: true,
            composed: true,
            detail: { entityId },
          }),
        )
      })
    })
  }

  _formatMeta(attributes) {
    const reporter = attributes.reporter || 'Unknown reporter'
    const assignee = attributes.assignee || 'Unassigned'
    return `Reporter: ${reporter} | Assignee: ${assignee}`
  }

  _normalizeColor(color) {
    if (!color) {
      return 'yellow'
    }

    const normalized = String(color).toLowerCase()
    if (['green', 'yellow', 'orange', 'red'].includes(normalized)) {
      return normalized
    }

    return 'yellow'
  }

  _escapeHtml(input) {
    return String(input)
      .replaceAll('&', '&amp;')
      .replaceAll('<', '&lt;')
      .replaceAll('>', '&gt;')
      .replaceAll('"', '&quot;')
      .replaceAll("'", '&#039;')
  }

  _escapeAttr(input) {
    return this._escapeHtml(input).replaceAll('`', '')
  }

  _styles() {
    return `
      .content {
        padding: 12px;
      }

      .legend {
        display: flex;
        gap: 8px;
        flex-wrap: wrap;
        margin-bottom: 10px;
      }

      .legend-item {
        border-radius: 999px;
        padding: 2px 8px;
        font-size: 12px;
        border: 1px solid transparent;
      }

      .legend-item.green { background: #34a853; border-color: #34a85366; }
      .legend-item.yellow { background: #f9ab00; border-color: #f9ab0066; }
      .legend-item.orange { background: #f57c00; border-color: #f57c0066; }
      .legend-item.red { background: #ea4335; border-color: #ea433566; }

      .tickets {
        display: flex;
        flex-direction: column;
        gap: 8px;
      }

      .ticket-row {
        width: 100%;
        text-align: left;
        padding: 10px 12px;
        border: 1px solid var(--divider-color);
        border-left-width: 6px;
        border-radius: 10px;
        background: var(--card-background-color);
        color: var(--primary-text-color);
        cursor: pointer;
      }

      .ticket-row:hover {
        filter: brightness(0.98);
      }

      .ticket-row.green { border-left-color: #34a853; }
      .ticket-row.yellow { border-left-color: #f9ab00; }
      .ticket-row.orange { border-left-color: #f57c00; }
      .ticket-row.red { border-left-color: #ea4335; }

      .line {
        font-weight: 600;
        margin-bottom: 4px;
      }

      .meta {
        font-size: 12px;
        color: var(--secondary-text-color);
      }

      .empty {
        padding: 8px 0;
        color: var(--secondary-text-color);
      }
    `
  }
}

if (!customElements.get('jira-ticket-queue-card')) {
  customElements.define('jira-ticket-queue-card', JiraTicketQueueCard)
}

window.customCards = window.customCards || []
window.customCards.push({
  type: 'jira-ticket-queue-card',
  name: 'Jira Ticket Queue Card',
  description:
    'Displays Jira queue tickets with priority/SLA colors and more-info support.',
})
