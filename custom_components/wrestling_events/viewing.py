"""Region-specific watch links and supplemental schedules."""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable
from dataclasses import replace
from datetime import UTC, datetime, timedelta
import logging
import re
from time import monotonic
from typing import TYPE_CHECKING, Any
from urllib.parse import urlsplit

import aiohttp

from .api import SportsDbClient, SportsDbError

if TYPE_CHECKING:
    from .models import Show

_LOGGER = logging.getLogger(__name__)

VIEWING_COUNTRIES = ("off", "US", "CA", "GB", "AU")
_TV_COUNTRIES = {
    "US": {"united states", "usa"},
    "CA": {"canada"},
    "GB": {"united kingdom", "uk"},
    "AU": {"australia"},
}
WWE_GUIDE = "https://www.wwe.com/get-the-app"
NETFLIX_RAW = "https://www.netflix.com/title/81788927"
TNA_PLUS = "https://watch.tnawrestling.com/"
TVMAZE_SHOWS = {
    "wwe_raw": (802, "wwe"),
    "wwe_smackdown": (803, "wwe"),
    "wwe_nxt": (2266, "wwe"),
    "aew_dynamite": (42189, "aew"),
    "aew_collision": (68778, "aew"),
    "tna_impact": (1349, "tna"),
}

# These are regular viewing options. A specific event may use other providers.
_WATCH = {
    "wwe_raw": {"US": ("Netflix", NETFLIX_RAW)},
    "wwe_smackdown": {"US": ("USA Network", WWE_GUIDE)},
    "wwe_nxt": {"US": ("The CW", WWE_GUIDE)},
    "wwe_main_event": {"US": ("Rumble", WWE_GUIDE)},
    "aew_dynamite": {
        "US": ("TBS / HBO Max", "https://www.allelitewrestling.com/aew-dynamite"),
        "CA": ("TSN2 / TSN+", "https://www.allelitewrestling.com/aew-dynamite"),
    },
    "aew_collision": {
        "US": ("TNT / HBO Max", "https://www.allelitewrestling.com/aew-collision"),
        "CA": ("USA Network Canada", "https://www.allelitewrestling.com/aew-collision"),
    },
    "tna_impact": {
        "US": ("AMC / AMC+", "https://www.amc.com/"),
        "CA": ("Sportsnet 360 / TNA+", TNA_PLUS),
    },
}
_ORGANIZER_HOSTS = {
    "wwe": {"www.wwe.com", "wwe.com"},
    "aew": {"www.allelitewrestling.com", "allelitewrestling.com"},
    "tna": {"www.tnawrestling.com", "tnawrestling.com"},
    "roh": {"www.ringofhonor.com", "ringofhonor.com", "www.allelitewrestling.com"},
    "aaa": {"www.wwe.com", "wwe.com"},
}
_TICKET_DOMAINS = (
    "ticketmaster.com",
    "ticketmaster.ca",
    "ticketmaster.co.nz",
    "ticketmaster.co.uk",
    "ticketmaster.com.au",
    "axs.com",
    "ticketek.com.au",
    "superboletos.com",
)
_SERIES_ALIASES = {
    "wwe_raw": "raw",
    "wwe_smackdown": "smackdown",
    "wwe_nxt": "nxt",
    "aew_dynamite": "dynamite",
    "aew_collision": "collision",
    "tna_impact": "impact",
}
_CLOCK = re.compile(r"\b(?:[01]?\d|2[0-3]):[0-5]\d")


def _https_url(value: Any, domains: tuple[str, ...] | set[str]) -> str | None:
    if not isinstance(value, str) or len(value) > 1000:
        return None
    try:
        url = urlsplit(value)
        host = url.hostname or ""
    except ValueError:
        return None
    if (
        url.scheme == "https"
        and not url.username
        and not url.password
        and any(host == domain or host.endswith(f".{domain}") for domain in domains)
    ):
        return value
    return None


def _normalized(value: str) -> str:
    return " ".join(re.findall(r"[^\W_]+", value.casefold()))


def _viewing_key(show: Show) -> str:
    if show.promotion == "aew" and _normalized(show.series or show.name) in {
        "collision",
        "aew collision",
    }:
        return "aew_collision"
    return show.show_key or ""


def _parse_airtime(episode: dict[str, Any]) -> datetime | None:
    airtime, stamp = episode.get("airtime"), episode.get("airstamp")
    if not isinstance(airtime, str) or not _CLOCK.fullmatch(airtime):
        return None
    if not isinstance(stamp, str):
        return None
    try:
        parsed = datetime.fromisoformat(stamp)
    except ValueError:
        return None
    return parsed.astimezone(UTC) if parsed.tzinfo else None


class ViewingSchedules:
    """Fetch supplemental data independently of the main schedule."""

    def __init__(self, session: aiohttp.ClientSession, country: str, arenas: bool) -> None:
        self._session = session
        self.country = country
        self.arenas = arenas
        self._episodes: dict[str, tuple[datetime, list[dict[str, Any]]]] = {}
        self._events: dict[str, tuple[datetime, list[dict[str, Any]]]] = {}
        self._paused_until: dict[str, float] = {}
        self._tv: dict[str, tuple[datetime, list[dict[str, Any]]]] = {}
        self._tv_retry_after: datetime | None = None

    async def _json(self, url: str, params: Any) -> Any:
        host = urlsplit(url).netloc
        if self._paused_until.get(host, 0) > monotonic():
            return None
        try:
            async with self._session.get(
                url, params=params, timeout=aiohttp.ClientTimeout(total=10), allow_redirects=False
            ) as response:
                if response.status == 429:
                    delay = response.headers.get("Retry-After", "")
                    self._paused_until[host] = monotonic() + (
                        max(60, int(delay))
                        if delay.isascii() and delay.isdecimal() and len(delay) < 10
                        else 900
                    )
                    _LOGGER.debug("Supplemental schedule rate limited by %s", host)
                    return None
                if 300 <= response.status < 400:
                    return None
                response.raise_for_status()
                return await response.json()
        except (aiohttp.ClientError, TimeoutError, ValueError) as err:
            _LOGGER.debug("Supplemental schedule unavailable from %s: %s", url, err)
            return None

    async def async_refresh(self, promotions: list[str], now: datetime, days: int) -> None:
        """Refresh only followed promotions and keep recent data through failures."""
        if self.country == "US":
            for key, (show_id, promotion) in TVMAZE_SHOWS.items():
                if promotion not in promotions:
                    continue
                response = await self._json(
                    f"https://api.tvmaze.com/shows/{show_id}",
                    [("embed[]", "previousepisode"), ("embed[]", "nextepisode")],
                )
                embedded = response.get("_embedded") if isinstance(response, dict) else None
                if isinstance(embedded, dict):
                    # Retain only fields needed for matching and airing. Summaries and
                    # thumbnails can contain spoilers even before U.S. airtime.
                    episodes = [
                        {
                            k: episode.get(k)
                            for k in ("airdate", "airtime", "airstamp", "url", "name")
                        }
                        for episode in embedded.values()
                        if isinstance(episode, dict)
                    ]
                    self._episodes[key] = now, episodes
                elif isinstance(response, dict) and "_embedded" not in response:
                    self._episodes[key] = now, []
        if self.arenas:
            for promotion in promotions:
                if promotion in _ORGANIZER_HOSTS:
                    await self._async_refresh_events(promotion, now, days)

    async def _async_refresh_events(self, promotion: str, now: datetime, days: int) -> None:
        url = "https://smackdownonyou.com/api/v1/events"
        params = {
            "promotion": promotion,
            "from": (now.date() - timedelta(days=7)).isoformat(),
            "to": (now.date() + timedelta(days=days + 1)).isoformat(),
            "per_page": "100",
        }
        events = []
        for page in range(1, 6):
            response = await self._json(url, {**params, "page": str(page)})
            if not isinstance(response, dict) or not isinstance(response.get("data"), list):
                return
            events.extend(
                {
                    k: item.get(k)
                    for k in (
                        "title",
                        "slug",
                        "event_date",
                        "venue",
                        "time_label",
                        "status",
                        "source_url",
                        "ticket_url",
                        "stale",
                    )
                }
                for item in response["data"]
                if isinstance(item, dict)
            )
            meta = response.get("meta")
            pages = meta.get("total_pages") if isinstance(meta, dict) else None
            if not isinstance(pages, int) or page >= pages:
                self._events[promotion] = now, events
                return

    async def async_refresh_tv(
        self, client: SportsDbClient, shows: Iterable[Show], now: datetime
    ) -> bool:
        """Use remaining request capacity for the nearest tracked events."""
        if (
            self.country not in _TV_COUNTRIES
            or client.paused_for
            or (self._tv_retry_after and now < self._tv_retry_after)
        ):
            return False
        cutoff = now.date() + timedelta(days=7)
        candidates = {
            show.id: show.date
            for show in shows
            if now.date() - timedelta(days=1) <= show.date <= cutoff and not show.postponed
        }
        self._tv = {key: value for key, value in self._tv.items() if key in candidates}
        due = sorted(
            (
                key
                for key in candidates
                if key not in self._tv or now - self._tv[key][0] >= timedelta(hours=6)
            ),
            key=lambda key: (candidates[key], key),
        )
        changed = False
        for event_id in due[:4]:
            self._tv_retry_after = now + timedelta(minutes=15)
            try:
                listings = await client.async_tv_listings(event_id)
            except SportsDbError as err:
                _LOGGER.debug("Optional TV listings unavailable: %s", err)
                break
            self._tv[event_id] = now, listings
            changed = True
        return changed

    def _sportsdb_tv(self, show: Show, now: datetime) -> tuple[list[str], datetime | None]:
        entry = self._tv.get(show.id)
        if entry is None or now - entry[0] > timedelta(hours=12):
            return [], None
        region = _TV_COUNTRIES.get(self.country, set())
        channels = set()
        starts = set()
        for row in entry[1]:
            if (
                str(row.get("idEvent", "")) != show.id
                or str(row.get("strCountry", "")).strip().casefold() not in region
            ):
                continue
            channel = row.get("strChannel")
            if isinstance(channel, str) and channel.strip():
                channels.add(channel.strip()[:100])
            stamp = row.get("strTimeStamp")
            if not isinstance(stamp, str):
                continue
            try:
                airing = datetime.fromisoformat(stamp)
                airing = airing.astimezone(UTC) if airing.tzinfo else airing.replace(tzinfo=UTC)
            except ValueError, OverflowError:
                continue
            if (
                row.get("strTime") == airing.strftime("%H:%M:%S")
                and row.get("dateEvent") == airing.date().isoformat()
                and abs((airing.date() - show.date).days) <= 7
            ):
                starts.add(airing)
        return sorted(channels), next(iter(starts)) if len(starts) == 1 else None

    def _episode(self, show: Show, now: datetime, *, unique_on_date: bool) -> dict[str, Any]:
        entry = self._episodes.get(_viewing_key(show))
        if entry is None or now - entry[0] > timedelta(hours=12):
            return {}
        matches = [
            episode for episode in entry[1] if episode["airdate"] == show.local_date.isoformat()
        ]
        if len(matches) == 1 and unique_on_date:
            return matches[0]
        venue = _normalized(show.venue or "")
        matches = [
            episode
            for episode in matches
            if venue and f" {venue} " in f" {_normalized(str(episode['name']))} "
        ]
        return matches[0] if len(matches) == 1 else {}

    def _event(self, show: Show, now: datetime) -> dict[str, Any]:
        entry = self._events.get(show.promotion)
        if entry is None or now - entry[0] > timedelta(days=2):
            return {}
        venue = _normalized(show.venue or "")
        if not venue:
            return {}
        series = _SERIES_ALIASES.get(_viewing_key(show))
        name = _normalized(show.name)
        matches = []
        for event in entry[1]:
            if (
                event["stale"] is not False
                or event["event_date"] != show.local_date.isoformat()
                or _normalized(str(event["venue"])) != venue
            ):
                continue
            title = _normalized(str(event["title"]))
            slug = _normalized(str(event["slug"]))
            if title == name or (series and series in (title + " " + slug).split()):
                matches.append(event)
        return matches[0] if len(matches) == 1 else {}

    def enrich_shows(self, shows: Iterable[Show], now: datetime) -> tuple[Show, ...]:
        """Join by series and air date, requiring the venue for same-day episodes."""
        shows = tuple(shows)
        counts = Counter((_viewing_key(show), show.local_date) for show in shows)
        return tuple(
            self._enrich(show, now, unique_on_date=counts[_viewing_key(show), show.local_date] == 1)
            for show in shows
        )

    def _enrich(self, show: Show, now: datetime, *, unique_on_date: bool) -> Show:
        """Attach source-attributed metadata to an otherwise unchanged show."""
        key = _viewing_key(show)
        watch = _WATCH.get(key, {}).get(self.country)
        if self.country in {"CA", "GB", "AU"} and key in {"wwe_raw", "wwe_smackdown", "wwe_nxt"}:
            watch = ("Netflix", NETFLIX_RAW if key == "wwe_raw" else WWE_GUIDE)
        if self.country != "off" and show.promotion == "wwe" and watch is None:
            watch = ("WWE viewing guide", WWE_GUIDE)
        episode = self._episode(show, now, unique_on_date=unique_on_date)
        air_source = _https_url(episode.get("url"), ("tvmaze.com",))
        broadcast_start = _parse_airtime(episode) if air_source else None
        channels, sportsdb_airtime = self._sportsdb_tv(show, now)
        if broadcast_start is None:
            broadcast_start = sportsdb_airtime
            air_source = show.url if broadcast_start else None
        event = self._event(show, now)
        venue_source = _https_url(
            event.get("source_url"), _ORGANIZER_HOSTS.get(show.promotion, set())
        )
        time_label = event.get("time_label")
        venue_status = event.get("status")
        return replace(
            show,
            watch_country=self.country if watch else None,
            watch_provider=watch[0] if watch else None,
            watch_url=watch[1] if watch else None,
            watch_schedule="Usually Mondays at 8 p.m. ET" if watch and key == "wwe_raw" else None,
            broadcast_start=broadcast_start,
            broadcast_source=air_source if broadcast_start else None,
            broadcast_country=self.country if broadcast_start or channels else None,
            broadcast_channels=channels,
            venue_time=(
                time_label[:80]
                if venue_source and isinstance(time_label, str) and _CLOCK.search(time_label)
                else None
            ),
            venue_source=venue_source,
            ticket_url=_https_url(event.get("ticket_url"), _TICKET_DOMAINS)
            if venue_source
            else None,
            venue_status=(
                venue_status
                if venue_source and venue_status in ("cancelled", "postponed", "rescheduled")
                else None
            ),
        )
