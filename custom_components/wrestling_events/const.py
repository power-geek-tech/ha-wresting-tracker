"""Constants for the Wrestling Tracker integration."""

from __future__ import annotations

from datetime import timedelta
from typing import Final

DOMAIN: Final = "wrestling_events"
NAME: Final = "Wrestling Tracker"
CONFIG_ENTRY_MINOR_VERSION: Final = 2
ATTRIBUTION: Final = "Data provided by TheSportsDB (https://www.thesportsdb.com)"

# Version of the attribute contract documented in docs/DATA_CONTRACT.md.
# Dashboards (PG Dash and others) identify this integration's sensors by the
# ``wrestling_events_schema`` attribute instead of by entity ID.
SCHEMA_VERSION: Final = 1

CONF_API_KEY: Final = "api_key"
CONF_PROMOTIONS: Final = "promotions"
CONF_KINDS: Final = "kinds"
CONF_HORIZON_DAYS: Final = "horizon_days"
CONF_SHOW_RESULTS: Final = "show_results"
CONF_HIDDEN_SERIES: Final = "hidden_series"
CONF_NEAR_REFRESH_HOURS: Final = "near_refresh_hours"
CONF_FAR_REFRESH_HOURS: Final = "far_refresh_hours"
CONF_REQUEST_INTERVAL: Final = "request_interval"
CONF_MAX_LISTED: Final = "max_listed"
CONF_VIEWING_COUNTRY: Final = "viewing_country"
CONF_ARENA_LISTINGS: Final = "arena_listings"

KIND_WEEKLY: Final = "weekly"
KIND_TOUR: Final = "tour"
KIND_SPECIAL: Final = "special"
KINDS: Final = (KIND_WEEKLY, KIND_TOUR, KIND_SPECIAL)

DEFAULT_PROMOTIONS: Final = ["wwe"]
DEFAULT_KINDS: Final = list(KINDS)
DEFAULT_HORIZON_DAYS: Final = 30
DEFAULT_NEAR_REFRESH_HOURS: Final = 3
DEFAULT_FAR_REFRESH_HOURS: Final = 24
DEFAULT_MAX_LISTED: Final = 10

HORIZON_CHOICES_FREE: Final = (7, 14, 21, 30)
HORIZON_CHOICES_PREMIUM: Final = (7, 14, 21, 30, 60, 90)

MIN_NEAR_REFRESH_HOURS: Final = 1
MIN_FAR_REFRESH_HOURS: Final = 6

# TheSportsDB documents 30 requests/minute for the shared free key "123", but
# the Cloudflare in front of it blocks bursts well below that (observed by the
# Gladys project as "error code: 1015"). One request every 7 s is ~8.5/min.
FREE_API_KEY: Final = "123"
FREE_MIN_REQUEST_INTERVAL: Final = 7.0
PREMIUM_MIN_REQUEST_INTERVAL: Final = 1.0
FREE_RATE_LIMIT_PAUSE: Final = timedelta(minutes=15)
PREMIUM_RATE_LIMIT_PAUSE: Final = timedelta(minutes=2)
# Free key: eventsday.php answers at most 3 events per request.
FREE_DAY_EVENT_LIMIT: Final = 3

# Days from yesterday to the day after tomorrow are "near": times, cards and
# postponements change most there.
NEAR_DAYS: Final = 2
# Shows are kept this many days after their date (calendar history).
KEEP_DAYS: Final = 7
# After a failed request, the same day is not retried for this long.
RETRY_AFTER: Final = timedelta(minutes=15)
# How often the background scanner wakes up to look for due work and to
# refresh time-based states (next show, countdowns).
TICK: Final = timedelta(minutes=1)
# A day that had shows must answer "no shows" this many times in a row before
# its shows are dropped (guards against a transient empty answer).
EMPTY_ANSWERS_BEFORE_REMOVAL: Final = 2
# Data older than this is flagged as stale on the status sensor.
STALE_AFTER: Final = timedelta(days=2)

# Estimated durations: TheSportsDB has no end time.
DURATION_HOURS: Final = {KIND_WEEKLY: 2, KIND_TOUR: 3, KIND_SPECIAL: 4}

STORAGE_VERSION: Final = 1

SERVICE_GET_SHOWS: Final = "get_shows"
SERVICE_GET_WRESTLER: Final = "get_wrestler"
SERVICE_REFRESH: Final = "refresh"
EVENT_CARD_CHANGED: Final = "wrestling_events_card_changed"

STATUS_LOADING: Final = "loading"
STATUS_OK: Final = "ok"
STATUS_RATE_LIMITED: Final = "rate_limited"
STATUS_ERROR: Final = "error"
STATUS_INVALID_KEY: Final = "invalid_key"
STATUSES: Final = (
    STATUS_LOADING,
    STATUS_OK,
    STATUS_RATE_LIMITED,
    STATUS_ERROR,
    STATUS_INVALID_KEY,
)
