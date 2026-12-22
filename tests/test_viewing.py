"""Supplemental sources preserve the existing event schedule and spoiler boundary."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta

from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.wrestling_events.models import (
    Filters,
    normalize_event,
    show_payload,
    upcoming,
)
from custom_components.wrestling_events.viewing import ViewingSchedules

from .conftest import load_fixture

NOW = datetime(2026, 12, 21, 18, tzinfo=UTC)
TV = "https://api.tvmaze.com/shows"
ARENAS = "https://smackdownonyou.com/api/v1/events"
RAW_EPISODE = "https://www.tvmaze.com/episodes/123/example"
ARENA_SOURCE = "https://www.wwe.com/event/two-shows-one-night-raw-smackdown-1"


def _raw_show():
    show = normalize_event(load_fixture("day-wwe-2026-12-21.json")["events"][0])
    assert show is not None
    return show


def test_delayed_broadcast_keeps_episode_on_dashboard_after_event_ends() -> None:
    show = replace(
        _raw_show(),
        start=NOW - timedelta(days=1),
        broadcast_start=NOW + timedelta(hours=1),
    )
    assert upcoming([show], now=NOW, tz=UTC, filters=Filters()) == []
    assert upcoming([show], now=NOW, tz=UTC, filters=Filters(), include_broadcast=True) == [show]


async def test_arena_time_and_broadcast_are_independent(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """Attach dated source data and never expose provider summaries."""
    aioclient_mock.get(
        f"{TV}/802",
        json={
            "_embedded": {
                "nextepisode": {
                    "name": "#1752 - Capital One Arena in Washington, DC",
                    "airdate": "2026-12-21",
                    "airtime": "19:00",
                    "airstamp": "2026-12-22T00:00:00+00:00",
                    "url": RAW_EPISODE,
                    "summary": "spoiler from a secondary source",
                }
            }
        },
    )
    for show_id in (803, 2266):
        aioclient_mock.get(f"{TV}/{show_id}", json={})
    aioclient_mock.get(
        ARENAS,
        json={
            "data": [
                {
                    "event_date": "2026-12-21",
                    "title": "Two Shows, One Night: RAW & SmackDown",
                    "venue": "Capital One Arena",
                    "source_url": ARENA_SOURCE,
                    "ticket_url": "https://www.ticketmaster.com/event/1500655C01A36780",
                    "time_label": "6:30 PM local",
                    "stale": False,
                }
            ]
        },
    )

    schedules = ViewingSchedules(async_get_clientsession(hass), "US", True)
    await schedules.async_refresh(["wwe"], NOW, 30)
    original = _raw_show()
    (show,) = schedules.enrich_shows([original], NOW)
    payload = show_payload(show, tz=UTC, now=NOW, show_results=False)
    assert payload["all_day"] and payload["start"] is None
    assert payload["broadcast_start"] == "2026-12-22T00:00:00+00:00"
    assert payload["broadcast_source"] == RAW_EPISODE
    assert payload["venue_time"] == "6:30 PM local"
    assert payload["venue_source"] == ARENA_SOURCE
    assert payload["watch_provider"] == "Netflix"
    assert payload["ticket_url"].startswith("https://www.ticketmaster.com/")
    assert "spoiler from a secondary source" not in str(payload)
    assert original.broadcast_start is None
    assert aioclient_mock.call_count == 4


async def test_recurring_and_other_market_airtimes_do_not_fill_a_time(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """Only a dated episode with its own airtime can become a broadcast."""
    aioclient_mock.get(
        f"{TV}/802",
        json={
            "schedule": {"time": "20:00", "days": ["Monday"]},
            "_embedded": {
                "nextepisode": {
                    "airdate": "2026-12-21",
                    "airtime": "",
                    "airstamp": "2026-12-21T00:00:00Z",
                    "url": RAW_EPISODE,
                }
            },
        },
    )
    for show_id in (803, 2266):
        aioclient_mock.get(f"{TV}/{show_id}", json={})
    aioclient_mock.get(
        ARENAS,
        json={
            "data": [
                {
                    "event_date": "2026-12-21",
                    "title": "Monday Night RAW",
                    "venue": "Capital One Arena",
                    "time_label": "6:30 PM local",
                    "source_url": ARENA_SOURCE,
                    "stale": True,
                }
            ]
        },
    )
    schedules = ViewingSchedules(async_get_clientsession(hass), "US", True)
    await schedules.async_refresh(["wwe"], NOW, 30)
    (show,) = schedules.enrich_shows([_raw_show()], NOW + timedelta(hours=6))
    assert show.broadcast_start is None
    assert show.venue_source is None
    canada = ViewingSchedules(async_get_clientsession(hass), "CA", False)
    await canada.async_refresh(["wwe"], NOW, 30)
    (canadian_show,) = canada.enrich_shows([_raw_show()], NOW)
    assert canadian_show.watch_country == "CA"
    assert canadian_show.broadcast_start is None
    assert aioclient_mock.call_count == 4


async def test_sportsdb_broadcasts_match_country_and_keep_midnight_utc(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """A dated TV slot at midnight UTC is a real listing with an explicit clock."""
    from custom_components.wrestling_events.api import BASE_URL, SportsDbClient

    aioclient_mock.get(
        f"{BASE_URL}/123/lookuptv.php",
        params={"id": "2646981"},
        json={
            "tvevent": [
                {
                    "idEvent": "2646981",
                    "strCountry": "United States",
                    "strChannel": "Test Network",
                    "strTime": "00:00:00",
                    "dateEvent": "2026-12-22",
                    "strTimeStamp": "2026-12-22 00:00:00",
                },
                {
                    "idEvent": "2646981",
                    "strCountry": "Canada",
                    "strChannel": "Another Market",
                    "strTime": "02:00:00",
                    "dateEvent": "2026-12-22",
                    "strTimeStamp": "2026-12-22 02:00:00",
                },
            ]
        },
    )
    session = async_get_clientsession(hass)
    schedules = ViewingSchedules(session, "US", False)
    original = _raw_show()
    assert await schedules.async_refresh_tv(SportsDbClient(session), [original], NOW)
    (show,) = schedules.enrich_shows([original], NOW)
    assert show.broadcast_start == datetime(2026, 12, 22, tzinfo=UTC)
    assert show.broadcast_channels == ["Test Network"]
    assert show.broadcast_country == "US"
    assert show.watch_schedule == "Usually Mondays at 8 p.m. ET"
    assert show.start is None
