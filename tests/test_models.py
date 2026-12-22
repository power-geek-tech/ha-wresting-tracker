"""Parsing, kinds, cards, spoilers, time zones and filters (real API data)."""

from __future__ import annotations

from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

import pytest

from custom_components.wrestling_events.models import (
    Filters,
    Show,
    calendar_description,
    kind_of,
    looks_like_results,
    normalize_event,
    parse_card,
    series_of,
    show_payload,
    upcoming,
)

from .conftest import events

NEW_YORK = ZoneInfo("America/New_York")
LONDON = ZoneInfo("Europe/London")
TOKYO = ZoneInfo("Asia/Tokyo")


def _show(fixture: str, index: int = 0, **kwargs) -> Show:
    show = normalize_event(events(fixture)[index], **kwargs)
    assert show is not None
    return show


# --- normalization ---------------------------------------------------------


def test_timed_show_uses_utc_timestamp_and_venue_date() -> None:
    """RAW #1702: 01:00 UTC on Jan 6 is 20:00 on Jan 5 in Brooklyn."""
    show = _show("season-wwe-2026-first6.json", 1)
    assert show.name == "RAW #1702 Raw Is Stranger Things"
    assert show.promotion == "wwe"
    assert show.start == datetime(2026, 1, 6, 1, 0, tzinfo=UTC)
    assert show.date == date(2026, 1, 6)
    assert show.local_date == date(2026, 1, 5)
    assert show.time_confirmed
    assert show.thumb is not None and show.thumb.startswith("https://r2.thesportsdb.com/")
    # The season endpoint has no card and no city: missing, not guessed.
    assert show.card == ""
    assert show.city is None


def test_untimed_show_has_no_start() -> None:
    """NXT #869 is filed at 00:00 UTC with no local time: time unknown."""
    show = _show("day-wwe-2026-12-22.json")
    assert show.name == "NXT #869"
    assert show.start is None
    assert not show.time_confirmed
    assert show.end is None
    assert show.local_date == date(2026, 12, 22)
    assert show.venue == "WWE Performance Center"
    assert show.city == "Orlando, Florida"
    assert show.image is None


def test_real_midnight_utc_with_local_time_is_timed() -> None:
    """00:00 UTC is a real start when the local time is known."""
    raw = dict(events("day-wwe-2026-12-22.json")[0])
    raw.update(strTimeLocal="19:00:00", dateEventLocal="2026-12-21")
    show = normalize_event(raw)
    assert show is not None
    assert show.start == datetime(2026, 12, 22, 0, 0, tzinfo=UTC)


def test_results_are_not_read_by_default() -> None:
    """strResult of a taped show is filled before it airs: never read by default."""
    raw = events("day-wwe-2026-12-29.json")[0]
    assert "defeats" in raw["strResult"]  # the spoiler is really in the answer
    show = normalize_event(raw)
    assert show is not None
    assert show.result is None
    assert show.video is None
    assert "defeats" not in show.card


def test_results_are_read_when_enabled() -> None:
    """With results on, strResult and the highlights video are kept."""
    rumble = _show("event-royal-rumble-2026.json", include_results=True)
    assert rumble.result is not None and "defeat" in rumble.result
    assert rumble.video is not None and "youtube.com" in rumble.video
    assert rumble.status == "FT"


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ({"idEvent": None}, "no id"),
        ({"idEvent": "abc"}, "bad id"),
        ({"strEvent": "  "}, "no name"),
        ({"dateEvent": "2026-13-45"}, "bad date"),
        ({"dateEvent": ""}, "no date"),
        ({"idLeague": "4328"}, "not a wrestling league we follow"),
    ],
)
def test_unusable_events_are_dropped(change: dict, reason: str) -> None:
    """Invalid records give None, never a half-made show."""
    raw = dict(events("day-wwe-2026-12-22.json")[0])
    raw.update(change)
    assert normalize_event(raw) is None, reason


def test_non_dict_and_garbage_fields() -> None:
    """Garbage is tolerated."""
    assert normalize_event(None) is None
    assert normalize_event("x") is None
    raw = dict(events("day-wwe-2026-12-22.json")[0])
    raw.update(strTimestamp="not a time", strVenue=None, strCity=12, strThumb="http://evil/x.jpg")
    show = normalize_event(raw)
    assert show is not None
    assert show.start is None
    assert show.venue is None
    assert show.city is None
    assert show.thumb is None  # only https images of thesportsdb.com


def test_storage_round_trip() -> None:
    """A show survives the cache."""
    for fixture in ("season-wwe-2026-first6.json", "day-wwe-2026-12-22.json"):
        show = _show(fixture)
        assert Show.from_storage(show.to_storage()) == show
    assert Show.from_storage({"id": "1"}) is None


# --- kinds and series --------------------------------------------------------


@pytest.mark.parametrize(
    ("name", "kind"),
    [
        ("RAW #1753", "weekly"),
        ("SmackDown #1427", "weekly"),
        ("NXT #870", "weekly"),
        ("Main Event #693", "weekly"),
        ("Collision #176 Holiday Bash", "weekly"),
        ("Martes De Glamour", "weekly"),
        ("Road To Tokyo Dome Day 2", "tour"),
        ("Royal Rumble", "special"),
        ("Survivor Series WarGames", "special"),
        ("WrestleMania 42 Saturday", "special"),
        ("WrestleMania 41 Night 1", "special"),
        ("Wrestle Kingdom 21 In Tokyo Dome", "special"),
        ("Saturday Nights Main Event #7", "special"),
        ("", "special"),
    ],
)
def test_kind_of(name: str, kind: str) -> None:
    """Kinds guessed from real names."""
    assert kind_of(name) == kind


def test_series_of() -> None:
    """The series is the text before the episode number."""
    assert series_of("RAW #1702 Raw Is Stranger Things") == "RAW"
    assert series_of("Main Event #693") == "Main Event"
    assert series_of("Royal Rumble") is None


# --- cards and spoilers ------------------------------------------------------


def test_parse_real_nxt_card() -> None:
    """Stipulation line + "A vs. B" line blocks."""
    card = parse_card(_show("day-wwe-2026-12-29.json").card)
    assert len(card.matches) == 4
    first = card.matches[0]
    assert first.title == "Singles Match"
    assert first.participants == ["Zaria", "Kali Armstrong"]
    assert card.matches[3].title == "Last Man Standing Match"
    assert card.notes == []


def test_parse_multi_person_match() -> None:
    """A Royal Rumble line lists every entrant."""
    card = parse_card(_show("event-royal-rumble-2026.json").card)
    rumble = [m for m in card.matches if m.title == "Royal Rumble Match"]
    assert len(rumble) == 2
    assert len(rumble[0].participants) == 30
    assert "Chelsea Green (w/Alba Fyre)" in rumble[0].participants


def test_prose_description_is_not_a_match() -> None:
    """AEW's promotional text has no "vs.": a note, no invented match."""
    card = parse_card(_show("day-aew-2026-12-24.json").card)
    assert card.matches == []
    assert len(card.notes) == 1
    assert "Wintrust Arena" in card.notes[0]


def test_parse_edge_cases() -> None:
    """Empty, single line, several vs lines in one block."""
    assert parse_card("").matches == []
    single = parse_card("Gunther vs. AJ Styles")
    assert single.matches[0].title is None
    assert single.matches[0].participants == ["Gunther", "AJ Styles"]
    double = parse_card("Title Match\nA vs B\nC vs. D\nAftermath segment")
    assert [m.participants for m in double.matches] == [["A", "B"], ["C", "D"]]
    assert double.matches[0].title == "Title Match"
    assert double.matches[1].title is None
    assert double.notes == ["Aftermath segment"]


def test_results_heuristic() -> None:
    """Result wording is detected; stipulations are not."""
    assert looks_like_results("Singles Match\nKali Armstrong defeats Zaria")
    assert looks_like_results("Tag Team Match\nA & B defeat C & D (10:27)")
    assert looks_like_results("Wrestler A def. Wrestler B")
    assert looks_like_results("Wrestler A pinned Wrestler B")
    assert looks_like_results("Wrestler A won via disqualification")
    assert looks_like_results("Wrestler A wins the title")
    assert looks_like_results("The match ended in a no contest")
    assert not looks_like_results("Submission Match\nA vs. B")
    assert not looks_like_results("Wrestler A defends the title against Wrestler B")
    assert not looks_like_results(_show("day-wwe-2026-12-29.json").card)


@pytest.mark.parametrize("description", [None, "Wrestler A def. Wrestler B"])
def test_card_with_results_is_hidden_by_spoiler_protection(description: str | None) -> None:
    """If a card was overwritten with results, it is hidden unless results are on."""
    raw = dict(events("day-wwe-2026-12-29.json")[0])
    raw["strDescriptionEN"] = description or raw["strResult"]
    show = normalize_event(raw)
    assert show is not None
    now = datetime(2026, 12, 20, 12, tzinfo=UTC)
    safe = show_payload(show, tz=NEW_YORK, now=now, show_results=False)
    assert safe["card"] is None
    assert safe["matches"] == []
    assert safe["notes"] == []
    assert safe["card_hidden_spoiler"] is True
    assert "result" not in safe
    assert raw["strDescriptionEN"] not in calendar_description(show, show_results=False)
    shown = show_payload(show, tz=NEW_YORK, now=now, show_results=True)
    assert shown["card"] is not None
    assert "result" in shown


# --- time zones, upcoming, filters ------------------------------------------


def test_day_depends_on_time_zone() -> None:
    """A timed show's day follows the HA time zone; an untimed one the venue."""
    raw = _show("season-wwe-2026-first6.json", 1)
    assert raw.day(NEW_YORK) == date(2026, 1, 5)
    assert raw.day(LONDON) == date(2026, 1, 6)
    untimed = _show("day-wwe-2026-12-22.json")
    assert untimed.day(TOKYO) == date(2026, 12, 22)
    assert untimed.day(NEW_YORK) == date(2026, 12, 22)


def test_upcoming_until_estimated_end() -> None:
    """A weekly show stays "upcoming" for its estimated 2 hours."""
    show = _show("season-wwe-2026-first6.json", 1)  # 01:00 UTC, weekly
    assert show.is_upcoming(datetime(2026, 1, 6, 2, 59, tzinfo=UTC), NEW_YORK)
    assert show.is_live(datetime(2026, 1, 6, 2, 0, tzinfo=UTC))
    assert not show.is_upcoming(datetime(2026, 1, 6, 3, 0, tzinfo=UTC), NEW_YORK)


def test_untimed_show_is_upcoming_all_day() -> None:
    """An untimed show is upcoming through its whole day in the HA time zone."""
    show = _show("day-wwe-2026-12-22.json")
    late = datetime(2026, 12, 23, 4, 59, tzinfo=UTC)  # 23:59 Dec 22 in New York
    assert show.is_upcoming(late, NEW_YORK)
    assert not show.is_upcoming(late, LONDON)  # already Dec 23 there


def test_upcoming_sorting_and_filters() -> None:
    """Soonest first, timed before untimed on a day, filters applied."""
    shows = [
        _show("day-wwe-2026-12-29.json"),
        _show("day-wwe-2026-12-22.json"),
        _show("day-aew-2026-12-24.json", 0),
        _show("day-aew-2026-12-24.json", 1),
        _show("day-wwe-2026-12-25.json"),
    ]
    now = datetime(2026, 12, 20, 12, tzinfo=UTC)
    every = upcoming(shows, now=now, tz=NEW_YORK, filters=Filters())
    assert [s.name for s in every] == [
        "NXT #869",
        "Collision #176 Holiday Bash",
        "Dynamite #377 Holiday Bash",
        "SmackDown #1427",
        "NXT #870",
    ]
    wwe = upcoming(shows, now=now, tz=NEW_YORK, filters=Filters(promotions=frozenset({"wwe"})))
    assert {s.promotion for s in wwe} == {"wwe"}
    no_nxt = upcoming(
        shows, now=now, tz=NEW_YORK, filters=Filters(hidden_series=frozenset({"nxt"}))
    )
    assert all(s.series != "NXT" for s in no_nxt)
    specials = upcoming(shows, now=now, tz=NEW_YORK, filters=Filters(kinds=frozenset({"special"})))
    assert specials == []
    week = upcoming(shows, now=now, tz=NEW_YORK, filters=Filters(), days=4)
    assert [s.name for s in week][-1] == "Dynamite #377 Holiday Bash"


def test_payload_contract_fields() -> None:
    """The documented payload, with nulls for missing data."""
    now = datetime(2026, 12, 20, 12, tzinfo=UTC)
    untimed = show_payload(
        _show("day-wwe-2026-12-29.json"), tz=NEW_YORK, now=now, show_results=False
    )
    assert untimed["start"] is None
    assert untimed["all_day"] is True
    assert untimed["date"] == "2026-12-29"
    assert untimed["image"] is None
    assert untimed["match_count"] == 4
    assert untimed["url"] == "https://www.thesportsdb.com/event/2653274"
    # Crowd-sourced data is passed through as is, even when wrong (real record).
    assert untimed["location"] == "WWE Performance Center, Orlando, Falkland Islands"
    timed = show_payload(
        _show("day-aew-2026-12-24.json", 1), tz=NEW_YORK, now=now, show_results=False
    )
    assert timed["start"] == "2026-12-24T01:00:00+00:00"
    assert timed["start_local"] == "2026-12-23T20:00:00-05:00"
    assert timed["date"] == "2026-12-23"
    assert timed["time_confirmed"] is True
    assert timed["image_medium"].endswith("/medium")
    assert timed["card_available"] is True
    assert timed["match_count"] == 0
    assert set(untimed) == set(timed)


# --- show logos ----------------------------------------------------------------

from custom_components.wrestling_events.show_logos import (  # noqa: E402
    SHOW_LOGOS,
    logo_for,
    normalize_series,
)


@pytest.mark.parametrize(
    ("promotion", "name", "key"),
    [
        # Real names from TheSportsDB (2025-2026 seasons).
        ("wwe", "RAW #1753", "wwe_raw"),
        ("wwe", "RAW #1702 Raw Is Stranger Things", "wwe_raw"),
        ("wwe", "WWE Monday Night Raw #1753", "wwe_raw"),
        ("wwe", "Friday Night SmackDown", "wwe_smackdown"),
        ("wwe", "SmackDown #1427", "wwe_smackdown"),
        ("wwe", "NXT #869", "wwe_nxt"),
        ("wwe", "Main Event #693", "wwe_main_event"),
        ("wwe", "WrestleMania 42 Saturday", "wwe_wrestlemania"),
        ("aew", "Dynamite #377 Holiday Bash", "aew_dynamite"),
        ("tna", "TNA iMPACT #1120", "tna_impact"),
        ("tna", "TNA\u200b Thursday Night iMPACT #1121", "tna_impact"),
        ("tna", "TNA Thu\u200brsday Night iMPACT #1122", "tna_impact"),
        # No current free logo: the promotion's logo is used instead.
        ("aew", "Collision #176 Holiday Bash", None),
        ("wwe", "EVOLVE #42", None),
        ("wwe", "Saturday Nights Main Event #7", None),
        ("wwe", "Royal Rumble", None),
        ("njpw", "Wrestle Kingdom 21 In Tokyo Dome", None),
        # A series name only counts for its own promotion.
        ("aew", "RAW #1", None),
    ],
)
def test_show_logo_for_real_names(promotion: str, name: str, key: str | None) -> None:
    """Show logos follow the names TheSportsDB really uses."""
    raw = dict(events("day-wwe-2026-12-22.json")[0])
    league = {"wwe": "4444", "aew": "4563", "tna": "4455", "njpw": "4449"}[promotion]
    raw.update(strEvent=name, idLeague=league)
    show = normalize_event(raw)
    assert show is not None
    assert "\u200b" not in show.name
    logo = logo_for(show.promotion, show.series, show.name)
    assert (logo.key if logo else None) == key


def test_show_logo_in_payload() -> None:
    """The payload has the logo URL and its attribution; null when none."""
    now = datetime(2026, 12, 20, 12, tzinfo=UTC)
    nxt = show_payload(_show("day-wwe-2026-12-22.json"), tz=NEW_YORK, now=now, show_results=False)
    assert nxt["show_logo"] == (
        "https://commons.wikimedia.org/wiki/Special:FilePath/WWE_NXT_2024_Logo.svg?width=330"
    )
    assert nxt["show_logo_local"] == "/wrestling_events_static/logos/wwe_nxt.png"
    assert nxt["show_key"] == "wwe_nxt"
    assert nxt["show_accent"] == "#d4d4d8"
    assert nxt["show_logo_credit"] == {
        "title": "WWE NXT 2024 Logo.svg",
        "author": "AJKelley",
        "license": "Public domain",
        "license_url": None,
        "source": "https://commons.wikimedia.org/wiki/File:WWE_NXT_2024_Logo.svg",
    }
    collision = show_payload(
        _show("day-aew-2026-12-24.json", 0), tz=NEW_YORK, now=now, show_results=False
    )
    assert collision["show_logo"] is None
    assert collision["show_logo_credit"] is None
    assert collision["show_key"] == "aew_collision"


def test_missing_event_badge_uses_the_league_badge() -> None:
    """An old cached show with no event badge has usable company artwork."""
    raw = dict(events("day-wwe-2026-12-22.json")[0], strLeagueBadge=None)
    show = normalize_event(raw)
    assert show is not None
    restored = Show.from_storage(show.to_storage())
    assert restored is not None
    payload = show_payload(restored, tz=NEW_YORK, now=datetime.now(UTC), show_results=False)
    assert payload["promotion_logo"] == (
        "https://r2.thesportsdb.com/images/media/league/badge/ywtxyv1453504109.png"
    )


def test_show_logo_table_is_consistent() -> None:
    """Unique keys, URLs on Commons, an author and a license for every logo."""
    assert len({logo.key for logo in SHOW_LOGOS}) == len(SHOW_LOGOS)
    for logo in SHOW_LOGOS:
        assert logo.series or logo.name_pattern
        assert all(s == normalize_series(s) for s in logo.series)
        assert logo.url.startswith("https://commons.wikimedia.org/wiki/Special:FilePath/")
        assert logo.author and logo.license
        assert logo.license == "Public domain" or logo.license_url
    assert logo_for("wwe", "SmackDown", "x") is logo_for("wwe", "smackdown!", "x")
