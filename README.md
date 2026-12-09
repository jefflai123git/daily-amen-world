# Daily Amen · World prayer feed

Collects today's important world events from three open sources every morning, so the Daily Amen app can show a "Pray for the world" list.

## How it works

1. **05:00 Malaysia time:** a GitHub Action runs `collect.py`. It saves raw candidates to `data/candidates/YYYY-MM-DD.json` and `latest.json`, and keeps 14 days.
2. **About 06:00 (not set up yet):** a daily Claude task reads `latest.json`, picks 5 to 8 events, writes prayer lines in 12 languages in our own words, and updates `docs/world.json`.
3. **GitHub Pages** serves `docs/`. The app downloads `world.json` once a day.

Until the Claude task is added, `docs/world.json` has an empty `items` list.

## Sources (all free to use; terms checked 8 Dec 2026)

| Source | What we take | Terms |
|---|---|---|
| [GDELT](https://www.gdeltproject.org/) raw event files | Last 24 h of events. Conflict, protest and disaster events are grouped by country and ranked by how many news sources report them. | Free for any use, including commercial. Any use must cite the GDELT Project with a link to gdeltproject.org. |
| [GDACS](https://www.gdacs.org/) | Orange and Red disaster alerts, last 7 days | Free. Acknowledge "Global Disaster Alert and Coordination System, GDACS". Not to be presented as official alerts. |
| [USGS](https://earthquake.usgs.gov/) | Quakes with an orange or red alert, M6.5+, or "significant" quakes of M5.5+, last 24 h | US public domain. Credit "U.S. Geological Survey". |

Rules for the published list:

- Write every prayer line in our own words. Never copy headlines, summaries or article text.
- GDELT items have **no link**. The app shows one GDELT credit with a link to gdeltproject.org.
- GDACS and USGS items may link to their own event pages.
- No logos. No health or safety advice.

Sources waiting for permission (Joshua Project, SEND International, Open Doors, BBC, IFRC GO, WHO) will be added only after they agree. ReliefWeb declined (9 Dec 2026).

## `docs/world.json`

```json
{
  "version": 1,
  "updated": "2026-12-09T06:00:00+08:00",
  "credits": [{"source": "GDELT", "text": "Event selection: The GDELT Project", "url": "https://www.gdeltproject.org/"}],
  "items": [
    {
      "id": "w-20261209-01",
      "date": "2026-12-09",
      "tag": "disaster",
      "who": "others",
      "kind": "req",
      "title": {"en": "Floods in …", "zh": "…"},
      "text": {"en": "One-sentence prayer in our own words", "zh": "…"},
      "source": "GDACS",
      "url": "https://www.gdacs.org/report.aspx?…",
      "credit": "Global Disaster Alert and Coordination System, GDACS"
    }
  ]
}
```

- **Languages:** en, zh, zht, es, pt, ko, fr, fil, de, pl, it, ro.
- **Tags:** disaster, crisis, unreached, mission, persecution, leaders, justice, grief.
- **`url`:** `null` for GDELT items.
- **Retention:** keep 14 days, newest first.

## Run it yourself

```bash
python3 collect.py
```

It uses the Python standard library only. One source failing doesn't stop the others; failures are listed under `errors` in the output.
