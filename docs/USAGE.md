# Configuration and troubleshooting

[Back to Wrestling Tracker](../README.md)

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

## Broadcasts and arena listings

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

## Wrestler profiles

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
