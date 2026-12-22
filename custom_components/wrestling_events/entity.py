"""Base entity of Wrestling Tracker."""

from __future__ import annotations

from datetime import datetime, tzinfo
from typing import Any

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from .const import ATTRIBUTION, DOMAIN, NAME, SCHEMA_VERSION
from .coordinator import WrestlingEventsCoordinator
from .models import Filters, Show, upcoming
from .promotions import promotion_by_key

SCOPE_ALL = "all"


def wrestling_device_info(entry_id: str, scope: str) -> DeviceInfo:
    """Use one device for the sensors and images of each promotion."""
    promotion = promotion_by_key(scope)
    return DeviceInfo(
        identifiers={(DOMAIN, f"{entry_id}_{scope}")},
        name=f"{NAME} {promotion.name}" if promotion else NAME,
        manufacturer="TheSportsDB",
        model=promotion.full_name if promotion else "All followed promotions",
        entry_type=DeviceEntryType.SERVICE,
        configuration_url="https://www.thesportsdb.com/sport/fighting",
    )


class WrestlingEntity(CoordinatorEntity[WrestlingEventsCoordinator]):
    """An entity of one promotion, or of every followed promotion (scope "all")."""

    _attr_has_entity_name = True
    _attr_attribution = ATTRIBUTION

    def __init__(self, coordinator: WrestlingEventsCoordinator, scope: str, key: str) -> None:
        """Init with the scope (a promotion key or "all") and the entity key."""
        super().__init__(coordinator)
        entry_id = coordinator.config_entry.entry_id
        self.scope = scope
        self._attr_unique_id = f"{entry_id}_{scope}_{key}"
        self._attr_device_info = wrestling_device_info(entry_id, scope)

    @property
    def tz(self) -> tzinfo:
        """Home Assistant's time zone."""
        return dt_util.get_default_time_zone()

    @property
    def scope_filters(self) -> Filters:
        """The user's filters, narrowed to this entity's promotion."""
        filters = self.coordinator.filters
        if self.scope == SCOPE_ALL:
            return filters
        return Filters(
            promotions=frozenset({self.scope}),
            kinds=filters.kinds,
            hidden_series=filters.hidden_series,
        )

    def upcoming_shows(
        self, now: datetime | None = None, *, include_broadcast: bool = False
    ) -> list[Show]:
        """Upcoming shows of this scope, soonest first."""
        now = now or dt_util.utcnow()
        return upcoming(
            list(self.coordinator.data.shows),
            now=now,
            tz=self.tz,
            filters=self.scope_filters,
            include_broadcast=include_broadcast,
        )

    def contract_attributes(self, role: str) -> dict[str, Any]:
        """Attributes every sensor carries (see docs/DATA_CONTRACT.md)."""
        now = dt_util.utcnow()
        status = self.coordinator.data.status
        promotion = promotion_by_key(self.scope)
        return {
            "wrestling_events_schema": SCHEMA_VERSION,
            "role": role,
            "scope": self.scope,
            "promotion": None if self.scope == SCOPE_ALL else self.scope,
            "promotion_name": promotion.name if promotion else None,
            "promotion_logo": promotion.badge_url if promotion else None,
            "spoiler_protection": not self.coordinator.show_results,
            "data_stale": self.coordinator.is_stale(now),
            "last_success": status.last_success.isoformat() if status.last_success else None,
        }
