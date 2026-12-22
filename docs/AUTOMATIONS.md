# Calendars, sensors and automations

[Back to Wrestling Tracker](../README.md)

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
Postponed shows and shows whose venue reports a cancellation or postponement stay visible in
the dashboard schedule. Calendars and next-show start sensors skip them. Home Assistant can
queue calendar triggers before a schedule change arrives. Use the timestamp sensor for
reminders that should follow the latest start time.

Actions:

- `wrestling_events.get_shows` returns the cached upcoming shows as response data, filtered by
  promotion, kind and days. It never calls TheSportsDB.
- `wrestling_events.refresh` reads the next days again, still within the rate limits.

Show attributes, the full payload and how a dashboard can find these entities without
hard-coded IDs are documented in [DATA_CONTRACT.md](DATA_CONTRACT.md).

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

Turn the TV on 10 minutes before the next WWE show with an announced start time:

```yaml
automation:
  - alias: "Wrestling is about to start"
    triggers:
      - trigger: time
        at:
          entity_id: sensor.wrestling_tracker_wwe_next_show_start
          offset: "-00:10:00"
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
