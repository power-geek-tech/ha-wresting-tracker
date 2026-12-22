"""Actions of Wrestling Tracker."""

from __future__ import annotations

from typing import Any

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import (
    HomeAssistant,
    ServiceCall,
    ServiceResponse,
    SupportsResponse,
    callback,
)
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.util import dt as dt_util
import voluptuous as vol

from .const import (
    DOMAIN,
    KINDS,
    SCHEMA_VERSION,
    SERVICE_GET_SHOWS,
    SERVICE_GET_WRESTLER,
    SERVICE_REFRESH,
)
from .coordinator import WrestlingEventsCoordinator
from .models import Filters, show_payload, upcoming
from .profiles import WrestlerProfiles
from .promotions import BY_KEY

ATTR_PROMOTIONS = "promotions"
ATTR_KINDS = "kinds"
ATTR_DAYS = "days"
ATTR_LIMIT = "limit"
ATTR_INCLUDE_CARD = "include_card"
ATTR_ALL_DAYS = "all_days"

GET_SHOWS_SCHEMA = vol.Schema(
    {
        vol.Optional(ATTR_PROMOTIONS): vol.All(cv.ensure_list, [vol.In(list(BY_KEY))]),
        vol.Optional(ATTR_KINDS): vol.All(cv.ensure_list, [vol.In(list(KINDS))]),
        vol.Optional(ATTR_DAYS): vol.All(vol.Coerce(int), vol.Range(min=0, max=366)),
        vol.Optional(ATTR_LIMIT, default=20): vol.All(vol.Coerce(int), vol.Range(min=1, max=200)),
        vol.Optional(ATTR_INCLUDE_CARD, default=True): cv.boolean,
    }
)
REFRESH_SCHEMA = vol.Schema({vol.Optional(ATTR_ALL_DAYS, default=False): cv.boolean})


def _coordinator(hass: HomeAssistant) -> WrestlingEventsCoordinator:
    for entry in hass.config_entries.async_entries(DOMAIN):
        if entry.state is ConfigEntryState.LOADED:
            return entry.runtime_data
    raise ServiceValidationError(translation_domain=DOMAIN, translation_key="not_loaded")


@callback
def async_setup_services(hass: HomeAssistant) -> None:
    """Register the actions."""
    profiles = WrestlerProfiles(async_get_clientsession(hass))

    async def get_shows(call: ServiceCall) -> ServiceResponse:
        coordinator = _coordinator(hass)
        followed = set(coordinator.promotions)
        asked = set(call.data.get(ATTR_PROMOTIONS) or followed)
        not_followed = asked - followed
        if not_followed:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="not_followed",
                translation_placeholders={"promotions": ", ".join(sorted(not_followed))},
            )
        base = coordinator.filters
        filters = Filters(
            promotions=frozenset(asked),
            kinds=frozenset(call.data.get(ATTR_KINDS) or base.kinds or KINDS),
            hidden_series=base.hidden_series,
        )
        now = dt_util.utcnow()
        tz = dt_util.get_default_time_zone()
        shows = upcoming(
            list(coordinator.data.shows),
            now=now,
            tz=tz,
            filters=filters,
            days=call.data.get(ATTR_DAYS),
        )
        status = coordinator.data.status
        result: dict[str, Any] = {
            "wrestling_events_schema": SCHEMA_VERSION,
            "spoiler_protection": not coordinator.show_results,
            "data_stale": coordinator.is_stale(now),
            "last_success": status.last_success.isoformat() if status.last_success else None,
            "status": status.state,
            "total": len(shows),
            "shows": [
                show_payload(
                    show,
                    tz=tz,
                    now=now,
                    show_results=coordinator.show_results,
                    include_card=call.data[ATTR_INCLUDE_CARD],
                )
                for show in shows[: call.data[ATTR_LIMIT]]
            ],
        }
        return result

    async def refresh(call: ServiceCall) -> None:
        _coordinator(hass).async_request_scan(near_only=not call.data[ATTR_ALL_DAYS])

    async def get_wrestler(call: ServiceCall) -> ServiceResponse:
        _coordinator(hass)
        return await profiles.async_get(call.data["name"])

    hass.services.async_register(
        DOMAIN,
        SERVICE_GET_SHOWS,
        get_shows,
        schema=GET_SHOWS_SCHEMA,
        supports_response=SupportsResponse.ONLY,
    )
    hass.services.async_register(DOMAIN, SERVICE_REFRESH, refresh, schema=REFRESH_SCHEMA)
    hass.services.async_register(
        DOMAIN,
        SERVICE_GET_WRESTLER,
        get_wrestler,
        schema=vol.Schema(
            {vol.Required("name"): vol.All(cv.string, str.strip, vol.Length(min=1, max=120))}
        ),
        supports_response=SupportsResponse.ONLY,
    )
