"""Coordinator: what to read from TheSportsDB, when, and the cache.

The program of each followed promotion is read one day per request (see
api.py). Days from yesterday to the day after tomorrow are read again every
``near_refresh_hours`` (default 3 h), farther days every ``far_refresh_hours``
(default 24 h). Days never read come first, then the nearest ones. A
background task wakes up every minute, runs what is due (spaced by the
client), and refreshes the time-based states.

Caching: every show read is kept in ``.storage/wrestling_events.<entry id>``
with the time each day was read, so a restart only reads what is due and a
failed request never erases anything. A day that had shows has to answer "no
shows" twice in a row before they are removed.

The scan design (day jobs, near/far ages, never-read-first ordering) is
adapted from gladys-wrestling-events by William Deren (Apache License 2.0);
ported to Python and modified.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from homeassistant.util import dt as dt_util

from .api import (
    SportsDbAuthError,
    SportsDbClient,
    SportsDbError,
    SportsDbRateLimitError,
)
from .const import (
    CONF_FAR_REFRESH_HOURS,
    CONF_HIDDEN_SERIES,
    CONF_HORIZON_DAYS,
    CONF_KINDS,
    CONF_NEAR_REFRESH_HOURS,
    CONF_PROMOTIONS,
    CONF_SHOW_RESULTS,
    DEFAULT_FAR_REFRESH_HOURS,
    DEFAULT_HORIZON_DAYS,
    DEFAULT_KINDS,
    DEFAULT_NEAR_REFRESH_HOURS,
    DEFAULT_PROMOTIONS,
    DOMAIN,
    EMPTY_ANSWERS_BEFORE_REMOVAL,
    EVENT_CARD_CHANGED,
    FREE_DAY_EVENT_LIMIT,
    KEEP_DAYS,
    MIN_FAR_REFRESH_HOURS,
    MIN_NEAR_REFRESH_HOURS,
    NEAR_DAYS,
    RETRY_AFTER,
    STALE_AFTER,
    STATUS_ERROR,
    STATUS_INVALID_KEY,
    STATUS_LOADING,
    STATUS_OK,
    STATUS_RATE_LIMITED,
    STORAGE_VERSION,
    TICK,
)
from .models import Filters, Show, looks_like_results, normalize_event, parse_card
from .promotions import promotion_by_key
from .viewing import ViewingSchedules

_LOGGER = logging.getLogger(__name__)

type WrestlingConfigEntry = ConfigEntry[WrestlingEventsCoordinator]


@dataclass(frozen=True, slots=True)
class DayJob:
    """One request: one promotion on one day."""

    promotion: str
    day: date
    max_age: timedelta

    @property
    def key(self) -> str:
        """Key of the coverage map."""
        return f"{self.promotion}|{self.day.isoformat()}"


@dataclass(slots=True)
class ScanStatus:
    """What the status sensor shows."""

    state: str = STATUS_LOADING
    last_success: datetime | None = None
    last_attempt: datetime | None = None
    last_error: str | None = None
    paused_until: datetime | None = None
    pending_days: int = 0
    due_days: int = 0
    total_days: int = 0
    days_at_free_limit: list[str] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class WrestlingData:
    """Snapshot handed to the entities."""

    shows: tuple[Show, ...]
    status: ScanStatus


class WrestlingEventsCoordinator(DataUpdateCoordinator[WrestlingData]):
    """Holds the cache and runs the scan. No polling interval: push-style."""

    config_entry: WrestlingConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        entry: WrestlingConfigEntry,
        client: SportsDbClient,
        viewing: ViewingSchedules | None = None,
    ) -> None:
        """Init the coordinator."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=None,
            always_update=True,
        )
        self.client = client
        self.viewing = viewing
        self._store: Store[dict[str, Any]] = Store(
            hass, STORAGE_VERSION, f"{DOMAIN}.{entry.entry_id}"
        )
        self._shows: dict[str, Show] = {}
        self._coverage: dict[str, datetime] = {}
        self._empty_answers: dict[str, int] = {}
        self._failed_at: dict[str, datetime] = {}
        self._at_free_limit: set[str] = set()
        self._auth_failed = False
        self.status = ScanStatus()
        self._wake = asyncio.Event()

    # --- options -----------------------------------------------------------

    @property
    def options(self) -> dict[str, Any]:
        """Options merged over the initial data."""
        return {**self.config_entry.data, **self.config_entry.options}

    @property
    def promotions(self) -> list[str]:
        """Followed promotion keys, known ones only."""
        keys = self.options.get(CONF_PROMOTIONS) or DEFAULT_PROMOTIONS
        return [key for key in keys if promotion_by_key(key)]

    @property
    def show_results(self) -> bool:
        """Whether results (spoilers) are shown."""
        return bool(self.options.get(CONF_SHOW_RESULTS, False))

    @property
    def horizon_days(self) -> int:
        """How many days ahead are read."""
        return int(self.options.get(CONF_HORIZON_DAYS, DEFAULT_HORIZON_DAYS))

    @property
    def filters(self) -> Filters:
        """The user's filters."""
        kinds = self.options.get(CONF_KINDS) or DEFAULT_KINDS
        hidden = self.options.get(CONF_HIDDEN_SERIES) or []
        return Filters(
            promotions=frozenset(self.promotions),
            kinds=frozenset(kinds),
            hidden_series=frozenset(s.strip().casefold() for s in hidden if s.strip()),
        )

    @property
    def near_max_age(self) -> timedelta:
        """Refresh age of near days."""
        hours = self.options.get(CONF_NEAR_REFRESH_HOURS, DEFAULT_NEAR_REFRESH_HOURS)
        return timedelta(hours=max(MIN_NEAR_REFRESH_HOURS, float(hours)))

    @property
    def far_max_age(self) -> timedelta:
        """Refresh age of farther days."""
        hours = self.options.get(CONF_FAR_REFRESH_HOURS, DEFAULT_FAR_REFRESH_HOURS)
        return timedelta(hours=max(MIN_FAR_REFRESH_HOURS, float(hours)))

    # --- cache ---------------------------------------------------------------

    async def async_load(self) -> None:
        """Load the cache and publish it (no network)."""
        stored = await self._store.async_load() or {}
        for raw in (stored.get("shows") or {}).values():
            show = Show.from_storage(raw)
            if show is None:
                continue
            if not self.show_results:
                # Results may have been stored while they were on.
                show.result = show.video = show.status = None
            self._shows[show.id] = show
        for key, value in (stored.get("coverage") or {}).items():
            parsed = dt_util.parse_datetime(value) if isinstance(value, str) else None
            if parsed is not None:
                self._coverage[key] = parsed
        if stored.get("show_results") != self.show_results:
            # Results turned on: read everything again to get them.
            self._coverage.clear()
        self._empty_answers = {k: int(v) for k, v in (stored.get("empty_answers") or {}).items()}
        last = stored.get("last_success")
        self.status.last_success = dt_util.parse_datetime(last) if last else None
        self._prune(dt_util.utcnow())
        self._publish()

    @callback
    def _data_to_save(self) -> dict[str, Any]:
        return {
            "shows": {sid: show.to_storage() for sid, show in self._shows.items()},
            "coverage": {k: v.isoformat() for k, v in self._coverage.items()},
            "empty_answers": self._empty_answers,
            "last_success": (
                self.status.last_success.isoformat() if self.status.last_success else None
            ),
            "show_results": self.show_results,
        }

    async def async_flush(self) -> None:
        """Write the cache now (unload)."""
        await self._store.async_save(self._data_to_save())

    async def async_remove_cache(self) -> None:
        """Delete the cache (entry removed)."""
        await self._store.async_remove()

    # --- scan ----------------------------------------------------------------

    def window_jobs(self, now: datetime) -> list[DayJob]:
        """Every day job of the window, due or not."""
        today = dt_util.as_local(now).date()
        jobs: list[DayJob] = []
        for offset in range(-1, self.horizon_days + 2):
            day = today + timedelta(days=offset)
            age = self.near_max_age if offset <= NEAR_DAYS else self.far_max_age
            jobs.extend(DayJob(promotion, day, age) for promotion in self.promotions)
        return jobs

    def _is_due(self, job: DayJob, now: datetime) -> bool:
        failed = self._failed_at.get(job.key)
        if failed is not None and now - failed < RETRY_AFTER:
            return False
        if self._empty_answers.get(job.key):
            # Confirm a suspicious empty answer soon, not in a day.
            covered = self._coverage.get(job.key)
            return covered is None or now - covered >= RETRY_AFTER
        covered = self._coverage.get(job.key)
        return covered is None or now - covered >= job.max_age

    def due_jobs(self, now: datetime) -> list[DayJob]:
        """Due jobs: never-read days first, then the nearest."""
        due = [job for job in self.window_jobs(now) if self._is_due(job, now)]
        due.sort(key=lambda job: (job.key in self._coverage, job.day, job.promotion))
        return due

    def _prune(self, now: datetime) -> None:
        today = dt_util.as_local(now).date()
        oldest = today - timedelta(days=KEEP_DAYS)
        # Keep the extra upstream day used to cover time-zone boundaries.
        latest = today + timedelta(days=self.horizon_days + 1)
        followed = set(self.promotions)
        self._shows = {
            sid: show
            for sid, show in self._shows.items()
            if show.promotion in followed and oldest <= show.date <= latest
        }
        current = {job.key for job in self.window_jobs(now)}
        self._coverage = {k: v for k, v in self._coverage.items() if k in current}
        self._empty_answers = {k: v for k, v in self._empty_answers.items() if k in current}
        self._at_free_limit &= current

    async def _async_run_job(self, job: DayJob, now: datetime) -> bool:
        """Run one job. Returns True when the shows changed."""
        promotion = promotion_by_key(job.promotion)
        assert promotion is not None
        raw = await self.client.async_events_of_day(promotion.league_id, job.day)
        answered = [
            show
            for event in raw
            if (show := normalize_event(event, include_results=self.show_results))
            and show.promotion == job.promotion
            and show.date == job.day
        ]
        if not self.client.premium and len(raw) >= FREE_DAY_EVENT_LIMIT:
            self._at_free_limit.add(job.key)
            _LOGGER.debug("%s: %s events, the most the free key answers", job.key, len(raw))
        else:
            self._at_free_limit.discard(job.key)

        kept = {
            sid: show
            for sid, show in self._shows.items()
            if show.promotion == job.promotion and show.date == job.day
        }
        if not answered and kept:
            strikes = self._empty_answers.get(job.key, 0) + 1
            if strikes < EMPTY_ANSWERS_BEFORE_REMOVAL:
                self._empty_answers[job.key] = strikes
                self._coverage[job.key] = now
                _LOGGER.debug("%s: empty answer, keeping %s cached shows", job.key, len(kept))
                return False
        self._empty_answers.pop(job.key, None)

        changed = set(kept) != {show.id for show in answered} or any(
            kept.get(show.id) != show for show in answered
        )
        for sid in kept:
            self._shows.pop(sid, None)
        for show in answered:
            self._shows[show.id] = show
            previous = kept.get(show.id)
            if previous and previous.card != show.card:
                self._notify_card_change(previous, show, now)
        self._coverage[job.key] = now
        return changed

    @callback
    def _notify_card_change(self, previous: Show, show: Show, now: datetime) -> None:
        """Emit changes to identifiable pre-show matches for followed shows."""
        if (
            show.postponed
            or show.local_date < dt_util.as_local(now).date()
            or (show.start and show.start <= now)
            or not self.filters.accepts(show)
            or looks_like_results(previous.card)
            or looks_like_results(show.card)
        ):
            return
        before = {match.text.casefold(): match.text for match in parse_card(previous.card).matches}
        after = {match.text.casefold(): match.text for match in parse_card(show.card).matches}
        # Providers can temporarily blank out a card. A nonempty match list
        # is required before treating an absence as a change.
        if after and before.keys() != after.keys():
            self.hass.bus.async_fire(
                EVENT_CARD_CHANGED,
                {
                    "show_id": show.id,
                    "promotion": show.promotion,
                    "show_name": show.name,
                    "added_matches": [text for key, text in after.items() if key not in before],
                    "removed_matches": [text for key, text in before.items() if key not in after],
                    "source": show.url,
                },
            )

    async def async_run_due(self, max_jobs: int | None = None) -> int:
        """Run the due jobs one after the other. Returns how many ran."""
        if self._auth_failed:
            return 0
        count = 0
        self._prune(dt_util.utcnow())
        while max_jobs is None or count < max_jobs:
            now = dt_util.utcnow()
            if self.client.paused_for > 0:
                break
            due = self.due_jobs(now)
            if not due:
                break
            job = due[0]
            self.status.last_attempt = now
            try:
                changed = await self._async_run_job(job, now)
            except SportsDbRateLimitError as err:
                _LOGGER.warning(
                    "TheSportsDB asked to slow down; pausing requests for %s minutes",
                    round(err.retry_after / 60),
                )
                self.status.last_error = str(err)
                break
            except SportsDbAuthError as err:
                _LOGGER.error("TheSportsDB refused the API key: %s", err)
                self.status.last_error = str(err)
                self._auth_failed = True
                self.config_entry.async_start_reauth(self.hass)
                break
            except SportsDbError as err:
                _LOGGER.warning("TheSportsDB %s: %s (cached shows are kept)", job.key, err)
                self.status.last_error = str(err)
                self._failed_at[job.key] = now
                break
            count += 1
            self._failed_at.pop(job.key, None)
            self.status.last_success = now
            self.status.last_error = None
            self._store.async_delay_save(self._data_to_save, 10)
            if changed:
                self._publish()
        self._publish()
        return count

    async def async_scan_forever(self) -> None:
        """Background loop: run what is due, refresh time-based states."""
        while True:
            try:
                await self.async_run_due()
                if (
                    self.viewing
                    and not self._auth_failed
                    and await self.viewing.async_refresh_tv(
                        self.client, tuple(self._shows.values()), dt_util.utcnow()
                    )
                ):
                    self._publish()
            except Exception:
                _LOGGER.exception("Unexpected error while reading TheSportsDB")
            self._wake.clear()
            try:
                async with asyncio.timeout(TICK.total_seconds()):
                    await self._wake.wait()
            except TimeoutError:
                pass

    async def async_refresh_viewing_forever(self) -> None:
        """Update secondary listings without delaying the main schedule."""
        assert self.viewing is not None
        while True:
            await self.viewing.async_refresh(self.promotions, dt_util.utcnow(), self.horizon_days)
            self._publish()
            await asyncio.sleep(3 * 60 * 60)

    @callback
    def async_request_scan(self, near_only: bool = True) -> None:
        """Mark days as due again (refresh action) and wake the loop."""
        now = dt_util.utcnow()
        today = dt_util.as_local(now).date()
        for job in self.window_jobs(now):
            if not near_only or (job.day - today).days <= NEAR_DAYS:
                self._coverage.pop(job.key, None)
        self._failed_at.clear()
        self._wake.set()

    # --- snapshot ----------------------------------------------------------

    def _compute_status(self, now: datetime) -> ScanStatus:
        status = self.status
        jobs = self.window_jobs(now)
        status.total_days = len(jobs)
        status.pending_days = sum(1 for job in jobs if job.key not in self._coverage)
        status.due_days = sum(1 for job in jobs if self._is_due(job, now))
        paused = self.client.paused_for
        status.paused_until = now + timedelta(seconds=paused) if paused else None
        status.days_at_free_limit = sorted(self._at_free_limit)
        if self._auth_failed:
            status.state = STATUS_INVALID_KEY
        elif paused:
            status.state = STATUS_RATE_LIMITED
        elif status.last_error:
            status.state = STATUS_ERROR
        elif status.pending_days:
            status.state = STATUS_LOADING
        else:
            status.state = STATUS_OK
        return status

    def is_stale(self, now: datetime) -> bool:
        """Whether the data has not been refreshed for a long time."""
        last = self.status.last_success
        return last is None or now - last > STALE_AFTER

    @callback
    def _publish(self) -> None:
        now = dt_util.utcnow()
        shows = self._shows.values()
        if self.viewing:
            shows = self.viewing.enrich_shows(shows, now)
        self.async_set_updated_data(
            WrestlingData(shows=tuple(shows), status=self._compute_status(now))
        )

    @callback
    def async_tick(self) -> None:
        """Refresh the time-based states without reading anything."""
        self._publish()
