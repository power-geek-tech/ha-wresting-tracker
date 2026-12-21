"""Promotions the integration can follow.

TheSportsDB files professional wrestling under the "Fighting" sport, one league
per promotion. The list of promotions and league ids is adapted from
gladys-wrestling-events by William Deren (Apache License 2.0), which checked
every one of them for 2026 shows. League ids re-checked against the live API on
2026-12-20 for WWE (4444), AEW (4563), NJPW (4449) and AAA (4593); ROH (4448)
and TNA (4455) answered no "next event" that day.

The keys are stored in config entries and unique ids: never change them.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Promotion:
    """A promotion and its TheSportsDB league."""

    key: str
    league_id: str
    name: str
    full_name: str


PROMOTIONS: tuple[Promotion, ...] = (
    Promotion("wwe", "4444", "WWE", "World Wrestling Entertainment"),
    Promotion("aew", "4563", "AEW", "All Elite Wrestling"),
    Promotion("tna", "4455", "TNA", "Total Nonstop Action Wrestling"),
    Promotion("njpw", "4449", "NJPW", "New Japan Pro-Wrestling"),
    Promotion("roh", "4448", "ROH", "Ring of Honor"),
    Promotion("aaa", "4593", "AAA", "Lucha Libre AAA Worldwide"),
    Promotion("cmll", "4595", "CMLL", "Consejo Mundial de Lucha Libre"),
    Promotion("stardom", "5293", "Stardom", "World Wonder Ring Stardom"),
    Promotion("ajpw", "4594", "AJPW", "All Japan Pro Wrestling"),
    Promotion("ddt", "5289", "DDT", "DDT Pro-Wrestling"),
    Promotion("dragon_gate", "5288", "Dragon Gate", "Dragon Gate"),
    Promotion("gcw", "4611", "GCW", "Game Changer Wrestling"),
    Promotion("revpro", "5290", "RevPro", "Revolution Pro Wrestling"),
    Promotion("mlp", "5911", "MLP", "Maple Leaf Pro Wrestling"),
)

BY_KEY: dict[str, Promotion] = {p.key: p for p in PROMOTIONS}
BY_LEAGUE: dict[str, Promotion] = {p.league_id: p for p in PROMOTIONS}


def promotion_by_key(key: str) -> Promotion | None:
    """Return the promotion for one of our keys."""
    return BY_KEY.get(key)


def promotion_by_league(league_id: object) -> Promotion | None:
    """Return the promotion for a TheSportsDB league id."""
    return BY_LEAGUE.get(str(league_id))
