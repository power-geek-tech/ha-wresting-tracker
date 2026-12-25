# Changelog

## 0.5.2

- Point documentation, issue tracker and HACS links at the renamed `power-geek-tech/ha-wrestling-tracker` repository. Old links redirect.
- Fix Home Assistant validation of the viewing-country choices in setup and options.

## 0.5.1

- Keep postponed shows and venue cancellations visible on the dashboard while removing their old start times from calendars and next-show start sensors.
- Recognize more result wording in match descriptions, including abbreviated finishes and pinfalls.
- Find promotion-filtered shows beyond the combined sensor's list and report unavailable sensors and provider failures in the card.
- Keep dates readable on narrow cards and preserve keyboard focus during countdown updates.
- Drop cached shows outside the scan window when the schedule horizon is shortened.
- Run the standalone dashboard preview from the same card module as Home Assistant.

## 0.5.0

- Add optional regional viewing guides, U.S. broadcast times from TVmaze, and matching arena and ticket listings from SmackDownOnYou.
- Put scheduled airtimes and viewing links on the main card. Tap **Attending in person** for the arena, event time and tickets.
- Use TheSportsDB TV listings to supplement channels and episode airtimes in the selected market.
- Open wrestler profiles from announced matches, with aliases, debut years and credited Commons portraits when available.
- Expose a Next broadcast timestamp for automations and a card-change event for match notifications.

## 0.4.2

- Renamed the integration and dashboard card to **Wrestling Tracker**. Existing installs keep their entity IDs, service names and dashboard configuration.

## 0.4.1

- Add company and show image entities to promotion devices. Company logos are available even when the schedule is empty.
- Document the dashboard card picker, manual YAML, PG Dash Next, and logo-only cards.

## 0.4.0 (2026-12-21)

- Filter each dashboard card by show series, with access to the next episode even when it falls outside the sensor's main list.
- Bundle Raw, SmackDown and NXT artwork and use show-specific accents. Use league badges as fallbacks for all 14 supported promotions.

## 0.3.0 (2026-12-21)

- Show logos: the card shows the logo of the show itself (WWE Raw, SmackDown, NXT, Main Event, WrestleMania; AEW Dynamite; TNA iMPACT!) with a small promotion badge beside the promotion name. Shows without a logo keep the promotion logo. New card option `show_logos` (on by default).
- New payload fields `show_logo` and `show_logo_credit` (author and license). The logos come from Wikimedia Commons and are not copied into the repository.
- Invisible characters in TheSportsDB names (seen in TNA show names) are removed.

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
