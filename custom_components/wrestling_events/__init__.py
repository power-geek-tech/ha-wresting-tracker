"""The Wrestling Tracker integration.

Tracks upcoming professional wrestling shows (WWE, AEW, TNA, NJPW, ROH and
more) from TheSportsDB and exposes them as calendars and sensors.
"""

from __future__ import annotations

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv, device_registry as dr
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.typing import ConfigType

from .api import SportsDbClient
from .const import (
    CONF_API_KEY,
    CONF_ARENA_LISTINGS,
    CONF_REQUEST_INTERVAL,
    CONF_VIEWING_COUNTRY,
    CONFIG_ENTRY_MINOR_VERSION,
    DOMAIN,
    NAME,
)
from .coordinator import WrestlingConfigEntry, WrestlingEventsCoordinator
from .frontend import async_add_card, async_register_static, async_remove_card
from .services import async_setup_services
from .viewing import ViewingSchedules

PLATFORMS: list[Platform] = [Platform.CALENDAR, Platform.IMAGE, Platform.SENSOR]

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register the actions and serve the dashboard card, once."""
    async_setup_services(hass)
    await async_register_static(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: WrestlingConfigEntry) -> bool:
    """Set up Wrestling Tracker from a config entry."""
    options = {**entry.data, **entry.options}
    session = async_get_clientsession(hass)
    client = SportsDbClient(
        session,
        options.get(CONF_API_KEY) or None,
        request_interval=options.get(CONF_REQUEST_INTERVAL),
    )
    country = options.get(CONF_VIEWING_COUNTRY, "off")
    arenas = options.get(CONF_ARENA_LISTINGS, False)
    viewing = ViewingSchedules(session, country, arenas) if country != "off" or arenas else None
    coordinator = WrestlingEventsCoordinator(hass, entry, client, viewing)
    # Only the cache is read here: setup never waits on TheSportsDB, so a slow
    # or rate-limited API cannot block Home Assistant's startup.
    await coordinator.async_load()
    entry.runtime_data = coordinator

    _remove_unfollowed_devices(hass, entry, coordinator.promotions)

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    async_add_card(hass)
    entry.async_create_background_task(
        hass, coordinator.async_scan_forever(), f"{DOMAIN} scan {entry.entry_id}"
    )
    if viewing:
        entry.async_create_background_task(
            hass, coordinator.async_refresh_viewing_forever(), f"{DOMAIN} viewing {entry.entry_id}"
        )
    return True


async def async_migrate_entry(hass: HomeAssistant, entry: WrestlingConfigEntry) -> bool:
    """Update the stock entry title while preserving user-assigned names."""
    if entry.minor_version < CONFIG_ENTRY_MINOR_VERSION:
        title = NAME if entry.title == "Wrestling Events" else entry.title
        hass.config_entries.async_update_entry(
            entry, title=title, minor_version=CONFIG_ENTRY_MINOR_VERSION
        )
    return True


async def async_unload_entry(hass: HomeAssistant, entry: WrestlingConfigEntry) -> bool:
    """Unload a config entry (the background task is cancelled by HA)."""
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        await entry.runtime_data.async_flush()
        # Single config entry: unloading it means no entry is left.
        async_remove_card(hass)
    return unloaded


async def async_remove_entry(hass: HomeAssistant, entry: WrestlingConfigEntry) -> None:
    """Delete the cache when the entry is removed."""
    from homeassistant.helpers.storage import Store  # noqa: PLC0415

    await Store(hass, 1, f"{DOMAIN}.{entry.entry_id}").async_remove()


def _remove_unfollowed_devices(
    hass: HomeAssistant, entry: WrestlingConfigEntry, promotions: list[str]
) -> None:
    """Remove the devices of promotions no longer followed."""
    registry = dr.async_get(hass)
    keep = {(DOMAIN, f"{entry.entry_id}_{key}") for key in promotions}
    keep.add((DOMAIN, f"{entry.entry_id}_all"))
    for device in dr.async_entries_for_config_entry(registry, entry.entry_id):
        if not device.identifiers & keep:
            registry.async_update_device(device.id, remove_config_entry_id=entry.entry_id)
