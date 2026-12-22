# Wrestling Tracker dashboard card

[Back to Wrestling Tracker](../README.md)

The integration comes with a dashboard card. Installing the integration installs the card, so
there is no separate download or dashboard resource to add.

![An earlier Wrestling Tracker dashboard with show logos, promotion badges and announced matches](assets/card.webp)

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
  By default it uses the combined `upcoming_shows` sensor. Filters also check the matching
  promotion sensors. Set `entity` to restrict the card to one specific upcoming-shows sensor.
- To make a Raw-only card, select **WWE Raw** under **Only these shows** and set
  **Shows** to 1. Add a second card for SmackDown or select several shows in one
  card. Other numbered series can be entered using their `show_key` from the
  sensor attributes.
- The regular list is capped by **Shows listed** in the integration options
  (10 by default). A show-specific card can also use the next episode of a
  series that falls outside that list.
- The card skips the provider's results and highlights fields, even when results are turned on.
  It also hides match descriptions that look like results. The provider supplies free-form
  descriptions, so unusual wording can still slip through.
- It works in sections dashboards (full width) and masonry ones, and on phones.
- After updating the integration, refresh the browser (or clear the app's frontend cache) to get
  the new card version.

## PG Dash Next

The Sports page in [PG Dash Next](https://github.com/power-geek-tech/pg-dash-next)
reads Wrestling Tracker automatically. Update to PG Dash Next 2.49.1 and
Wrestling Tracker 0.4.1 or newer to see company logos even when there are no
upcoming episodes, and show logos and colors alongside the company badge.
On a regular Home Assistant dashboard, use the **Wrestling Tracker** custom card
above for the wrestling schedule or for individual shows.

## Logo image entities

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
