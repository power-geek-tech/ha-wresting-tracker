"""Full setup: entities, attributes contract, calendar, actions, spoilers, cache."""

from __future__ import annotations

from dataclasses import replace
import json
from pathlib import Path
from typing import Any
from unittest.mock import patch

from freezegun.api import FrozenDateTimeFactory
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr, entity_registry as er
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker
import respx

from custom_components.wrestling_events.api import BASE_URL
from custom_components.wrestling_events.const import (
    CONF_API_KEY,
    CONF_HIDDEN_SERIES,
    CONF_HORIZON_DAYS,
    CONF_KINDS,
    CONF_MAX_LISTED,
    CONF_PROMOTIONS,
    CONF_SHOW_RESULTS,
    DOMAIN,
)
from custom_components.wrestling_events.diagnostics import async_get_config_entry_diagnostics

from .conftest import load_fixture

FREE = f"{BASE_URL}/123/eventsday.php"
DAYS = {
    ("4444", "2026-12-21"): "day-wwe-2026-12-21.json",
    ("4444", "2026-12-22"): "day-wwe-2026-12-22.json",
    ("4444", "2026-12-25"): "day-wwe-2026-12-25.json",
    ("4444", "2026-12-28"): "day-wwe-2026-12-28.json",
    ("4444", "2026-12-29"): "day-wwe-2026-12-29.json",
    ("4563", "2026-12-24"): "day-aew-2026-12-24.json",
}


@pytest.fixture
def api(aioclient_mock: AiohttpClientMocker) -> AiohttpClientMocker:
    """TheSportsDB with the real answers recorded on 2026-12-20."""
    for (league, day), fixture in DAYS.items():
        aioclient_mock.get(FREE, params={"d": day, "l": league}, json=load_fixture(fixture))
    aioclient_mock.get(FREE, json={"events": None})
    return aioclient_mock


@pytest.fixture
async def entry(hass: HomeAssistant, api: AiohttpClientMocker, freezer: FrozenDateTimeFactory):
    """Set up on 2026-12-20 noon (New York), WWE + AEW, 10 days; run one scan."""
    await hass.config.async_set_time_zone("America/New_York")
    freezer.move_to("2026-12-20T17:00:00+00:00")
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Wrestling Events",
        data={CONF_API_KEY: ""},
        options={
            CONF_PROMOTIONS: ["wwe", "aew"],
            CONF_KINDS: ["weekly", "tour", "special"],
            CONF_HORIZON_DAYS: 10,
            CONF_SHOW_RESULTS: False,
        },
    )
    entry.add_to_hass(hass)
    with (
        patch("custom_components.wrestling_events.api.FREE_MIN_REQUEST_INTERVAL", 0),
        # The background loop is tested through async_run_due, driven here.
        patch(
            "custom_components.wrestling_events.coordinator."
            "WrestlingEventsCoordinator.async_scan_forever",
            return_value=None,
        ),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        await entry.runtime_data.async_run_due()
        await hass.async_block_till_done()
        yield entry
        if entry.state is ConfigEntryState.LOADED:
            assert await hass.config_entries.async_unload(entry.entry_id)


def _all_state_text(hass: HomeAssistant) -> str:
    return json.dumps(
        [s.as_dict() for s in hass.states.async_all() if "wrestling" in s.entity_id],
        default=str,
    )


async def test_entities_and_states(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    """Entity ids, states and the main attributes."""
    assert entry.title == "Wrestling Tracker"
    wwe = hass.states.get("sensor.wrestling_tracker_wwe_next_show")
    assert wwe is not None
    assert wwe.state == "RAW #1753"
    show = wwe.attributes["show"]
    assert show["time_confirmed"] is False
    assert show["date"] == "2026-12-21"
    assert show["venue"] == "Capital One Arena"
    assert show["url"] == "https://www.thesportsdb.com/event/2646981"
    assert wwe.attributes["wrestling_events_schema"] == 1
    assert wwe.attributes["role"] == "next_show"
    assert wwe.attributes["scope"] == "wwe"
    assert wwe.attributes["spoiler_protection"] is True

    # Untimed next show: the start sensor is unknown, not a made-up midnight.
    assert hass.states.get("sensor.wrestling_tracker_wwe_next_show_start").state == "unknown"
    aew_start = hass.states.get("sensor.wrestling_tracker_aew_next_show_start")
    assert aew_start.state == "2026-12-24T01:00:00+00:00"
    assert aew_start.attributes["time_confirmed"] is True

    upcoming = hass.states.get("sensor.wrestling_tracker_wwe_upcoming_shows")
    assert upcoming.state == "5"
    assert [s["name"] for s in upcoming.attributes["shows"]] == [
        "RAW #1753",
        "NXT #869",
        "SmackDown #1427",
        "RAW #1753",  # TheSportsDB has two "RAW #1753" (Dec 21 and 28): kept as is
        "NXT #870",
    ]
    assert hass.states.get("sensor.wrestling_tracker_upcoming_shows").state == "7"
    assert hass.states.get("sensor.wrestling_tracker_next_show").state == "RAW #1753"

    status = hass.states.get("sensor.wrestling_tracker_data_status")
    assert status.state == "ok"
    assert status.attributes["days_total"] == 26
    assert status.attributes["premium_key"] is False


async def test_next_episode_survives_the_sensor_list_limit(
    hass: HomeAssistant, entry: MockConfigEntry
) -> None:
    """A card can still select NXT or SmackDown when only Raw fits the list."""
    coordinator = entry.runtime_data
    with patch.object(type(coordinator), "options", {**coordinator.options, CONF_MAX_LISTED: 1}):
        coordinator.async_set_updated_data(coordinator.data)
    upcoming = hass.states.get("sensor.wrestling_tracker_wwe_upcoming_shows")
    assert upcoming.attributes["listed"] == 1
    assert upcoming.attributes["shows"][0]["show_key"] == "wwe_raw"
    assert {key: show["name"] for key, show in upcoming.attributes["next_by_show"].items()} == {
        "wwe_nxt": "NXT #869",
        "wwe_smackdown": "SmackDown #1427",
    }


async def test_registry(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    """One device per promotion plus the combined one; combined calendar disabled."""
    devices = dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)
    assert sorted(d.name for d in devices) == [
        "Wrestling Tracker",
        "Wrestling Tracker AEW",
        "Wrestling Tracker WWE",
    ]
    registry = er.async_get(hass)
    combined = registry.async_get("calendar.wrestling_tracker_shows")
    assert combined is not None and combined.disabled
    assert registry.async_get("calendar.wrestling_tracker_wwe_shows").disabled_by is None
    assert (
        registry.async_get("sensor.wrestling_tracker_data_status").entity_category == "diagnostic"
    )


async def test_no_spoilers_anywhere(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    """The taped NXT results (in the real answers) appear in no state."""
    text = _all_state_text(hass)
    assert "defeats" not in text
    assert '"result"' not in text
    events = await hass.services.async_call(
        "calendar",
        "get_events",
        {"entity_id": "calendar.wrestling_tracker_wwe_shows", "duration": {"days": 14}},
        blocking=True,
        return_response=True,
    )
    assert "defeats" not in json.dumps(events, default=str)


async def test_calendar_events(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    """Timed shows have an estimated end; untimed ones are all-day."""
    state = hass.states.get("calendar.wrestling_tracker_aew_shows")
    assert state.state == "off"
    assert state.attributes["message"] == "AEW – Collision #176 Holiday Bash"
    response = await hass.services.async_call(
        "calendar",
        "get_events",
        {
            "entity_id": [
                "calendar.wrestling_tracker_wwe_shows",
                "calendar.wrestling_tracker_aew_shows",
            ],
            "start_date_time": "2026-12-20T00:00:00-05:00",
            "duration": {"days": 10},
        },
        blocking=True,
        return_response=True,
    )
    aew = response["calendar.wrestling_tracker_aew_shows"]["events"]
    assert aew[0]["start"] == "2026-12-23T20:00:00-05:00"
    assert aew[0]["end"] == "2026-12-23T22:00:00-05:00"
    assert aew[0]["location"] == "Wintrust Arena, Chicago, IL, United States"
    wwe = response["calendar.wrestling_tracker_wwe_shows"]["events"]
    raw = wwe[0]
    assert raw["summary"] == "WWE – RAW #1753"
    assert raw["start"] == "2026-12-21"
    assert raw["end"] == "2026-12-22"
    assert "Start time not announced yet." in raw["description"]
    nxt = next(e for e in wwe if e["summary"] == "WWE – NXT #870")
    assert "Zaria vs. Kali Armstrong" in nxt["description"]


@pytest.mark.parametrize(
    "schedule_change",
    [{"postponed": True}, {"venue_status": "cancelled"}, {"venue_status": "postponed"}],
)
async def test_show_on_hold_keeps_listing_but_removes_automation_times(
    hass: HomeAssistant, entry: MockConfigEntry, schedule_change: dict[str, Any]
) -> None:
    """Postponed or cancelled venue times are removed from trigger entities."""
    coordinator = entry.runtime_data
    shows = [show for show in coordinator.data.shows if show.promotion == "aew"]
    start_sensor = "sensor.wrestling_tracker_aew_next_show_start"
    calendar = "calendar.wrestling_tracker_aew_shows"
    assert hass.states.get(start_sensor).state != "unknown"
    for show in shows:
        coordinator._shows[show.id] = replace(show, **schedule_change)
    coordinator.async_tick()
    await hass.async_block_till_done()

    assert hass.states.get(start_sensor).state == "unknown"
    assert hass.states.get(start_sensor).attributes["show_id"] is None
    assert hass.states.get("sensor.wrestling_tracker_aew_next_show").state in {
        show.name for show in shows
    }
    assert hass.states.get("sensor.wrestling_tracker_aew_upcoming_shows").state == str(len(shows))
    assert "start_time" not in hass.states.get(calendar).attributes
    response = await hass.services.async_call(
        "calendar",
        "get_events",
        {"entity_id": calendar, "duration": {"days": 10}},
        blocking=True,
        return_response=True,
    )
    assert response[calendar]["events"] == []


async def test_get_shows_action(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    """get_shows returns the documented payload, filtered."""
    response = await hass.services.async_call(
        DOMAIN,
        "get_shows",
        {"promotions": ["wwe"], "days": 3, "limit": 5},
        blocking=True,
        return_response=True,
    )
    assert response["wrestling_events_schema"] == 1
    assert response["spoiler_protection"] is True
    assert [s["name"] for s in response["shows"]] == ["RAW #1753", "NXT #869"]
    nxt = response["shows"][1]
    assert nxt["match_count"] == 4
    assert nxt["matches"][0]["participants"] == ["Jackson Drake (c)", "Zilla Fatu"]

    response = await hass.services.async_call(
        DOMAIN,
        "get_shows",
        {"kinds": ["special"]},
        blocking=True,
        return_response=True,
    )
    assert response["shows"] == []

    from homeassistant.exceptions import ServiceValidationError

    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(
            DOMAIN, "get_shows", {"promotions": ["njpw"]}, blocking=True, return_response=True
        )


async def test_options_change_reloads_and_filters(
    hass: HomeAssistant, entry: MockConfigEntry
) -> None:
    """Hiding NXT and unfollowing AEW: states and devices follow."""
    flow = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        flow["flow_id"],
        {
            CONF_PROMOTIONS: ["wwe"],
            CONF_KINDS: ["weekly", "tour", "special"],
            CONF_HORIZON_DAYS: "14",
            CONF_SHOW_RESULTS: False,
            CONF_HIDDEN_SERIES: ["nxt"],
            "near_refresh_hours": 3,
            "far_refresh_hours": 24,
            "request_interval": 7,
            "max_listed": 10,
        },
    )
    assert result["type"] == "create_entry"
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED
    # Reloaded from the cache: no request needed to show the filtered list.
    assert hass.states.get("sensor.wrestling_tracker_aew_next_show") is None
    upcoming = hass.states.get("sensor.wrestling_tracker_wwe_upcoming_shows")
    assert [s["name"] for s in upcoming.attributes["shows"]] == [
        "RAW #1753",
        "SmackDown #1427",
        "RAW #1753",
    ]
    devices = dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)
    assert "Wrestling Tracker AEW" not in {d.name for d in devices}


async def test_cache_survives_api_outage(
    hass: HomeAssistant, entry: MockConfigEntry, api: AiohttpClientMocker
) -> None:
    """Reload while TheSportsDB is down: cached shows stay, no request at setup."""
    assert await hass.config_entries.async_unload(entry.entry_id)
    api.clear_requests()
    api.get(FREE, status=500, text="down")
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert api.call_count == 0
    assert hass.states.get("sensor.wrestling_tracker_wwe_next_show").state == "RAW #1753"
    assert await entry.runtime_data.async_run_due() == 0  # nothing due yet


async def test_shows_move_on_with_time(
    hass: HomeAssistant, entry: MockConfigEntry, freezer: FrozenDateTimeFactory
) -> None:
    """Without new data, the next show changes when a day passes."""
    freezer.move_to("2026-12-22T06:00:00+00:00")  # Dec 22, 01:00 in New York
    entry.runtime_data.async_tick()
    await hass.async_block_till_done()
    assert hass.states.get("sensor.wrestling_tracker_wwe_next_show").state == "NXT #869"


async def test_diagnostics_redact_key(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    """Diagnostics never contain the key, nor results."""
    hass.config_entries.async_update_entry(entry, data={CONF_API_KEY: "topsecret"})
    diag: dict[str, Any] = await async_get_config_entry_diagnostics(hass, entry)
    assert "topsecret" not in json.dumps(diag)
    assert diag["status"]["state"] == "ok"
    assert "defeats" not in json.dumps(diag)


async def test_remove_entry_deletes_cache(
    hass: HomeAssistant, entry: MockConfigEntry, hass_storage: dict[str, Any]
) -> None:
    """Removing the integration removes its cache."""
    key = f"{DOMAIN}.{entry.entry_id}"
    await entry.runtime_data.async_flush()
    assert key in hass_storage
    assert hass_storage[key]["data"]["shows"]
    assert await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()
    assert key not in hass_storage


async def test_card_is_served_and_loaded(
    hass: HomeAssistant, entry: MockConfigEntry, hass_client
) -> None:
    """The dashboard card ships with the integration and is added to every page."""
    from homeassistant.components.frontend import DATA_EXTRA_MODULE_URL

    urls = list(hass.data[DATA_EXTRA_MODULE_URL].urls)
    card = [u for u in urls if "wrestling-events-card.js" in u]
    manifest = Path(__file__).parents[1] / "custom_components/wrestling_events/manifest.json"
    version = json.loads(manifest.read_text())["version"]
    assert card == [f"/wrestling_events_static/wrestling-events-card.js?v={version}"]
    client = await hass_client()
    response = await client.get(card[0])
    assert response.status == 200
    body = await response.text()
    assert 'customElements.define("wrestling-events-card"' in body
    for show in ("wwe_raw", "wwe_smackdown", "wwe_nxt"):
        logo = await client.get(f"/wrestling_events_static/logos/{show}.png")
        assert logo.status == 200
        assert logo.content_type == "image/png"

    assert await hass.config_entries.async_unload(entry.entry_id)
    assert not [u for u in hass.data[DATA_EXTRA_MODULE_URL].urls if "wrestling" in u]


async def test_logo_entities_work_without_upcoming_shows(
    hass: HomeAssistant, entry: MockConfigEntry, hass_client
) -> None:
    """The promotion device exposes both image types even with an empty schedule."""
    coordinator = entry.runtime_data
    coordinator.async_set_updated_data(replace(coordinator.data, shows=()))
    upcoming = hass.states.get("sensor.wrestling_tracker_wwe_next_show")
    assert upcoming.attributes["show"] is None
    badge = "https://r2.thesportsdb.com/images/media/league/badge/ywtxyv1453504109.png"
    assert upcoming.attributes["promotion_logo"] == badge

    registry = er.async_get(hass)
    company_id = "image.wrestling_tracker_wwe_company_logo"
    raw_id = "image.wrestling_tracker_wwe_raw_logo"
    assert registry.async_get(company_id).device_id == registry.async_get(raw_id).device_id
    assert registry.async_get(raw_id).device_id == registry.async_get(upcoming.entity_id).device_id
    assert hass.states.get(company_id).attributes["role"] == "promotion_logo"
    assert hass.states.get(raw_id).attributes["show_key"] == "wwe_raw"

    client = await hass_client()
    raw = await client.get(hass.states.get(raw_id).attributes["entity_picture"])
    assert raw.status == 200
    assert raw.content_type == "image/png"
    data = await raw.read()
    assert data.startswith(b"\x89PNG")
    with respx.mock as mock:
        mock.get(badge).respond(content=data, headers={"content-type": "image/png"})
        company = await client.get(hass.states.get(company_id).attributes["entity_picture"])
        assert company.status == 200
        assert await company.read() == data
