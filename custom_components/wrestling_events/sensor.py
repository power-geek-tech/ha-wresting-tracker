"""Sensors of Wrestling Tracker."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .const import CONF_MAX_LISTED, DEFAULT_MAX_LISTED, STATUSES
from .coordinator import WrestlingConfigEntry, WrestlingEventsCoordinator
from .entity import SCOPE_ALL, WrestlingEntity
from .models import Show, show_payload

PARALLEL_UPDATES = 0

# Cards and lists can be large: keep them out of the recorder database.
_BIG = frozenset({"show", "shows", "next_by_show", "matches", "card", "notes", "result"})


async def async_setup_entry(
    hass: HomeAssistant,
    entry: WrestlingConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the sensors."""
    coordinator = entry.runtime_data
    entities: list[SensorEntity] = [WrestlingStatusSensor(coordinator)]
    for scope in [SCOPE_ALL, *coordinator.promotions]:
        entities += [
            NextShowSensor(coordinator, scope),
            NextShowStartSensor(coordinator, scope),
            UpcomingShowsSensor(coordinator, scope),
        ]
        if coordinator.viewing and coordinator.viewing.country != "off":
            entities.append(NextBroadcastSensor(coordinator, scope))
    async_add_entities(entities)


class NextShowSensor(WrestlingEntity, SensorEntity):
    """The name of the next show; its details in attributes."""

    _attr_translation_key = "next_show"
    _unrecorded_attributes = _BIG

    def __init__(self, coordinator: WrestlingEventsCoordinator, scope: str) -> None:
        """Init."""
        super().__init__(coordinator, scope, "next_show")

    @property
    def native_value(self) -> str | None:
        """Name of the next show, unknown when none is known."""
        shows = self.upcoming_shows()
        return shows[0].name[:255] if shows else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """The show (schema v1), or nulls."""
        now = dt_util.utcnow()
        shows = self.upcoming_shows(now)
        attrs = self.contract_attributes("next_show")
        attrs["show"] = (
            show_payload(shows[0], tz=self.tz, now=now, show_results=self.coordinator.show_results)
            if shows
            else None
        )
        return attrs


class NextShowStartSensor(WrestlingEntity, SensorEntity):
    """When the next show starts; unknown while its time is not announced."""

    _attr_translation_key = "next_show_start"
    _attr_device_class = SensorDeviceClass.TIMESTAMP

    def __init__(self, coordinator: WrestlingEventsCoordinator, scope: str) -> None:
        """Init."""
        super().__init__(coordinator, scope, "next_show_start")

    def _next(self) -> Show | None:
        return next(
            (show for show in self.upcoming_shows() if not show.venue_schedule_on_hold), None
        )

    @property
    def native_value(self) -> datetime | None:
        """Start of the next show (UTC)."""
        show = self._next()
        return show.start if show else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Name, date and whether the time is confirmed."""
        attrs = self.contract_attributes("next_show_start")
        show = self._next()
        attrs.update(
            show_id=show.id if show else None,
            show_name=show.name if show else None,
            date=show.day(self.tz).isoformat() if show else None,
            time_confirmed=show.time_confirmed if show else None,
        )
        return attrs


class NextBroadcastSensor(WrestlingEntity, SensorEntity):
    """The next listed airing for use in time-triggered automations."""

    _attr_translation_key = "next_broadcast"
    _attr_device_class = SensorDeviceClass.TIMESTAMP

    def __init__(self, coordinator: WrestlingEventsCoordinator, scope: str) -> None:
        super().__init__(coordinator, scope, "next_broadcast")

    def _next(self) -> tuple[datetime, Show] | None:
        # Keep the timestamp in place during the minute it fires so the
        # coordinator tick cannot cancel a time trigger at the same instant.
        earliest = dt_util.utcnow() - timedelta(minutes=1)
        filters = self.scope_filters
        return min(
            (
                (start, show)
                for show in self.coordinator.data.shows
                if (start := show.broadcast_start)
                and start > earliest
                and not show.postponed
                and filters.accepts(show)
            ),
            key=lambda item: (item[0], item[1].id),
            default=None,
        )

    @property
    def native_value(self) -> datetime | None:
        airing = self._next()
        return airing[0] if airing else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        attrs = self.contract_attributes("next_broadcast")
        if airing := self._next():
            show = airing[1]
            attrs.update(
                show_id=show.id,
                show_name=show.name,
                broadcast_source=show.broadcast_source,
                broadcast_country=show.broadcast_country,
                broadcast_channels=show.broadcast_channels,
                watch_provider=show.watch_provider,
                watch_url=show.watch_url,
            )
        return attrs


class UpcomingShowsSensor(WrestlingEntity, SensorEntity):
    """How many upcoming shows are known; the list in attributes."""

    _attr_translation_key = "upcoming_shows"
    _unrecorded_attributes = _BIG

    def __init__(self, coordinator: WrestlingEventsCoordinator, scope: str) -> None:
        """Init."""
        super().__init__(coordinator, scope, "upcoming_shows")

    @property
    def native_value(self) -> int:
        """Count of upcoming shows in the window."""
        return len(self.upcoming_shows(include_broadcast=True))

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """The first shows (schema v1)."""
        now = dt_util.utcnow()
        limit = int(self.coordinator.options.get(CONF_MAX_LISTED, DEFAULT_MAX_LISTED))
        shows = self.upcoming_shows(now, include_broadcast=True)
        attrs = self.contract_attributes("upcoming_shows")
        attrs["shows"] = [
            show_payload(show, tz=self.tz, now=now, show_results=self.coordinator.show_results)
            for show in shows[:limit]
        ]
        # Preserve the next episode of each series even when the main list is capped.
        listed_keys = {show.show_key for show in shows[:limit]}
        next_by_show = {}
        for show in shows[limit:]:
            if (key := show.show_key) and key not in listed_keys and key not in next_by_show:
                next_by_show[key] = show_payload(
                    show, tz=self.tz, now=now, show_results=self.coordinator.show_results
                )
        attrs["next_by_show"] = next_by_show
        attrs["listed"] = len(attrs["shows"])
        attrs["total"] = len(shows)
        return attrs


class WrestlingStatusSensor(WrestlingEntity, SensorEntity):
    """Health of the data: ok, loading, rate_limited, error, invalid_key."""

    _attr_translation_key = "status"
    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = list(STATUSES)  # noqa: RUF012 - HA attribute convention
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: WrestlingEventsCoordinator) -> None:
        """Init."""
        super().__init__(coordinator, SCOPE_ALL, "status")

    @property
    def native_value(self) -> str:
        """The status."""
        return self.coordinator.data.status.state

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Details of the scan."""
        status = self.coordinator.data.status
        attrs = self.contract_attributes("status")
        attrs.update(
            last_attempt=status.last_attempt.isoformat() if status.last_attempt else None,
            last_error=status.last_error,
            paused_until=status.paused_until.isoformat() if status.paused_until else None,
            days_read=status.total_days - status.pending_days,
            days_pending=status.pending_days,
            days_due=status.due_days,
            days_total=status.total_days,
            days_at_free_limit=status.days_at_free_limit,
            premium_key=self.coordinator.client.premium,
            request_interval_seconds=self.coordinator.client.request_interval,
            promotions=self.coordinator.promotions,
            cached_shows=len(self.coordinator.data.shows),
        )
        return attrs
