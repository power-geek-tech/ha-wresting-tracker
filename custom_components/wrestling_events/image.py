"""Promotion and show artwork on the promotion's Home Assistant device."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from homeassistant.components.image import ImageEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .const import SCHEMA_VERSION
from .coordinator import WrestlingConfigEntry
from .entity import wrestling_device_info
from .frontend import STATIC_DIR
from .promotions import BY_KEY, Promotion
from .show_logos import SHOW_LOGOS, ShowLogo


async def async_setup_entry(
    hass: HomeAssistant,
    entry: WrestlingConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Register known logos without waiting for an upcoming show."""
    promotions = entry.runtime_data.promotions
    async_add_entities(
        [WrestlingLogo(hass, entry, BY_KEY[key]) for key in promotions]
        + [
            WrestlingLogo(hass, entry, BY_KEY[logo.promotion], logo)
            for logo in SHOW_LOGOS
            if logo.promotion in promotions
        ]
    )


class WrestlingLogo(ImageEntity):
    """A reusable image for a company or a show."""

    _attr_has_entity_name = True

    def __init__(
        self,
        hass: HomeAssistant,
        entry: WrestlingConfigEntry,
        promotion: Promotion,
        show: ShowLogo | None = None,
    ) -> None:
        """Assign the artwork and link the entity to the promotion's device."""
        super().__init__(hass, verify_ssl=True)
        self._attr_device_info = wrestling_device_info(entry.entry_id, promotion.key)
        self._attr_image_last_updated = dt_util.utcnow()
        self._attr_unique_id = (
            f"{entry.entry_id}_{promotion.key}_{show.key if show else 'company'}_logo"
        )
        self._attr_name = (
            f"{show.label.removeprefix(f'{promotion.name} ')} Logo" if show else "Company Logo"
        )
        self._attr_extra_state_attributes: dict[str, Any] = {
            "wrestling_events_schema": SCHEMA_VERSION,
            "role": "show_logo" if show else "promotion_logo",
            "promotion": promotion.key,
        }
        self._file: Path | None = None
        if show:
            self._attr_extra_state_attributes.update(show_key=show.key, credit=show.credit())
        if show and show.bundled:
            self._file = STATIC_DIR / "logos" / f"{show.key}.png"
            self._attr_content_type = "image/png"
        else:
            self._attr_image_url = show.url if show else promotion.badge_url

    def image(self) -> bytes | None:
        """Read a bundled PNG in the executor used by ImageEntity."""
        return self._file.read_bytes() if self._file else None
