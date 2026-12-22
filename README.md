<p align="center">
  <img src="docs/assets/icon.svg" width="128" alt="Wrestling Tracker icon: a gold championship belt">
</p>

# Wrestling Tracker for Home Assistant

A Home Assistant custom integration that tracks **upcoming professional wrestling shows**: WWE
(Raw, SmackDown, NXT, premium live events and specials), AEW, TNA, NJPW, ROH and nine other
promotions. You get a calendar and sensors for each promotion, the announced match cards, and
spoiler protection that is on by default.

The main schedule and match cards come from [TheSportsDB](https://www.thesportsdb.com), a free,
community-maintained sports database. Optional viewing guides, broadcast times and arena listings
add detail to tracked shows. **No account or API key is needed.** A premium TheSportsDB key is optional.

> Community project, not affiliated with or endorsed by TheSportsDB, Home Assistant, WWE or any
> other promotion.

## What you get

For each promotion you follow (device **Wrestling Tracker WWE**, **Wrestling Tracker AEW**, …):

| Entity                                    | State                                    |
| ----------------------------------------- | ---------------------------------------- |
| `calendar.wrestling_tracker_wwe_shows`            | One event per show; all-day when the time isn't known |
| `sensor.wrestling_tracker_wwe_next_show`          | Name of the next show; details, card and artwork in attributes |
| `sensor.wrestling_tracker_wwe_next_show_start`    | Start time (timestamp), `unknown` until the time is announced |
| `sensor.wrestling_tracker_wwe_upcoming_shows`     | Number of upcoming shows; the list in the `shows` attribute |

The **Wrestling Tracker** device covers every followed promotion:

| Entity                                    | State                                    |
| ----------------------------------------- | ---------------------------------------- |
| `sensor.wrestling_tracker_next_show`       | Next show of any followed promotion      |
| `sensor.wrestling_tracker_next_show_start` | Its start time                           |
| `sensor.wrestling_tracker_upcoming_shows`  | All upcoming shows                       |
| `sensor.wrestling_tracker_data_status`     | `ok`, `loading`, `rate_limited`, `error` or `invalid_key` (diagnostic) |
| `calendar.wrestling_tracker_shows`         | Every promotion in one calendar (**disabled by default**, so shows aren't listed twice) |

These are the default entity IDs for new installs. Existing installations keep their entity IDs
after updating. Home Assistant may add a suffix if an ID is already taken.

Actions:

- `wrestling_events.get_shows` returns the cached upcoming shows as response data, filtered by
  promotion, kind and days. It never calls TheSportsDB.
- `wrestling_events.refresh` reads the next days again, still within the rate limits.

Show attributes, the full payload and how a dashboard can find these entities without
hard-coded IDs are documented in [docs/DATA_CONTRACT.md](docs/DATA_CONTRACT.md).

## Dashboard card

The integration comes with a dashboard card. Installing the integration installs the card, so
there is no separate download or dashboard resource to add.

![An earlier Wrestling Tracker dashboard with show logos, promotion badges and announced matches](docs/assets/card.webp)

*Real data from 2026-12-20. Upcoming WWE TV episodes had no start time or artwork on TheSportsDB yet.*

To add it to a regular Home Assistant dashboard:

1. Install Wrestling Tracker and add it under **Settings → Devices & services → Add integration**.
2. Open the dashboard and select **Edit dashboard → Add card**.
3. Search for **Wrestling Tracker** and select the custom card. Choose the promotions
   or shows you want, then save.

If the picker only shows built-in cards, restart Home Assistant after installing or
updating the integration and reload the dashboard. You can also choose **Manual**
in the card picker and paste this YAML for a single Raw card:

```yaml
type: custom:wrestling-events-card
title: Monday Night Raw
shows: [wwe_raw]
max_shows: 1
```

To show the wider schedule, start with this configuration:

```yaml
type: custom:wrestling-events-card
title: Wrestling
max_shows: 4          # tiles to show (default 4)
max_matches: 3        # matches per tile (default 3)
show_matches: true
show_logos: true      # logos of the shows (Raw, SmackDown…); false = promotion logos only
tap_action: source    # optional: tapping a show opens it on TheSportsDB
```

Each tile uses the show's accent color when available and displays the show logo
with a small promotion badge next to the promotion name. The main tile shows the broadcast day and
time in your dashboard's time zone, viewing links and announced matches. Open **Attending in person**
for the venue, arena time and ticket link. Tap a wrestler's name for a profile with aliases, debut
year and a credited portrait when available. Shows without a logo of their own keep the promotion logo.
Event artwork, when TheSportsDB has
some, shows as a faded background and a thumbnail. Major events get a gold tag.

- The card finds the integration's sensors by their attributes, so renamed entities still work.
  By default it uses the combined `upcoming_shows` sensor. `entity` picks another one.
- To make a Raw-only card, select **WWE Raw** under **Only these shows** and set
  **Shows** to 1. Add a second card for SmackDown or select several shows in one
  card. Other numbered series can be entered using their `show_key` from the
  sensor attributes.
- The regular list is capped by **Shows listed** in the integration options
  (10 by default). A show-specific card can also use the next episode of a
  series that falls outside that list.
- **It never shows results.** It reads only the spoiler-safe fields, even when results are turned
  on, and cards that look like results stay hidden.
- It works in sections dashboards (full width) and masonry ones, and on phones.
- After updating the integration, refresh the browser (or clear the app's frontend cache) to get
  the new card version.

### PG Dash Next

The Sports page in [PG Dash Next](https://github.com/power-geek-tech/pg-dash-next)
reads Wrestling Tracker automatically. Update to PG Dash Next 2.49.1 and
Wrestling Tracker 0.4.1 or newer to see company logos even when there are no
upcoming episodes, and show logos and colors alongside the company badge.
On a regular Home Assistant dashboard, use the **Wrestling Tracker** custom card
above for the wrestling schedule or for individual shows.

### Logo image entities

Open **Settings → Devices & services → Wrestling Tracker** and select a promotion
device such as **Wrestling Tracker WWE**. Each followed promotion has a **Company Logo**
image entity. Shows with cataloged artwork have their own image entities on
that same device, such as **Raw Logo**, **SmackDown Logo**, and **NXT Logo**.
These images are available even before the schedule loads.

Use an image entity in a built-in **Picture Entity** card to display just the
logo. For example, select **Wrestling Tracker WWE Raw Logo** or use
`image.wrestling_tracker_wwe_raw_logo` in YAML. Check the promotion's device for the
actual entity ID if you've renamed it.

```yaml
type: picture-entity
entity: image.wrestling_tracker_wwe_raw_logo
show_state: false
```

<!-- ha-marketplace:exclude-start -->
## Installation

Requires **Home Assistant 2026.10 or newer**. The tests run against 2026.10.4.

### Home Assistant 2026.11 and newer (Marketplace)

HACS is built into Home Assistant as the **Marketplace** starting with 2026.11.

[![Open your Home Assistant instance and open this repository in the Marketplace.](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=power-geek-tech&repository=ha-wrestling-events&category=integration)

Or, as an administrator:

1. Go to **Settings → Marketplace**. The first time, read and accept its notice, and connect a
   GitHub account if asked (it only reads public data).
2. Select **Add from link**, enter `https://github.com/power-geek-tech/ha-wrestling-events` and choose
   the type **Integration**.
3. Open **Wrestling Tracker** and select **Install**.
4. Go to **Settings → Devices & services → Add integration** and search for **Wrestling Tracker**.
   An integration with a config flow loads without a restart on its first install. Updates need
   a restart, and the Marketplace offers one.

### Home Assistant 2026.10 (HACS)

1. **HACS → ⋮ → Custom repositories**. Add `https://github.com/power-geek-tech/ha-wrestling-events`,
   type **Integration**.
2. Download **Wrestling Tracker**, then restart Home Assistant.
3. **Settings → Devices & services → Add integration → Wrestling Tracker**.

### Manual

Copy `custom_components/wrestling_events` into your `config/custom_components/` folder, then
restart Home Assistant.
<!-- ha-marketplace:exclude-end -->

## Configuration

Setup asks for:

| Field          | Default | Notes |
| -------------- | ------- | ----- |
| Promotions     | WWE     | Each one gets a calendar and a set of sensors |
| Kinds of shows | all     | **Weekly TV** (Raw, SmackDown, NXT, Dynamite…), **tour shows** ("Day 1", "Day 2"…), **major events and specials** (premium live events, pay-per-views) |
| Days ahead     | 30      | 7, 14, 21 or 30 with the free key; 60 or 90 with a premium key |
| Viewing country | off    | U.S., Canada, U.K. or Australia for regional TV and streaming listings |
| API key        | empty   | Optional TheSportsDB premium key |

Setup makes one real request to check the connection and the key.

**Options** (Settings → Devices & services → Wrestling Tracker → Configure):

| Option                   | Default | Notes |
| ------------------------ | ------- | ----- |
| Show results (spoilers)  | off     | See [Spoilers](#spoilers) |
| Viewing country          | off     | Viewing guides and event-specific TV listings for the U.S., Canada, U.K. or Australia. U.S. also enables TVmaze airtimes for supported episodes. |
| Add arena times and ticket links | off | Match fresh organizer listings from SmackDownOnYou to tracked shows. |
| Hide these series        | none    | e.g. `Main Event`, `EVOLVE`. Matched against the name before `#` |
| Refresh the next days every | 3 h  | Yesterday to the day after tomorrow (minimum 1 h) |
| Refresh later days every | 24 h    | The rest of the window (minimum 6 h) |
| Seconds between requests | 7 (free) / 1 (premium) | Can't go lower than that |
| Shows listed             | 10      | How many shows the `upcoming_shows` sensors list |

**Reconfigure** (same page, ⋮ menu) changes the API key. If TheSportsDB refuses a premium key
later, Home Assistant asks you for a new key. Leave the field empty to go back to the free key.

### Broadcasts and arena listings

Choose a **Viewing country** during setup or in the integration options for viewing guides and a **Next broadcast**
timestamp sensor. Use that sensor for reminders or TV automations. Wrestling Tracker checks
[TheSportsDB TV listings](https://api.thesportsdb.com/documentation) for nearby events and uses a
single dated airtime in the selected market when published. For U.S. viewers it also checks
[TVmaze](https://www.tvmaze.com/api) for dated Raw, SmackDown, NXT, Dynamite, Collision and iMPACT!
episodes. An episode-specific TVmaze airtime takes precedence when available. TVmaze data is credited
and shared under CC BY-SA. Raw's usual 8 p.m. ET slot appears as guidance when an episode airtime is
unknown. Regular slots don't trigger automations.

Enable **Add arena times and ticket links** for organizer listings from the
[SmackDownOnYou API](https://smackdownonyou.com/api). A matching arena listing supplies the
organizer's time label, source and ticket link when published. The label keeps the organizer's
local wording. TV lookups share the existing TheSportsDB rate limit. Calendars and event-start
sensors use the original event start, and events with no event start stay all-day.

### Wrestler profiles

Select a name in an announced match to look it up in the
[Open Wrestling Database](https://github.com/ericrosenberg1/OWDB#api). The integration loads the
directory on first use and matches exact ring names or unambiguous aliases. Where the directory
links to Wikimedia content, the card displays a portrait only when Commons supplies an eligible
license and attribution. The profile links back to the directory and original photo.

## How the data is read

TheSportsDB is read **one promotion and one day per request** (`eventsday.php`). That is the only
free endpoint that returns the match card. The integration spaces requests **7 seconds apart**
with the free key and **1 second apart** with a premium key.

- **First run:** 30 days for one promotion is 32 requests, about 4 minutes. For five promotions it
  is about 19 minutes. Entities show `unknown` and the status sensor shows `loading` until each
  day has been read. Closest days come first.
- **After that:** near days are read every 3 hours and later days once a day. With 5 promotions
  and the free key that is about 300 requests a day.
- **Restarts:** everything is cached in `.storage/wrestling_events.<entry id>`. Setup never waits
  for the network, and after a restart only the days that are due are read again.
- **Failures:** a failed request never erases cached shows, and that day is retried 15 minutes
  later. A day that had shows must come back empty **twice in a row** before its shows are
  removed. If TheSportsDB rate-limits (HTTP 429 or Cloudflare "error code: 1015"), every request
  pauses for 15 minutes (2 with a premium key). The status sensor shows `rate_limited` and when
  requests resume.

### Free key vs premium key

| | Free key (`123`, shared by everyone) | Premium key ($9/month on TheSportsDB, Dec 2026) |
|---|---|---|
| Documented rate limit | 30 requests/min | 100 requests/min |
| Spacing used here | 7 s (bursts get blocked well below 30/min) | 1 s |
| Events per day request | **at most 3** | no practical limit |
| Days ahead offered | up to 30 | up to 90 |

The 3-events limit rarely matters per promotion per day. Days that hit it are listed in the
`days_at_free_limit` attribute of the status sensor. Premium mode is **not verified**: I had no
premium key. It uses the same endpoint with the premium key in the URL, as TheSportsDB documents.

## Spoilers

Spoiler protection is **on by default**:

- **TheSportsDB fills in results of taped shows before they air.** On 2026-12-20 the API already
  had full results for NXT episodes airing Dec 22 and Dec 29. So when results are off, the
  `strResult` field and highlight videos are **never stored or shown**.
- If a card's own text looks like results (words like "defeats", "retains", or match times like
  "(10:27)"), the card is hidden too. The `card_hidden_spoiler: true` attribute says so.
- Turning **Show results** on reads everything again, so the results are fetched. Turning it off
  removes them from the cache.

There are **no live results or match tracking**: TheSportsDB has no live data for wrestling.
`live_estimated` only means "between the start and the estimated end".

## Time zones and missing times

- Times come from TheSportsDB's UTC timestamp and are shown in Home Assistant's time zone.
- When the start time isn't announced (TheSportsDB stores `00:00:00` UTC with no local time), the
  show has **no start**: `start: null`, the start sensor is `unknown`, and the calendar event is
  all-day on the show's date at the venue. It is never shown as a midnight start.
- TheSportsDB has no end times. The calendar uses estimates: 2 h for weekly TV, 3 h for tour
  shows, 4 h for major events. Each event's description says the end is estimated.

## Examples

Notification when TheSportsDB adds matches to a previously tracked WWE show:

```yaml
automation:
  - alias: "WWE card announced"
    triggers:
      - trigger: event
        event_type: wrestling_events_card_changed
        event_data:
          promotion: wwe
    conditions:
      - condition: template
        value_template: "{{ trigger.event.data.added_matches | length > 0 }}"
    actions:
      - action: notify.notify
        data:
          title: "{{ trigger.event.data.show_name }}"
          message: "{{ trigger.event.data.added_matches | join(', ') }}"
```

Turn the TV on 10 minutes before any followed show (only shows with a known time):

```yaml
automation:
  - alias: "Wrestling is about to start"
    triggers:
      - trigger: calendar
        event: start
        offset: "-0:10:0"
        entity_id: calendar.wrestling_tracker_wwe_shows
    conditions:
      - condition: template
        value_template: "{{ not trigger.calendar_event.all_day }}"
    actions:
      - action: media_player.turn_on
        target:
          entity_id: media_player.living_room_tv
```

Markdown card listing the next shows:

```yaml
type: markdown
content: >
  {% for s in state_attr('sensor.wrestling_tracker_upcoming_shows', 'shows') or [] %}
  **{{ s.promotion_name }} – {{ s.name }}** · {{ s.date }}
  {{- ' ' ~ as_datetime(s.start_local).strftime('%H:%M') if s.time_confirmed else ' · time TBA' }}
  {{ s.location or '' }}{% if s.match_count %} · {{ s.match_count }} matches{% endif %}

  {% endfor %}
```

Getting the shows in a script:

```yaml
action: wrestling_events.get_shows
data:
  promotions: [wwe]
  kinds: [special]
  days: 60
response_variable: ples
```

## Known limitations

- **Coverage depends on TheSportsDB volunteers.** On 2026-12-20, WWE and AEW had shows listed, but
  times were often missing and artwork was often missing for upcoming WWE TV. ROH and TNA returned
  no "next event" that day. Premium live events are added when the community adds them. Some show
  less than a few weeks before the date.
- **The data can be wrong.** The integration shows what TheSportsDB has and never fixes it up.
  Real examples from 2026-12-20: two different episodes both named "RAW #1753" (Dec 21 and
  Dec 28); NXT #870 listed in "Orlando, Falkland Islands"; Collision and Dynamite with the same
  description and artwork.
- **Cards are free text.** "A vs. B" lines become `matches`. Promotional text (common for AEW)
  becomes `notes`, and no match is invented. Surprise entrants may appear after a show is taped.
- **The kind (weekly/tour/special) is guessed from the name.** Numbered shows (`RAW #1753`) are
  weekly. Saturday Night's Main Event is treated as special.
- **Free key: at most 3 events per day and promotion**, and the first run takes several minutes.
- **No live results.** Viewing guides and confirmed U.S. episode airtimes cover selected shows.
  Supplemental sources fill in details for tracked shows, so schedule coverage still depends on TheSportsDB.
- **Show logos exist for a short list of shows.** TheSportsDB only has one logo per promotion, so
  show logos come from Wikimedia Commons, for: WWE Raw, SmackDown, NXT, Main Event and
  WrestleMania; AEW Dynamite; TNA iMPACT!. Others (AEW Collision, ROH, NJPW, Evolve, Saturday
  Night's Main Event…) have no current freely licensed logo there, and keep the promotion logo.
  The Raw, SmackDown and NXT thumbnails ship with the integration. The other show
  logos load from `commons.wikimedia.org`. The catalog is in `show_logos.py`.
- English only for now.

## Troubleshooting

| Symptom | What to do |
| ------- | ---------- |
| Everything `unknown` right after setup | Normal during the first read. Check `sensor.wrestling_tracker_data_status`: `loading` with `days_pending` going down. |
| Status `rate_limited` | The shared free key is busy. The integration waits 15 minutes and goes on by itself. Don't lower the request spacing. |
| Status `error` | See its `last_error` attribute. Cached shows stay. The day is retried after 15 minutes. |
| Status `invalid_key` | A repair/reauth notification asks for a new key; leave it empty for the free key. |
| A show is missing or wrong | Check its page on TheSportsDB (the `url` attribute). You can fix it there: TheSportsDB is community-edited. |
| A card shows "hidden … spoiler" | The card text looked like results. Turn on **Show results** if you don't mind spoilers. |
| A shown time is off by hours | Check Home Assistant's time zone (Settings → System → General). |

Debug logs:

```yaml
logger:
  logs:
    custom_components.wrestling_events: debug
```

Diagnostics (Settings → Devices & services → Wrestling Tracker → ⋮ → Download diagnostics) include
the status and cached shows, never the API key and never results.

## Development

```bash
python3.14 -m venv .venv && .venv/bin/pip install -r requirements_test.txt ruff
.venv/bin/pytest tests -q          # never touches the network (recorded real answers)
node --test tests/card/card.test.mjs   # the dashboard card's logic
ruff check custom_components tests && ruff format --check custom_components tests
```

CI runs the tests, the [HACS action](https://github.com/hacs/action) and
[hassfest](https://github.com/home-assistant/actions).

## Credits and license

- Licensed under the [Apache License 2.0](LICENSE). See [NOTICE](NOTICE).
- Adapted in part from [gladys-wrestling-events](https://github.com/William-De71/gladys-wrestling-events)
  by William Deren (Apache-2.0), the same idea for Gladys Assistant. The promotion list, the
  unknown-time and show-kind rules, the duration estimates and the polite day-by-day reading
  strategy come from there, ported to Python.
- Data: [TheSportsDB](https://www.thesportsdb.com), community-maintained. Consider
  [supporting it](https://www.thesportsdb.com/pricing).
- Icon: an original championship-belt design made for this project (source:
  [docs/assets/icon.svg](docs/assets/icon.svg)). It is not any promotion's title belt.
- WWE, AEW, TNA, NJPW, ROH and all show names are trademarks of their owners.
