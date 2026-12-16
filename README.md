# AmenGrow · World prayer feed

Collects today's important world events from open sources every morning, so the AmenGrow app can show a "Pray for the world" list.

## How it works

1. **06:00 New York time (19:00 Malaysia time in winter, 18:00 in summer):** a daily Claude routine starts the GitHub Action, which runs `collect.py`. It saves raw candidates to `data/candidates/YYYY-MM-DD.json` and `latest.json`, and keeps 14 days. If every source fails, nothing is written. A scheduled run at 04:17 New York time is a backup only, since GitHub often delays or skips scheduled runs.
2. **Right after:** the same routine reads `latest.json`, picks 7 world needs plus 3 gospel items (10 a day), writes prayer lines in 12 languages in our own words, and updates `docs/world.json`. See [DAILY-TASK.md](DAILY-TASK.md).
3. **GitHub Pages** serves `docs/`. The app downloads `world.json` once a day.

The first list was written on 9 Dec 2026.

## Sources (all free to use; terms checked 8–9 Dec 2026)

| Source | What we take | Terms |
|---|---|---|
| [GDELT](https://www.gdeltproject.org/) raw event files | Last 24 h of events. Conflict, protest and disaster events are grouped by country and ranked by how many news sources report them. | Free for any use, including commercial. Any use must cite the GDELT Project with a link to gdeltproject.org. |
| [GDACS](https://www.gdacs.org/) | Orange and Red disaster alerts, last 7 days | Free. Acknowledge "Global Disaster Alert and Coordination System, GDACS". Not to be presented as official alerts. |
| [USGS](https://earthquake.usgs.gov/) | Quakes with an orange or red alert, M6.5+, or "significant" quakes of M5.5+, last 24 h | US public domain. Credit "U.S. Geological Survey". |
| [Wikipedia](https://en.wikipedia.org/wiki/Portal:Current_events) Current events and In the news | Current events items for yesterday and today, in sections such as conflicts, disasters, health, crime, politics and religion (sport, arts and science skipped). The In the news box marks the biggest stories; they stay up for several days. | CC BY-SA 4.0, commercial use allowed. Credit Wikipedia with a link to the article. |
| [Morning Star News](https://morningstarnews.org/) | Reports on persecuted Christians, last 7 days | "Articles/photos may be reprinted with credit to Morning Star News." Credit Morning Star News with a link. |
| [WHO Disease Outbreak News](https://www.who.int/emergencies/disease-outbreak-news) | Outbreak notices, last 30 days (title, date, link) | **Permission granted 14 Dec 2026 (WHO request 202612165):** cite facts and summarise in our own words with attribution. No WHO logo; never state or imply WHO endorses or is affiliated with AmenGrow. Links follow WHO's [linking guidelines](https://www.who.int/about/policies/publishing/copyright/linking). Credit "World Health Organization, Disease Outbreak News". |
| Gospel rotation (`lookups/gospel_places.json`) | 3 places a day, in turn, where Christians are a small minority (41 places, about a 2-week cycle) | Our own list. Each place links to its Wikipedia page on Christianity or religion there (CC BY-SA 4.0). Prayers state no numbers or other facts. |

Rules for the published list:

- Write every prayer line in our own words. Never copy headlines, summaries or article text.
- GDELT items have **no link**. The app shows one GDELT credit with a link to gdeltproject.org.
- GDACS and USGS items may link to their own event pages.
- Wikipedia items link to the Wikipedia article. Never copy Wikipedia's wording, so the share-alike rule doesn't apply to our lines.
- Morning Star News items credit Morning Star News and link to the report. Never add names or places the report leaves out.
- Skip a story already used in the last 14 days, since In the news stories stay up for several days.
- No logos. No health or safety advice.

Sources waiting for permission (Joshua Project, SEND International, Open Doors, BBC, IFRC GO) will be added only after they agree. WHO agreed on 14 Dec 2026. ReliefWeb declined (9 Dec 2026).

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
