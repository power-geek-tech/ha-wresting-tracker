"""Async client for TheSportsDB API v1.

``eventsday.php?d=<date>&l=<league id>`` answers every field of an event
(card included) with the free key, at most 3 events per request.
``lookuptv.php?id=<event id>`` adds TV listings when enabled.
``eventsseason.php`` was evaluated and rejected: with the
free key it answers only the first 15 events of the year, without the card
(``strDescriptionEN`` is missing from its records).

Requests are serialized and spaced (7 s with the free key, 1 s with a premium
one). A 429, or the Cloudflare "error code: 1015" page, pauses every request
(15 minutes with the free key). The API key is part of the URL in v1, so URLs
are never logged.

The spacing/pause approach is adapted from gladys-wrestling-events by William
Deren (Apache License 2.0); ported to Python and modified.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from datetime import date, timedelta
import json
import logging
import re
import time
from typing import Any

import aiohttp

from .const import (
    FREE_API_KEY,
    FREE_MIN_REQUEST_INTERVAL,
    FREE_RATE_LIMIT_PAUSE,
    PREMIUM_MIN_REQUEST_INTERVAL,
    PREMIUM_RATE_LIMIT_PAUSE,
)

_LOGGER = logging.getLogger(__name__)

BASE_URL = "https://www.thesportsdb.com/api/v1/json"
TIMEOUT = aiohttp.ClientTimeout(total=20)
_CLOUDFLARE_LIMIT_RE = re.compile(r"error code:\s*1015", re.IGNORECASE)
_INVALID_KEY_RE = re.compile(r"invalid (premium )?api key", re.IGNORECASE)


class SportsDbError(Exception):
    """Base error of the client. Messages never contain the API key."""


class SportsDbConnectionError(SportsDbError):
    """Network failure, timeout or unexpected HTTP status."""


class SportsDbRateLimitError(SportsDbError):
    """TheSportsDB asked to slow down."""

    def __init__(self, message: str, retry_after: float) -> None:
        """Init with the number of seconds the client pauses."""
        super().__init__(message)
        self.retry_after = retry_after


class SportsDbAuthError(SportsDbError):
    """The premium API key is refused."""


class SportsDbResponseError(SportsDbError):
    """The answer is not the JSON we expect."""


class SportsDbClient:
    """A small, polite client of TheSportsDB."""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        api_key: str | None = None,
        *,
        request_interval: float | None = None,
        monotonic: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], Any] = asyncio.sleep,
        user_agent: str = "HomeAssistant-WrestlingEvents",
    ) -> None:
        """Create the client. An empty key means the shared free key."""
        self._session = session
        self._key = (api_key or "").strip()
        minimum = PREMIUM_MIN_REQUEST_INTERVAL if self._key else FREE_MIN_REQUEST_INTERVAL
        self._interval = max(minimum, request_interval or minimum)
        self._monotonic = monotonic
        self._sleep = sleep
        self._user_agent = user_agent
        self._lock = asyncio.Lock()
        self._last_request: float | None = None
        self._paused_until = 0.0

    @property
    def premium(self) -> bool:
        """Whether a premium key is set."""
        return bool(self._key)

    @property
    def request_interval(self) -> float:
        """Seconds between two requests."""
        return self._interval

    @property
    def paused_for(self) -> float:
        """Seconds left in a rate-limit pause (0 when none)."""
        return max(0.0, self._paused_until - self._monotonic())

    async def async_events_of_day(self, league_id: str, day: date) -> list[dict[str, Any]]:
        """Return the raw events of one league on one (UTC) day."""
        return await self._async_request(
            "eventsday.php", {"d": day.isoformat(), "l": str(league_id)}
        )

    async def async_tv_listings(self, event_id: str) -> list[dict[str, Any]]:
        """Return event-specific channels using the same shared request budget."""
        return await self._async_request("lookuptv.php", {"id": event_id}, "tvevent")

    async def _async_request(
        self, path: str, params: dict[str, str], field: str = "events"
    ) -> list[dict[str, Any]]:
        async with self._lock:
            if self.paused_for > 0:
                raise SportsDbRateLimitError(
                    "Paused after TheSportsDB asked to slow down", self.paused_for
                )
            if self._last_request is not None:
                wait = self._last_request + self._interval - self._monotonic()
                if wait > 0:
                    await self._sleep(wait)
            self._last_request = self._monotonic()
            label = f"{path}?" + "&".join(f"{k}={v}" for k, v in params.items())
            url = f"{BASE_URL}/{self._key or FREE_API_KEY}/{path}"
            try:
                async with self._session.get(
                    url,
                    params=params,
                    headers={"Accept": "application/json", "User-Agent": self._user_agent},
                    timeout=TIMEOUT,
                ) as response:
                    status = response.status
                    body = await response.text()
            except (TimeoutError, aiohttp.ClientError) as err:
                raise SportsDbConnectionError(f"{label}: {type(err).__name__}") from None

            if status == 429 or _CLOUDFLARE_LIMIT_RE.search(body or ""):
                pause = (
                    PREMIUM_RATE_LIMIT_PAUSE if self._key else FREE_RATE_LIMIT_PAUSE
                ).total_seconds()
                self._paused_until = self._monotonic() + pause
                raise SportsDbRateLimitError(f"{label}: too many requests", pause)
            # Verified 2026-12-20: a wrong key answers HTTP 400 with
            # {"Message": "Invalid Premium API key: ..."}.
            if status in (401, 403) or (status == 400 and _INVALID_KEY_RE.search(body or "")):
                raise SportsDbAuthError(f"{label}: the API key is refused (HTTP {status})")
            if status >= 400:
                raise SportsDbConnectionError(f"{label}: HTTP {status}")
            try:
                data = json.loads(body)
            except ValueError:
                raise SportsDbResponseError(f"{label}: the answer is not JSON") from None
            if not isinstance(data, dict) or field not in data:
                raise SportsDbResponseError(f"{label}: the answer has no {field} field")
            events = data[field]
            if events is None:
                return []
            if not isinstance(events, list):
                raise SportsDbResponseError(f"{label}: {field} is not a list")
            return [event for event in events if isinstance(event, dict)]

    def resume(self) -> None:
        """Forget a rate-limit pause (used after a configuration change)."""
        self._paused_until = 0.0


def pause_delta(error: SportsDbRateLimitError) -> timedelta:
    """The pause of a rate-limit error as a timedelta."""
    return timedelta(seconds=error.retry_after)
