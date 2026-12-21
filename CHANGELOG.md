# Changelog

## 0.2.0 (2026-12-21)

- New dashboard card, `custom:wrestling-events-card`, served by the integration (nothing extra to install): glassy show tiles with promotion logo, day and bell time, countdown, venue, announced matches and event artwork. It has a visual editor, never shows results, and finds the sensors by attribute rather than by entity ID.

## 0.1.1 (2026-12-21)

- New icon: an original gold championship belt, with transparent background, trimmed to the edges as Home Assistant's brand guidelines ask. No code changes.

## 0.1.0 (2026-12-21)

First version.

- UI setup: promotions (WWE, AEW, TNA, NJPW, ROH and 9 more), kinds of shows, days ahead, optional TheSportsDB premium key.
- A calendar and sensors (next show, next show start, upcoming shows) per promotion, plus combined sensors and a data status sensor.
- Match cards parsed from TheSportsDB descriptions; event artwork and source links.
- Spoiler protection on by default: results are never stored unless turned on.
- Polite reading of TheSportsDB (one request every 7 s with the free key), a persistent cache, and handling of rate limits.
- `wrestling_events.get_shows` and `wrestling_events.refresh` actions; diagnostics.
