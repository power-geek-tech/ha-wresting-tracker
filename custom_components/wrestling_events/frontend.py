"""Serve the Wrestling Tracker dashboard card.

The card ships inside the integration (www/), so installing the integration
installs the card: no separate dashboard resource. This follows the
Marketplace guide "Bring your own frontend code": the folder is served once in
async_setup, and the module is added to every page while an entry is loaded.
"""

from __future__ import annotations

from pathlib import Path

from homeassistant.components.frontend import add_extra_js_url, remove_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.core import HomeAssistant
from homeassistant.loader import async_get_integration

from .const import DOMAIN

STATIC_URL = f"/{DOMAIN}_static"
STATIC_DIR = Path(__file__).parent / "www"
CARD_FILE = "wrestling-events-card.js"
_DATA_URL = f"{DOMAIN}_card_url"


async def async_register_static(hass: HomeAssistant) -> None:
    """Serve www/ (once per run: a static path cannot be removed)."""
    integration = await async_get_integration(hass, DOMAIN)
    # The version makes browsers load the new file after an update.
    hass.data[_DATA_URL] = f"{STATIC_URL}/{CARD_FILE}?v={integration.version}"
    await hass.http.async_register_static_paths(
        [StaticPathConfig(STATIC_URL, str(STATIC_DIR), True)]
    )


def async_add_card(hass: HomeAssistant) -> None:
    """Load the card on every page."""
    if url := hass.data.get(_DATA_URL):
        add_extra_js_url(hass, url)


def async_remove_card(hass: HomeAssistant) -> None:
    """Stop loading the card (last entry unloaded)."""
    if url := hass.data.get(_DATA_URL):
        remove_extra_js_url(hass, url)
