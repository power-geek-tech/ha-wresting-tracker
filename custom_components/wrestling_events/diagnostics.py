"""Diagnostics of Wrestling Tracker (the API key is redacted)."""

from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.core import HomeAssistant

from .const import CONF_API_KEY
from .coordinator import WrestlingConfigEntry

TO_REDACT = {CONF_API_KEY}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: WrestlingConfigEntry
) -> dict[str, Any]:
    """Return diagnostics: options, scan status, the cached shows (no results)."""
    coordinator = entry.runtime_data
    status = coordinator.data.status
    return {
        "data": async_redact_data(dict(entry.data), TO_REDACT),
        "options": dict(entry.options),
        "status": {
            "state": status.state,
            "last_success": status.last_success.isoformat() if status.last_success else None,
            "last_error": status.last_error,
            "pending_days": status.pending_days,
            "total_days": status.total_days,
            "days_at_free_limit": status.days_at_free_limit,
            "premium": coordinator.client.premium,
        },
        "shows": [
            {
                "id": show.id,
                "promotion": show.promotion,
                "name": show.name,
                "kind": show.kind,
                "date": show.date.isoformat(),
                "start": show.start.isoformat() if show.start else None,
                "card_length": len(show.card),
            }
            for show in coordinator.data.shows
        ],
    }
