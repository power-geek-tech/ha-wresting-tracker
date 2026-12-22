"""Calendars of Wrestling Tracker: one per followed promotion, plus a combined one."""

from __future__ import annotations

from datetime import datetime, timedelta

from homeassistant.components.calendar import CalendarEntity, CalendarEvent
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .coordinator import WrestlingConfigEntry, WrestlingEventsCoordinator
from .entity import SCOPE_ALL, WrestlingEntity
from .models import Show, calendar_description, sort_key
from .promotions import promotion_by_key

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: WrestlingConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the calendars."""
    coordinator = entry.runtime_data
    async_add_entities(
        [
            WrestlingCalendar(coordinator, SCOPE_ALL),
            *(WrestlingCalendar(coordinator, key) for key in coordinator.promotions),
        ]
    )


class WrestlingCalendar(WrestlingEntity, CalendarEntity):
    """The shows of a promotion as calendar events."""

    _attr_translation_key = "shows"

    def __init__(self, coordinator: WrestlingEventsCoordinator, scope: str) -> None:
        """Init. The combined calendar starts disabled (it repeats the others)."""
        super().__init__(coordinator, scope, "calendar")
        if scope == SCOPE_ALL:
            self._attr_entity_registry_enabled_default = False

    def _event(self, show: Show) -> CalendarEvent:
        promotion = promotion_by_key(show.promotion)
        summary = f"{promotion.name if promotion else show.promotion} – {show.name}"
        if show.start is not None:
            start: datetime | object = show.start.astimezone(self.tz)
            end = show.end.astimezone(self.tz) if show.end else show.start
        else:
            start = show.local_date
            end = show.local_date + timedelta(days=1)
        return CalendarEvent(
            start=start,  # type: ignore[arg-type]
            end=end,  # type: ignore[arg-type]
            summary=summary,
            description=calendar_description(
                show, show_results=self.coordinator.show_results, tz=self.tz
            ),
            location=show.location,
            uid=f"{show.id}@thesportsdb.com",
        )

    @property
    def event(self) -> CalendarEvent | None:
        """The current or next show."""
        show = next(
            (show for show in self.upcoming_shows() if not show.venue_schedule_on_hold), None
        )
        return self._event(show) if show else None

    async def async_get_events(
        self, hass: HomeAssistant, start_date: datetime, end_date: datetime
    ) -> list[CalendarEvent]:
        """Shows overlapping a time range."""
        filters = self.scope_filters
        events: list[tuple[tuple, CalendarEvent]] = []
        for show in self.coordinator.data.shows:
            if show.venue_schedule_on_hold or not filters.accepts(show):
                continue
            if show.start is not None:
                begin, finish = show.start, show.end or show.start
            else:
                begin = dt_util.start_of_local_day(show.local_date)
                finish = begin + timedelta(days=1)
            if begin < end_date and finish > start_date:
                events.append((sort_key(show, self.tz), self._event(show)))
        events.sort(key=lambda item: item[0])
        return [event for _, event in events]
