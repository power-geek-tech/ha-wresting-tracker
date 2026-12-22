"""UI setup, options, reauth and reconfigure."""

from __future__ import annotations

from http import HTTPStatus
from unittest.mock import patch

from homeassistant.config_entries import SOURCE_USER
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType, InvalidData
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.wrestling_events.api import BASE_URL
from custom_components.wrestling_events.const import (
    CONF_API_KEY,
    CONF_FAR_REFRESH_HOURS,
    CONF_HIDDEN_SERIES,
    CONF_HORIZON_DAYS,
    CONF_KINDS,
    CONF_MAX_LISTED,
    CONF_NEAR_REFRESH_HOURS,
    CONF_PROMOTIONS,
    CONF_REQUEST_INTERVAL,
    CONF_SHOW_RESULTS,
    CONF_VIEWING_COUNTRY,
    DOMAIN,
)

from .conftest import FIXTURES

FREE = f"{BASE_URL}/123/eventsday.php"
USER_INPUT = {
    CONF_PROMOTIONS: ["wwe", "aew"],
    CONF_KINDS: ["weekly", "special"],
    CONF_HORIZON_DAYS: "14",
}


@pytest.fixture(autouse=True)
def no_setup():
    """Do not set the entry up after the flow."""
    with patch("custom_components.wrestling_events.async_setup_entry", return_value=True):
        yield


async def _start(hass: HomeAssistant):
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    assert result["type"] is FlowResultType.FORM
    return result


@pytest.mark.parametrize("country", [None, "CA"])
async def test_user_flow_free_key(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, country: str | None
) -> None:
    """Free key: one validation request, then the entry."""
    aioclient_mock.get(FREE, json={"events": None})
    result = await _start(hass)
    assert CONF_VIEWING_COUNTRY in result["data_schema"].schema
    user_input = USER_INPUT if country is None else {**USER_INPUT, CONF_VIEWING_COUNTRY: country}
    result = await hass.config_entries.flow.async_configure(result["flow_id"], user_input)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == {CONF_API_KEY: ""}
    assert result["options"] == {
        CONF_PROMOTIONS: ["wwe", "aew"],
        CONF_KINDS: ["weekly", "special"],
        CONF_HORIZON_DAYS: 14,
        CONF_SHOW_RESULTS: False,
        CONF_VIEWING_COUNTRY: country or "off",
    }
    assert aioclient_mock.call_count == 1


@pytest.mark.parametrize(
    ("mock", "error"),
    [
        ({"status": HTTPStatus.TOO_MANY_REQUESTS, "text": ""}, "rate_limited"),
        ({"status": HTTPStatus.INTERNAL_SERVER_ERROR, "text": ""}, "cannot_connect"),
        ({"exc": TimeoutError()}, "cannot_connect"),
    ],
)
async def test_user_flow_errors(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, mock: dict, error: str
) -> None:
    """API failures are shown on the form, and the user can retry."""
    aioclient_mock.get(FREE, **mock)
    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], USER_INPUT)
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": error}

    aioclient_mock.clear_requests()
    aioclient_mock.get(FREE, json={"events": None})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], USER_INPUT)
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_user_flow_invalid_premium_key(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """A refused key is reported as invalid_auth."""
    aioclient_mock.get(
        f"{BASE_URL}/badkey/eventsday.php",
        status=HTTPStatus.BAD_REQUEST,
        text=(FIXTURES / "invalid-key.json").read_text(),
    )
    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {**USER_INPUT, CONF_API_KEY: "badkey"}
    )
    assert result["errors"] == {"base": "invalid_auth"}


async def test_user_flow_validation(hass: HomeAssistant) -> None:
    """No promotion, no kind, or 90 days without a key: no request made."""
    result = await _start(hass)
    for user_input, field, error in (
        ({**USER_INPUT, CONF_PROMOTIONS: []}, CONF_PROMOTIONS, "no_promotions"),
        ({**USER_INPUT, CONF_KINDS: []}, CONF_KINDS, "no_kinds"),
        ({**USER_INPUT, CONF_HORIZON_DAYS: "90"}, CONF_HORIZON_DAYS, "horizon_needs_premium"),
    ):
        result = await hass.config_entries.flow.async_configure(result["flow_id"], user_input)
        assert result["errors"] == {field: error}


async def test_single_instance(hass: HomeAssistant) -> None:
    """Only one entry: the options hold every promotion."""
    MockConfigEntry(domain=DOMAIN, data={CONF_API_KEY: ""}).add_to_hass(hass)
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "single_instance_allowed"


async def test_options_flow(hass: HomeAssistant) -> None:
    """Options are saved with proper types; spoilers can be turned on."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_API_KEY: ""},
        options={CONF_PROMOTIONS: ["wwe"], CONF_KINDS: ["weekly"], CONF_HORIZON_DAYS: 30},
    )
    entry.add_to_hass(hass)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.FORM
    user_input = {
        CONF_PROMOTIONS: ["wwe", "njpw"],
        CONF_KINDS: ["weekly", "special"],
        CONF_HORIZON_DAYS: "21",
        CONF_SHOW_RESULTS: True,
        CONF_HIDDEN_SERIES: [" Main Event ", ""],
        CONF_NEAR_REFRESH_HOURS: 2,
        CONF_FAR_REFRESH_HOURS: 12,
        CONF_REQUEST_INTERVAL: 10,
        CONF_MAX_LISTED: 5,
    }
    result = await hass.config_entries.options.async_configure(result["flow_id"], user_input)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options[CONF_HORIZON_DAYS] == 21
    assert entry.options[CONF_HIDDEN_SERIES] == ["Main Event"]
    assert entry.options[CONF_SHOW_RESULTS] is True
    assert entry.options[CONF_REQUEST_INTERVAL] == 10.0

    # Without a premium key, 90 days is not even one of the choices.
    result = await hass.config_entries.options.async_init(entry.entry_id)
    with pytest.raises(InvalidData):
        await hass.config_entries.options.async_configure(
            result["flow_id"], {**user_input, CONF_HORIZON_DAYS: "90"}
        )


async def test_reauth_back_to_free_key(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """Reauth with an empty key returns to the free key and caps the horizon."""
    aioclient_mock.get(FREE, json={"events": None})
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_API_KEY: "old"},
        options={CONF_PROMOTIONS: ["wwe"], CONF_KINDS: ["weekly"], CONF_HORIZON_DAYS: 90},
    )
    entry.add_to_hass(hass)
    result = await entry.start_reauth_flow(hass)
    assert result["step_id"] == "reauth_confirm"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reauth_successful"
    assert entry.data == {CONF_API_KEY: ""}
    assert entry.options[CONF_HORIZON_DAYS] == 30


async def test_reconfigure_premium_key(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """A new premium key is validated, then saved."""
    aioclient_mock.get(f"{BASE_URL}/newkey/eventsday.php", json={"events": None})
    entry = MockConfigEntry(
        domain=DOMAIN, data={CONF_API_KEY: ""}, options={CONF_PROMOTIONS: ["wwe"]}
    )
    entry.add_to_hass(hass)
    result = await entry.start_reconfigure_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_API_KEY: "newkey"}
    )
    assert result["reason"] == "reconfigure_successful"
    assert entry.data == {CONF_API_KEY: "newkey"}
