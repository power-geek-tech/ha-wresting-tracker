# Data contract (schema 1)

This is what a dashboard such as [PG Dash (Next)](https://github.com/power-geek-tech/pg-dash-next)
can rely on to show upcoming wrestling shows **without hard-coded entity IDs**.
It is a proposal: PG Dash does not read it yet.

## How a dashboard finds the entities

Do not match entity IDs: users can rename them. Instead:

1. **Sensors.** Any `sensor.*` state whose attributes contain
   `wrestling_events_schema` (an integer) belongs to this integration. Read
   `role` and `scope` to know what it is:

   | `role`            | state                                   | main attribute       |
   | ----------------- | --------------------------------------- | -------------------- |
   | `next_show`       | name of the next show, or `unknown`     | `show` (object/null) |
   | `next_show_start` | ISO timestamp, or `unknown` if no time  | `time_confirmed`     |
   | `upcoming_shows`  | number of upcoming shows in the window  | `shows` (list)       |
   | `status`          | `ok` `loading` `rate_limited` `error` `invalid_key` | `last_error` |

   `scope` is `"all"` (every followed promotion) or a promotion key (`"wwe"`,
   `"aew"`, …). `promotion` is the same key, or `null` for `"all"`.
   On `upcoming_shows` sensors, `next_by_show` maps a `show_key` to its next
   episode if that series is absent from the capped `shows` list.

   This is the same approach PG Dash already uses for TeamTracker: it finds
   those sensors by their attribute signature (`src/core/sports.js`,
   `isTeamTracker`).

   An alternative for a dashboard that can read the entity registry
   (`config/entity_registry/list` over the WebSocket): entities with
   `platform == "wrestling_events"`, and `translation_key` in
   `next_show`, `next_show_start`, `upcoming_shows`, `status`, `shows`.

2. **Calendars.** One `calendar.*` per followed promotion (and a combined one,
   disabled by default). PG Dash's calendar page already reads every calendar
   through `GET /api/calendars/<entity_id>`, so these show up there with no
   change to PG Dash.

3. **Logo images.** Each `image.*` entity has `wrestling_events_schema`,
   `promotion`, and a `role` of `promotion_logo` or `show_logo`. Show images
   also carry `show_key` and `credit`. Read the current `entity_picture` from
   the state for the Home Assistant proxy URL. Match these attributes so renamed
   entities continue to work.

4. **Action (preferred for full lists).** `wrestling_events.get_shows` returns
   the same show objects with no attribute size concerns. Over the WebSocket:

   ```json
   {
     "type": "call_service",
     "domain": "wrestling_events",
     "service": "get_shows",
     "service_data": {"promotions": ["wwe"], "days": 14, "limit": 10},
     "return_response": true
   }
   ```

   Fields (all optional): `promotions` (followed keys), `kinds`
   (`weekly`, `tour`, `special`), `days`, `limit` (default 20, max 200),
   `include_card` (default `true`). It never calls TheSportsDB: it reads the cache.

## Common attributes of every sensor

| attribute                 | type            | meaning                                             |
| ------------------------- | --------------- | --------------------------------------------------- |
| `wrestling_events_schema` | int             | `1`. Bumped only on breaking changes.               |
| `role`                    | string          | see above                                           |
| `scope`                   | string          | `all` or a promotion key                            |
| `promotion`               | string/null     | promotion key, `null` for `all`                     |
| `promotion_name`          | string/null     | promotion display name, independent of upcoming shows |
| `promotion_logo`          | URL/null        | default company badge, independent of upcoming shows |
| `spoiler_protection`      | bool            | `true` unless the user turned results on            |
| `data_stale`              | bool            | no successful read for more than 2 days             |
| `last_success`            | ISO string/null | last successful request to TheSportsDB              |
| `attribution`             | string          | data source credit, show it near the data           |

## The show object

Every key is always present. **Missing data is `null`** (or `[]` for lists),
never an empty string and never a guess.

| key                   | type            | notes |
| --------------------- | --------------- | ----- |
| `id`                  | string          | TheSportsDB event id. Stable; use it as a key. |
| `promotion`           | string          | our key, e.g. `wwe` |
| `promotion_name`      | string          | e.g. `WWE` |
| `name`                | string          | as TheSportsDB writes it, e.g. `RAW #1753` |
| `kind`                | string          | `weekly`, `tour` or `special`, **guessed from the name** |
| `series`              | string/null     | text before `#N`: `RAW`, `SmackDown`, `NXT`… |
| `show_key`            | string/null     | show filter, e.g. `wwe_raw`, `wwe_smackdown`, `wwe_nxt`; other numbered series use the promotion key and normalized series name |
| `show_accent`         | RGB hex/null    | accent color for a branded show |
| `start`               | ISO UTC/null    | `null` when the time is not announced |
| `start_local`         | ISO/null        | `start` in Home Assistant's time zone |
| `broadcast_start`     | ISO UTC/null    | separately sourced episode airtime from TVmaze or TheSportsDB TV listings |
| `broadcast_start_local` | ISO/null      | `broadcast_start` in Home Assistant's time zone |
| `broadcast_source`    | URL/null        | TVmaze episode page or TheSportsDB event page for attribution and verification |
| `broadcast_country`   | string/null     | viewing country for the published airtime or channels |
| `broadcast_channels`  | list of strings | event-specific TheSportsDB channels for the selected market |
| `watch_country`, `watch_provider`, `watch_url` | strings/null | selected market, regular viewing provider or guide label, and viewing link |
| `watch_schedule`      | string/null     | published regular slot, such as Raw's usual Monday time. Display guidance only. |
| `venue_time`          | string/null     | organizer's time label as supplied by SmackDownOnYou, in the organizer's wording |
| `venue_source`, `ticket_url` | URLs/null | organizer listing and ticket page, when available |
| `venue_status`        | string/null     | reported arena change, such as `cancelled`, `postponed` or `rescheduled` |
| `end_estimated`       | ISO UTC/null    | start + 2 h (weekly), 3 h (tour), 4 h (special) |
| `date`                | `YYYY-MM-DD`    | the day in HA's time zone (the venue day when untimed) |
| `venue_date`          | `YYYY-MM-DD`    | the day at the venue |
| `time_confirmed`      | bool            | |
| `all_day`             | bool            | `not time_confirmed` |
| `live_estimated`      | bool            | now between `start` and `end_estimated`. **Not** a live feed. |
| `venue`, `city`, `country`, `location` | string/null | `location` joins the three |
| `image`               | URL/null        | best event artwork (thumb, else poster, square, fanart, banner) |
| `image_medium`        | URL/null        | ~500 px version of `image` |
| `thumb`, `poster`     | URL/null        | the individual artworks |
| `promotion_logo`      | URL/null        | the event's league badge or the promotion's fallback badge from TheSportsDB |
| `show_logo`           | URL/null        | the logo of the show itself (Raw, SmackDown, NXT…), from Wikimedia Commons; `null` when the show has none (use `promotion_logo`). Added in 0.3.0. |
| `show_logo_local`     | path/null       | same-origin Home Assistant path for a bundled logo, when available |
| `show_logo_credit`    | object/null     | `{title, author, license, license_url, source}` for `show_logo`; show the author and license where the logo is credited (some are CC BY-SA) |
| `url`                 | URL             | the show's page on TheSportsDB |
| `postponed`           | bool            | |
| `card_available`      | bool            | a card is announced and shown |
| `card_hidden_spoiler` | bool            | a card exists but looks like it contains results, so it is hidden |
| `card_contains_results` | bool          | card text matched the spoiler heuristic, even if results are enabled |
| `card`                | string/null     | the raw card text, one line per line |
| `matches`             | list            | `{title, participants, text}` per "A vs. B" line; `title` may be `null` |
| `match_count`         | int             | `len(matches)` |
| `notes`               | list of strings | card blocks with no "vs." (promo text, segments) |

Only when the user turned **Show results** on, three more keys appear:
`status` (TheSportsDB status, e.g. `FT`), `result` (results text) and `video`
(YouTube highlights link). A dashboard should check `spoiler_protection`
before ever showing them.

`card`, `matches`, `notes`, `show` and `shows` are excluded from the recorder
(history database), so they cost nothing in history.

## Example payload

`sensor.wrestling_wwe_next_show`, built from a real TheSportsDB record (2026-12-20; the `last_success` time is illustrative)
(`shows` of `upcoming_shows` holds a list of the same objects):

```json
{
  "state": "NXT #869",
  "attributes": {
    "wrestling_events_schema": 1,
    "role": "next_show",
    "scope": "wwe",
    "promotion": "wwe",
    "spoiler_protection": true,
    "data_stale": false,
    "last_success": "2026-12-21T17:02:11+00:00",
    "attribution": "Data provided by TheSportsDB (https://www.thesportsdb.com)",
    "show": {
      "id": "2653273",
      "promotion": "wwe",
      "promotion_name": "WWE",
      "name": "NXT #869",
      "kind": "weekly",
      "series": "NXT",
      "start": null,
      "start_local": null,
      "end_estimated": null,
      "date": "2026-12-22",
      "venue_date": "2026-12-22",
      "time_confirmed": false,
      "all_day": true,
      "live_estimated": false,
      "venue": "WWE Performance Center",
      "city": "Orlando, Florida",
      "country": "United States",
      "location": "WWE Performance Center, Orlando, Florida, United States",
      "image": null,
      "image_medium": null,
      "thumb": null,
      "poster": null,
      "promotion_logo": "https://r2.thesportsdb.com/images/media/league/badge/ywtxyv1453504109.png",
      "show_logo": "https://commons.wikimedia.org/wiki/Special:FilePath/WWE_NXT_2024_Logo.svg?width=330",
      "show_logo_credit": {"title": "WWE NXT 2024 Logo.svg", "author": "AJKelley", "license": "Public domain", "license_url": null, "source": "https://commons.wikimedia.org/wiki/File:WWE_NXT_2024_Logo.svg"},
      "url": "https://www.thesportsdb.com/event/2653273",
      "postponed": false,
      "card_available": true,
      "card_hidden_spoiler": false,
      "card": "WWE NXT North American Title Match\nJackson Drake (c) vs. Zilla Fatu\n\nMixed Christmas Chaos Tag Team Match\nLizzy Rain & Shiloh Hill vs. The Culling (Izzi Dame & Niko Vance)\n\nWWE NXT Title Match\nGrayson Waller (c) vs. Mason Rook\n\nWWE NXT Women's Title Match\nKendal Grey (c) vs. Thea Hail",
      "matches": [
        {"title": "WWE NXT North American Title Match", "participants": ["Jackson Drake (c)", "Zilla Fatu"], "text": "Jackson Drake (c) vs. Zilla Fatu"},
        {"title": "Mixed Christmas Chaos Tag Team Match", "participants": ["Lizzy Rain & Shiloh Hill", "The Culling (Izzi Dame & Niko Vance)"], "text": "Lizzy Rain & Shiloh Hill vs. The Culling (Izzi Dame & Niko Vance)"},
        {"title": "WWE NXT Title Match", "participants": ["Grayson Waller (c)", "Mason Rook"], "text": "Grayson Waller (c) vs. Mason Rook"},
        {"title": "WWE NXT Women's Title Match", "participants": ["Kendal Grey (c)", "Thea Hail"], "text": "Kendal Grey (c) vs. Thea Hail"}
      ],
      "match_count": 4,
      "notes": []
    }
  }
}
```

## Suggested PG Dash behaviour (later)

- Card on Home: from the `role: next_show` sensors (or `get_shows`), show
  `show_logo` (with `promotion_logo` as a small badge) if present, else
  `promotion_logo`, else a text-only tile; `image_medium` as background art.
- When `time_confirmed` is false, show the date only ("Tue 22 Dec · time TBA"),
  never "00:00".
- Show `matches` when `match_count > 0`, else `notes`, else "Card not announced".
- Never show `result`/`video` unless `spoiler_protection` is `false`, and even
  then consider a tap-to-reveal.
- Show the `attribution` and an "outdated" hint when `data_stale` is true.
- Settings: let the user switch off promotions by `scope`, like the TeamTracker
  `sportsOff` list.

## Match data sources under evaluation

- [AEW event pages](https://www.allelitewrestling.com/events/38) can publish
  announced matches and list scheduled appearances separately.
  [AEW results articles](https://www.allelitewrestling.com/news/aew-dynamite-winter-is-coming-results-december-9-2026)
  report outcomes. [WWE event pages](https://www.wwe.com/event/two-shows-one-night-raw-smackdown-1)
  can group two broadcasts into one taping and list featured wrestlers. A featured
  wrestler alone is insufficient evidence for a match.
- The [SmackDownOnYou public API](https://smackdownonyou.com/api) provides event
  listings with organizer links and wrestler profiles with image credits and
  selected historical results. The sampled WWE event had schedule details
  without an announced match list. The sampled Adam Page profile included a
  Commons photo with author, source and license.
- Match a secondary source to an episode using promotion, series and air date,
  with venue or an explicit event reference when needed. Retain source and image
  credits. Publish a winner only when the source explicitly reports the outcome
  and the user has enabled spoilers.

The `wrestling_events_card_changed` Home Assistant event is emitted when TheSportsDB changes
the parsed match list for a previously tracked, upcoming show. It includes `show_id`,
`promotion`, `show_name`, `added_matches`, `removed_matches` and `source`. The event skips
cards flagged by the spoiler heuristic, reordering alone, and updates that blank the match list.

## Wrestler profiles

Call `wrestling_events.get_wrestler` with `name` and request a response. The
action looks up an exact ring name or unambiguous exact alias in the
[Open Wrestling Database](https://github.com/ericrosenberg1/OWDB#api). A response
with `status: ok` has `name`, `aliases`, `debut_year`, `source` and `portrait`.
Render a portrait alongside its `title`, `author`, `source`, `license` and `license_url`.
The action returns `not_found` for unmatched or ambiguous names and `unavailable` when the
directory can't be loaded. Profiles aren't stored in sensor attributes and omit biographies and outcomes.

## Stability

Within schema 1, keys are only ever **added**, never renamed or removed.
Entity IDs may change (users can rename them); unique IDs
(`<entry id>_<scope>_<key>`) do not.
