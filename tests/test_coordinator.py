"""Scan scheduling, caching and failure handling of the coordinator."""

from __future__ import annotations

import asyncio
from datetime import date, timedelta
from typing import Any

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.wrestling_events.api import (
    SportsDbAuthError,
    SportsDbConnectionError,
    SportsDbRateLimitError,
)
from custom_components.wrestling_events.const import (
    CONF_API_KEY,
    CONF_HORIZON_DAYS,
    CONF_KINDS,
    CONF_PROMOTIONS,
    CONF_SHOW_RESULTS,
    DOMAIN,
    EVENT_CARD_CHANGED,
    STATUS_ERROR,
    STATUS_INVALID_KEY,
    STATUS_LOADING,
    STATUS_OK,
    STATUS_RATE_LIMITED,
)
from custom_components.wrestling_events.coordinator import WrestlingEventsCoordinator

from .conftest import events

LEAGUES = {"4444": "wwe", "4563": "aew"}
REAL_DAYS = {
    ("4444", "2026-12-21"): "day-wwe-2026-12-21.json",
    ("4444", "2026-12-22"): "day-wwe-2026-12-22.json",
    ("4444", "2026-12-25"): "day-wwe-2026-12-25.json",
    ("4444", "2026-12-29"): "day-wwe-2026-12-29.json",
    ("4563", "2026-12-24"): "day-aew-2026-12-24.json",
}


class FakeClient:
    """Answers from the real fixtures; failures on demand."""

    def __init__(self) -> None:
        self.premium = False
        self.paused_for = 0.0
        self.request_interval = 7.0
        self.calls: list[tuple[str, str]] = []
        self.answers: dict[tuple[str, str], Any] = {}

    async def async_events_of_day(self, league: str, day: date) -> list[dict[str, Any]]:
        key = (league, day.isoformat())
        self.calls.append(key)
        answer = self.answers.get(key)
        if isinstance(answer, Exception):
            if isinstance(answer, SportsDbRateLimitError):
                self.paused_for = answer.retry_after
            raise answer
        if answer is not None:
            return answer
        fixture = REAL_DAYS.get(key)
        return events(fixture) if fixture else []


@pytest.fixture
async def setup(hass: HomeAssistant, freezer: FrozenDateTimeFactory):
    """A coordinator on 2026-12-20 noon in New York, following WWE and AEW, 10 days."""
    await hass.config.async_set_time_zone("America/New_York")
    freezer.move_to("2026-12-20T17:00:00+00:00")

    async def make(**options: Any) -> tuple[WrestlingEventsCoordinator, FakeClient]:
        entry = MockConfigEntry(
            domain=DOMAIN,
            data={CONF_API_KEY: ""},
            options={
                CONF_PROMOTIONS: ["wwe", "aew"],
                CONF_KINDS: ["weekly", "tour", "special"],
                CONF_HORIZON_DAYS: 10,
                CONF_SHOW_RESULTS: False,
                **options,
            },
        )
        entry.add_to_hass(hass)
        client = FakeClient()
        coordinator = WrestlingEventsCoordinator(hass, entry, client)  # type: ignore[arg-type]
        await coordinator.async_load()
        return coordinator, client

    return make


async def test_card_change_events_skip_reordering_and_results(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, setup
) -> None:
    """Only meaningful, spoiler-filtered updates emit an automation event."""
    coordinator, client = await setup()
    raw = events("day-wwe-2026-12-21.json")[0]
    client.answers["4444", "2026-12-21"] = [dict(raw, strDescriptionEN="A vs. B")]
    changes = []
    hass.bus.async_listen(EVENT_CARD_CHANGED, changes.append)
    await coordinator.async_run_due()
    assert changes == []

    freezer.move_to("2026-12-20T21:00:00+00:00")
    client.answers["4444", "2026-12-21"] = [dict(raw, strDescriptionEN="C vs. D\n\nA vs. B")]
    await coordinator.async_run_due()
    await hass.async_block_till_done()
    assert [change.data["added_matches"] for change in changes] == [["C vs. D"]]

    freezer.move_to("2026-12-21T01:00:00+00:00")
    client.answers["4444", "2026-12-21"] = [dict(raw, strDescriptionEN="A vs. B\n\nC vs. D")]
    await coordinator.async_run_due()
    freezer.move_to("2026-12-21T05:00:00+00:00")
    client.answers["4444", "2026-12-21"] = [dict(raw, strDescriptionEN="A defeats B\n\nC vs. D")]
    await coordinator.async_run_due()
    await hass.async_block_till_done()
    assert len(changes) == 1


async def test_window_and_order(setup) -> None:
    """Yesterday .. horizon+1, both promotions; nearest unread days first."""
    coordinator, client = await setup()
    assert coordinator.data.status.state == STATUS_LOADING
    assert coordinator.data.status.total_days == 13 * 2
    ran = await coordinator.async_run_due(max_jobs=4)
    assert ran == 4
    assert client.calls == [
        ("4563", "2026-12-19"),
        ("4444", "2026-12-19"),
        ("4563", "2026-12-20"),
        ("4444", "2026-12-20"),
    ]
    await coordinator.async_run_due()
    assert len(client.calls) == 26
    assert coordinator.data.status.state == STATUS_OK
    names = sorted(show.name for show in coordinator.data.shows)
    assert names == [
        "Collision #176 Holiday Bash",
        "Dynamite #377 Holiday Bash",
        "NXT #869",
        "NXT #870",
        "RAW #1753",
        "SmackDown #1427",
    ]
    # Nothing is due right after a full read.
    assert await coordinator.async_run_due() == 0


async def test_near_days_refresh_sooner(setup, freezer: FrozenDateTimeFactory) -> None:
    """After 3 h only the near days (yesterday..+2) are read again."""
    coordinator, client = await setup()
    await coordinator.async_run_due()
    client.calls.clear()
    freezer.tick(timedelta(hours=3, minutes=1))
    await coordinator.async_run_due()
    assert sorted({day for _, day in client.calls}) == [
        "2026-12-19",
        "2026-12-20",
        "2026-12-21",
        "2026-12-22",
    ]
    client.calls.clear()
    freezer.tick(timedelta(hours=21))
    await coordinator.async_run_due()
    assert len(client.calls) == 26


async def test_results_never_stored_by_default(setup) -> None:
    """Spoilers stay out of the cache unless enabled."""
    coordinator, _ = await setup()
    await coordinator.async_run_due()
    stored = coordinator._data_to_save()
    text = repr(stored)
    assert "defeats" not in text
    assert all(show["result"] is None for show in stored["shows"].values())


async def test_results_stored_when_enabled(setup) -> None:
    """With results on, the taped NXT results are kept (user's choice)."""
    coordinator, _ = await setup(show_results=True)
    await coordinator.async_run_due()
    nxt = next(s for s in coordinator.data.shows if s.name == "NXT #870")
    assert nxt.result is not None and "defeats" in nxt.result


async def test_failure_keeps_cache_and_retries_later(setup, freezer: FrozenDateTimeFactory) -> None:
    """A failed request erases nothing and waits 15 min before retrying that day."""
    coordinator, client = await setup()
    await coordinator.async_run_due()
    freezer.tick(timedelta(hours=3, minutes=1))
    client.answers[("4563", "2026-12-19")] = SportsDbConnectionError("down")
    await coordinator.async_run_due()
    assert coordinator.data.status.state == STATUS_ERROR
    assert len(coordinator.data.shows) == 6
    # The scan stopped at the failure; the next tick goes on with other days.
    await coordinator.async_run_due()
    assert coordinator.data.status.state == STATUS_OK
    del client.answers[("4563", "2026-12-19")]
    client.calls.clear()
    freezer.tick(timedelta(minutes=16))
    await coordinator.async_run_due()
    assert client.calls == [("4563", "2026-12-19")]


async def test_empty_answer_needs_confirmation(setup, freezer: FrozenDateTimeFactory) -> None:
    """A day that had shows must answer empty twice before they go."""
    coordinator, client = await setup()
    await coordinator.async_run_due()
    client.answers[("4444", "2026-12-22")] = []
    freezer.tick(timedelta(hours=3, minutes=1))
    await coordinator.async_run_due()
    assert any(s.name == "NXT #869" for s in coordinator.data.shows)
    freezer.tick(timedelta(minutes=16))
    await coordinator.async_run_due()
    assert not any(s.name == "NXT #869" for s in coordinator.data.shows)


async def test_rate_limit_stops_scan(setup) -> None:
    """A refusal stops the scan; status says rate_limited; cache kept."""
    coordinator, client = await setup()
    client.answers[("4444", "2026-12-19")] = SportsDbRateLimitError("slow down", 900)
    ran = await coordinator.async_run_due()
    assert ran == 1  # AEW Dec 19 went through, WWE Dec 19 was refused
    assert coordinator.data.status.state == STATUS_RATE_LIMITED
    assert coordinator.data.status.paused_until is not None
    assert await coordinator.async_run_due() == 0
    assert len(client.calls) == 2


async def test_invalid_key_starts_reauth(hass: HomeAssistant, setup) -> None:
    """A refused key stops the scan and asks the user for a new one."""
    coordinator, client = await setup()
    client.answers[("4563", "2026-12-19")] = SportsDbAuthError("refused")
    await coordinator.async_run_due()
    await hass.async_block_till_done()
    assert coordinator.data.status.state == STATUS_INVALID_KEY
    flows = hass.config_entries.flow.async_progress()
    assert any(flow["context"]["source"] == "reauth" for flow in flows)
    assert await coordinator.async_run_due() == 0


async def test_free_limit_is_flagged(setup) -> None:
    """3 events on a day is the most the free key answers: flagged."""
    coordinator, client = await setup()
    three = events("day-aew-2026-12-24.json") + events("day-wwe-2026-12-22.json")
    client.answers[("4563", "2026-12-24")] = three
    await coordinator.async_run_due()
    assert coordinator.data.status.days_at_free_limit == ["aew|2026-12-24"]


async def test_cache_survives_restart(hass: HomeAssistant, setup) -> None:
    """Shows and coverage are restored from the store without any request."""
    coordinator, _ = await setup()
    await coordinator.async_run_due()
    await coordinator.async_flush()
    again = WrestlingEventsCoordinator(hass, coordinator.config_entry, FakeClient())  # type: ignore[arg-type]
    await again.async_load()
    assert len(again.data.shows) == 6
    assert again.data.status.pending_days == 0
    assert await again.async_run_due() == 0
    assert again.data.status.last_success is not None


async def test_old_shows_and_unfollowed_promotions_are_pruned(
    hass: HomeAssistant, setup, freezer: FrozenDateTimeFactory
) -> None:
    """Shows older than 7 days, and of promotions no longer followed, go."""
    coordinator, _ = await setup()
    await coordinator.async_run_due()
    freezer.tick(timedelta(days=9))
    hass.config_entries.async_update_entry(
        coordinator.config_entry,
        options={**coordinator.config_entry.options, CONF_PROMOTIONS: ["wwe"]},
    )
    await coordinator.async_run_due(max_jobs=0)
    names = sorted(show.name for show in coordinator.data.shows)
    # Dec 21 is now 8 days ago (more than 7); AEW is no longer followed.
    assert names == ["NXT #869", "NXT #870", "SmackDown #1427"]


async def test_shorter_horizon_prunes_cached_future_shows(hass: HomeAssistant, setup) -> None:
    """A previous scan cannot leave shows beyond the new scan window."""
    coordinator, _ = await setup()
    await coordinator.async_run_due()
    assert any(show.name == "NXT #870" for show in coordinator.data.shows)
    hass.config_entries.async_update_entry(
        coordinator.config_entry,
        options={**coordinator.config_entry.options, CONF_HORIZON_DAYS: 7},
    )
    await coordinator.async_run_due(max_jobs=0)
    names = {show.name for show in coordinator.data.shows}
    assert "NXT #870" not in names
    assert "SmackDown #1427" in names


async def test_background_loop_runs_and_wakes(setup) -> None:
    """The loop reads what is due, survives errors, and the refresh action wakes it."""
    coordinator, client = await setup()
    client.answers[("4444", "2026-12-20")] = RuntimeError("unexpected bug")
    task = asyncio.create_task(coordinator.async_scan_forever())
    for _ in range(50):
        await asyncio.sleep(0)
    # It stopped at the unexpected error without dying, then waits for a tick.
    assert ("4444", "2026-12-20") in client.calls
    assert not task.done()
    del client.answers[("4444", "2026-12-20")]
    client.calls.clear()
    coordinator.async_request_scan(near_only=True)
    for _ in range(50):
        await asyncio.sleep(0)
    assert client.calls, "the refresh action woke the loop"
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
