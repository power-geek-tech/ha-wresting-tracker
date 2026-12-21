"""TheSportsDB client: parsing, errors, spacing, rate limiting, key privacy."""

from __future__ import annotations

from datetime import date
from http import HTTPStatus

import aiohttp
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
import pytest
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.wrestling_events.api import (
    BASE_URL,
    SportsDbAuthError,
    SportsDbClient,
    SportsDbConnectionError,
    SportsDbRateLimitError,
    SportsDbResponseError,
)

from .conftest import FIXTURES, load_fixture

FREE_DAY = f"{BASE_URL}/123/eventsday.php"
DAY = date(2026, 12, 22)


class FakeClock:
    """Monotonic clock and sleep that only move when asked."""

    def __init__(self) -> None:
        self.now = 1000.0
        self.sleeps: list[float] = []

    def monotonic(self) -> float:
        return self.now

    async def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds


def _client(hass: HomeAssistant, key: str | None = None, clock: FakeClock | None = None):
    clock = clock or FakeClock()
    return (
        SportsDbClient(
            async_get_clientsession(hass), key, monotonic=clock.monotonic, sleep=clock.sleep
        ),
        clock,
    )


async def test_events_of_day(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    """A real answer is returned as a list of events, with the right query."""
    aioclient_mock.get(FREE_DAY, json=load_fixture("day-wwe-2026-12-22.json"))
    client, _ = _client(hass)
    result = await client.async_events_of_day("4444", DAY)
    assert [e["strEvent"] for e in result] == ["NXT #869"]
    _, url, _, _ = aioclient_mock.mock_calls[0]
    assert url.query == {"d": "2026-12-22", "l": "4444"}
    assert not client.premium


async def test_null_events(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    """{"events": null} (verified for an empty day) is an empty list."""
    aioclient_mock.get(FREE_DAY, json={"events": None})
    client, _ = _client(hass)
    assert await client.async_events_of_day("4444", DAY) == []


async def test_requests_are_spaced(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """Free key: at least 7 s between two requests; premium: 1 s."""
    aioclient_mock.get(FREE_DAY, json={"events": None})
    client, clock = _client(hass)
    await client.async_events_of_day("4444", DAY)
    await client.async_events_of_day("4444", DAY)
    clock.now += 3
    await client.async_events_of_day("4444", DAY)
    assert clock.sleeps == [7.0, 4.0]

    aioclient_mock.get(f"{BASE_URL}/premiumkey/eventsday.php", json={"events": None})
    premium, clock = _client(hass, "premiumkey")
    await premium.async_events_of_day("4444", DAY)
    await premium.async_events_of_day("4444", DAY)
    assert clock.sleeps == [1.0]
    assert premium.premium


async def test_interval_cannot_go_below_minimum(hass: HomeAssistant) -> None:
    """A configured interval below the safe minimum is raised to it."""
    session = async_get_clientsession(hass)
    assert SportsDbClient(session, None, request_interval=1).request_interval == 7.0
    assert SportsDbClient(session, None, request_interval=30).request_interval == 30.0
    assert SportsDbClient(session, "k", request_interval=0.1).request_interval == 1.0


@pytest.mark.parametrize(
    ("status", "text"),
    [
        (HTTPStatus.TOO_MANY_REQUESTS, "Too Many Requests"),
        (HTTPStatus.OK, "error code: 1015"),  # Cloudflare's rate-limit page
    ],
)
async def test_rate_limit_pauses_every_request(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, status: int, text: str
) -> None:
    """A refusal pauses for 15 minutes without sending anything more."""
    aioclient_mock.get(FREE_DAY, status=status, text=text)
    client, clock = _client(hass)
    with pytest.raises(SportsDbRateLimitError) as err:
        await client.async_events_of_day("4444", DAY)
    assert err.value.retry_after == 900
    assert client.paused_for == 900
    with pytest.raises(SportsDbRateLimitError):
        await client.async_events_of_day("4444", DAY)
    assert aioclient_mock.call_count == 1
    clock.now += 901
    assert client.paused_for == 0


async def test_invalid_key(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    """Verified answer to a wrong key: HTTP 400 + JSON Message. Key never in errors."""
    aioclient_mock.get(
        f"{BASE_URL}/secret-key-1/eventsday.php",
        status=HTTPStatus.BAD_REQUEST,
        text=(FIXTURES / "invalid-key.json").read_text(),
    )
    client, _ = _client(hass, "secret-key-1")
    with pytest.raises(SportsDbAuthError) as err:
        await client.async_events_of_day("4444", DAY)
    assert "secret-key-1" not in str(err.value)


@pytest.mark.parametrize(
    ("kwargs", "error"),
    [
        ({"status": HTTPStatus.INTERNAL_SERVER_ERROR, "text": "oops"}, SportsDbConnectionError),
        ({"status": HTTPStatus.BAD_REQUEST, "text": "bad"}, SportsDbConnectionError),
        ({"exc": aiohttp.ClientConnectionError()}, SportsDbConnectionError),
        ({"exc": TimeoutError()}, SportsDbConnectionError),
        ({"text": "<html>maintenance</html>"}, SportsDbResponseError),
        ({"json": {"results": []}}, SportsDbResponseError),
        ({"json": {"events": "nope"}}, SportsDbResponseError),
    ],
)
async def test_errors(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, kwargs: dict, error: type
) -> None:
    """Every failure is a typed error, never a crash nor a silent empty list."""
    aioclient_mock.get(f"{BASE_URL}/k-123/eventsday.php", **kwargs)
    client, _ = _client(hass, "k-123")
    with pytest.raises(error) as err:
        await client.async_events_of_day("4444", DAY)
    assert "k-123" not in str(err.value)
