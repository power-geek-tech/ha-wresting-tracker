"""Config flow of Wrestling Tracker: UI setup, options, reauth, reconfigure."""

from __future__ import annotations

from collections.abc import Mapping
import logging
from typing import Any

from homeassistant.config_entries import (
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlowWithReload,
)
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    BooleanSelector,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)
from homeassistant.util import dt as dt_util
import voluptuous as vol

from .api import (
    SportsDbAuthError,
    SportsDbClient,
    SportsDbError,
    SportsDbRateLimitError,
)
from .const import (
    CONF_API_KEY,
    CONF_ARENA_LISTINGS,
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
    CONFIG_ENTRY_MINOR_VERSION,
    DEFAULT_FAR_REFRESH_HOURS,
    DEFAULT_HORIZON_DAYS,
    DEFAULT_KINDS,
    DEFAULT_MAX_LISTED,
    DEFAULT_NEAR_REFRESH_HOURS,
    DEFAULT_PROMOTIONS,
    DOMAIN,
    FREE_MIN_REQUEST_INTERVAL,
    HORIZON_CHOICES_FREE,
    HORIZON_CHOICES_PREMIUM,
    KINDS,
    MIN_FAR_REFRESH_HOURS,
    MIN_NEAR_REFRESH_HOURS,
    NAME,
    PREMIUM_MIN_REQUEST_INTERVAL,
)
from .promotions import PROMOTIONS, promotion_by_key

_LOGGER = logging.getLogger(__name__)

_PROMOTION_SELECTOR = SelectSelector(
    SelectSelectorConfig(
        options=[
            SelectOptionDict(value=p.key, label=f"{p.name} – {p.full_name}") for p in PROMOTIONS
        ],
        multiple=True,
        mode=SelectSelectorMode.LIST,
    )
)
_KIND_SELECTOR = SelectSelector(
    SelectSelectorConfig(
        options=list(KINDS),
        multiple=True,
        mode=SelectSelectorMode.LIST,
        translation_key="kinds",
    )
)
_VIEWING_COUNTRY_SELECTOR = SelectSelector(
    SelectSelectorConfig(
        options=[
            SelectOptionDict(value="off", label="Off"),
            SelectOptionDict(value="US", label="United States"),
            SelectOptionDict(value="CA", label="Canada"),
            SelectOptionDict(value="GB", label="United Kingdom"),
            SelectOptionDict(value="AU", label="Australia"),
        ],
        mode=SelectSelectorMode.DROPDOWN,
    )
)
_KEY_SELECTOR = TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))


def _horizon_selector(premium: bool) -> SelectSelector:
    choices = HORIZON_CHOICES_PREMIUM if premium else HORIZON_CHOICES_FREE
    return SelectSelector(
        SelectSelectorConfig(
            options=[str(days) for days in choices],
            mode=SelectSelectorMode.DROPDOWN,
            translation_key="horizon",
        )
    )


async def _async_validate(hass, api_key: str | None, promotions: list[str]) -> str | None:
    """One real request; returns an error key or None."""
    client = SportsDbClient(async_get_clientsession(hass), api_key or None)
    promotion = promotion_by_key(promotions[0]) if promotions else None
    if promotion is None:
        return "no_promotions"
    try:
        await client.async_events_of_day(promotion.league_id, dt_util.now().date())
    except SportsDbAuthError:
        return "invalid_auth"
    except SportsDbRateLimitError:
        return "rate_limited"
    except SportsDbError as err:
        _LOGGER.debug("Validation request failed: %s", err)
        return "cannot_connect"
    return None


class WrestlingEventsConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle the setup."""

    VERSION = 1
    MINOR_VERSION = CONFIG_ENTRY_MINOR_VERSION

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """The first (and only) setup step."""
        errors: dict[str, str] = {}
        if user_input is not None:
            api_key = (user_input.get(CONF_API_KEY) or "").strip()
            promotions = user_input.get(CONF_PROMOTIONS) or []
            horizon = int(user_input.get(CONF_HORIZON_DAYS, DEFAULT_HORIZON_DAYS))
            if not promotions:
                errors[CONF_PROMOTIONS] = "no_promotions"
            elif not user_input.get(CONF_KINDS):
                errors[CONF_KINDS] = "no_kinds"
            elif not api_key and horizon not in HORIZON_CHOICES_FREE:
                errors[CONF_HORIZON_DAYS] = "horizon_needs_premium"
            elif error := await _async_validate(self.hass, api_key, promotions):
                errors["base"] = error
            else:
                return self.async_create_entry(
                    title=NAME,
                    data={CONF_API_KEY: api_key},
                    options={
                        CONF_PROMOTIONS: promotions,
                        CONF_KINDS: user_input[CONF_KINDS],
                        CONF_HORIZON_DAYS: horizon,
                        CONF_SHOW_RESULTS: False,
                        CONF_VIEWING_COUNTRY: user_input.get(CONF_VIEWING_COUNTRY, "off"),
                    },
                )
        schema = vol.Schema(
            {
                vol.Required(CONF_PROMOTIONS, default=DEFAULT_PROMOTIONS): _PROMOTION_SELECTOR,
                vol.Required(CONF_KINDS, default=DEFAULT_KINDS): _KIND_SELECTOR,
                vol.Required(
                    CONF_HORIZON_DAYS, default=str(DEFAULT_HORIZON_DAYS)
                ): _horizon_selector(True),
                vol.Optional(CONF_VIEWING_COUNTRY, default="off"): _VIEWING_COUNTRY_SELECTOR,
                vol.Optional(CONF_API_KEY): _KEY_SELECTOR,
            }
        )
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(schema, user_input or {}),
            errors=errors,
        )

    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> ConfigFlowResult:
        """The premium key was refused."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for a new key (empty: go back to the free key)."""
        return await self._async_key_step("reauth_confirm", user_input)

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Change the API key."""
        return await self._async_key_step("reconfigure", user_input)

    async def _async_key_step(
        self, step_id: str, user_input: dict[str, Any] | None
    ) -> ConfigFlowResult:
        entry = (
            self._get_reauth_entry()
            if step_id == "reauth_confirm"
            else self._get_reconfigure_entry()
        )
        errors: dict[str, str] = {}
        if user_input is not None:
            api_key = (user_input.get(CONF_API_KEY) or "").strip()
            promotions = entry.options.get(CONF_PROMOTIONS) or DEFAULT_PROMOTIONS
            if error := await _async_validate(self.hass, api_key, promotions):
                errors["base"] = error
            else:
                options = dict(entry.options)
                # Back on the free key: cap the horizon it allows.
                if not api_key and int(options.get(CONF_HORIZON_DAYS, 30)) > max(
                    HORIZON_CHOICES_FREE
                ):
                    options[CONF_HORIZON_DAYS] = max(HORIZON_CHOICES_FREE)
                return self.async_update_reload_and_abort(
                    entry, data={CONF_API_KEY: api_key}, options=options
                )
        return self.async_show_form(
            step_id=step_id,
            data_schema=vol.Schema({vol.Optional(CONF_API_KEY): _KEY_SELECTOR}),
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry) -> WrestlingEventsOptionsFlow:
        """Options."""
        return WrestlingEventsOptionsFlow()


class WrestlingEventsOptionsFlow(OptionsFlowWithReload):
    """What to follow and how often to read it. Saving reloads the entry."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """The options form."""
        premium = bool(self.config_entry.data.get(CONF_API_KEY))
        minimum_interval = PREMIUM_MIN_REQUEST_INTERVAL if premium else FREE_MIN_REQUEST_INTERVAL
        errors: dict[str, str] = {}
        current = {**self.config_entry.options}
        if user_input is not None:
            horizon = int(user_input[CONF_HORIZON_DAYS])
            if not user_input.get(CONF_PROMOTIONS):
                errors[CONF_PROMOTIONS] = "no_promotions"
            elif not user_input.get(CONF_KINDS):
                errors[CONF_KINDS] = "no_kinds"
            elif not premium and horizon not in HORIZON_CHOICES_FREE:
                errors[CONF_HORIZON_DAYS] = "horizon_needs_premium"
            else:
                data = dict(user_input)
                data[CONF_HORIZON_DAYS] = horizon
                data[CONF_HIDDEN_SERIES] = [
                    s.strip() for s in user_input.get(CONF_HIDDEN_SERIES) or [] if s.strip()
                ]
                for key in (
                    CONF_NEAR_REFRESH_HOURS,
                    CONF_FAR_REFRESH_HOURS,
                    CONF_REQUEST_INTERVAL,
                    CONF_MAX_LISTED,
                ):
                    if key in data:
                        data[key] = (
                            float(data[key]) if key == CONF_REQUEST_INTERVAL else int(data[key])
                        )
                return self.async_create_entry(data=data)
            current = user_input

        schema = vol.Schema(
            {
                vol.Required(CONF_PROMOTIONS): _PROMOTION_SELECTOR,
                vol.Required(CONF_KINDS): _KIND_SELECTOR,
                vol.Required(CONF_HORIZON_DAYS): _horizon_selector(premium),
                vol.Required(CONF_SHOW_RESULTS): BooleanSelector(),
                vol.Optional(CONF_VIEWING_COUNTRY): _VIEWING_COUNTRY_SELECTOR,
                vol.Optional(CONF_ARENA_LISTINGS): BooleanSelector(),
                vol.Optional(CONF_HIDDEN_SERIES): TextSelector(TextSelectorConfig(multiple=True)),
                vol.Required(CONF_NEAR_REFRESH_HOURS): NumberSelector(
                    NumberSelectorConfig(
                        min=MIN_NEAR_REFRESH_HOURS,
                        max=24,
                        step=1,
                        unit_of_measurement="h",
                        mode=NumberSelectorMode.BOX,
                    )
                ),
                vol.Required(CONF_FAR_REFRESH_HOURS): NumberSelector(
                    NumberSelectorConfig(
                        min=MIN_FAR_REFRESH_HOURS,
                        max=168,
                        step=1,
                        unit_of_measurement="h",
                        mode=NumberSelectorMode.BOX,
                    )
                ),
                vol.Required(CONF_REQUEST_INTERVAL): NumberSelector(
                    NumberSelectorConfig(
                        min=minimum_interval,
                        max=120,
                        step=0.5,
                        unit_of_measurement="s",
                        mode=NumberSelectorMode.BOX,
                    )
                ),
                vol.Required(CONF_MAX_LISTED): NumberSelector(
                    NumberSelectorConfig(min=1, max=50, step=1, mode=NumberSelectorMode.BOX)
                ),
            }
        )
        suggested = {
            CONF_PROMOTIONS: current.get(CONF_PROMOTIONS, DEFAULT_PROMOTIONS),
            CONF_KINDS: current.get(CONF_KINDS, DEFAULT_KINDS),
            CONF_HORIZON_DAYS: str(current.get(CONF_HORIZON_DAYS, DEFAULT_HORIZON_DAYS)),
            CONF_SHOW_RESULTS: current.get(CONF_SHOW_RESULTS, False),
            CONF_VIEWING_COUNTRY: current.get(CONF_VIEWING_COUNTRY, "off"),
            CONF_ARENA_LISTINGS: current.get(CONF_ARENA_LISTINGS, False),
            CONF_HIDDEN_SERIES: current.get(CONF_HIDDEN_SERIES, []),
            CONF_NEAR_REFRESH_HOURS: current.get(
                CONF_NEAR_REFRESH_HOURS, DEFAULT_NEAR_REFRESH_HOURS
            ),
            CONF_FAR_REFRESH_HOURS: current.get(CONF_FAR_REFRESH_HOURS, DEFAULT_FAR_REFRESH_HOURS),
            CONF_REQUEST_INTERVAL: current.get(CONF_REQUEST_INTERVAL, minimum_interval),
            CONF_MAX_LISTED: current.get(CONF_MAX_LISTED, DEFAULT_MAX_LISTED),
        }
        return self.async_show_form(
            step_id="init",
            data_schema=self.add_suggested_values_to_schema(schema, suggested),
            errors=errors,
        )
