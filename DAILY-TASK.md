> **Since 10 Dec 2026:** a Claude **cloud** scheduled task ("AmenGrow: daily world prayers (cloud)", 06:00 New York time, no Mac needed) starts the collector Action, runs steps 1 to 4, and pushes `docs/world.json`.
>
> **Since 12 Dec 2026:** the cloud task also copies `world.json` into the AmenGrow artifact itself (see "Cloud version of step 5" below), so the prototype no longer depends on the Mac. The Mac task's step 5 is now only a backup.


Runs every morning at 06:30 Malaysia time (UTC+8) as a scheduled task in the Claude desktop app on the owner's Mac, after the collector Action (05:00) has saved `data/candidates/latest.json`. If the Mac is off or the app is closed at 06:30, it runs the next time the app opens.

The task prompt is below. The copy the app actually runs is in `~/.claude/scheduled-tasks/daily-world-prayers/SKILL.md`; keep the two in step.

---

You are writing today's "Pray for the world" list for the AmenGrow prayer app.

## 1. Get the repo

Run in a shell:

```bash
export PATH="$HOME/.local/bin:$PATH"
R="$HOME/Documents/Daily Amen/.world-repo"
if [ -d "$R/.git" ]; then git -C "$R" pull --ff-only -q; else gh repo clone jefflai123git/daily-amen-world "$R" -- -q; fi
TZ=Asia/Kuala_Lumpur date +%F
```

`gh` is already signed in as jefflai123git. Never print or store a token.

## 2. Check the inputs

- Today = the Malaysia date printed above.
- Read `data/candidates/latest.json`. If its `date` is not today, the collector has not run: stop, change nothing, and report that.
- Read `docs/world.json`. If it already has items dated today, skip to step 5 (the list is written; only the app copy may need updating).

## 3. Choose 10 items: 7 world needs and 3 gospel items

The app shows 10 items a day, in this order: the 7 world needs first, then the 3 gospel items.

**A. 7 world needs.** From the candidates (GDELT countries, GDACS alerts, USGS quakes, Wikipedia `in_the_news` and `current_events`, Morning Star News reports, WHO `who` outbreak notices), choose the 7 world needs most worth praying for today. Only if fewer than 7 real needs qualify, write 5 or 6 rather than padding with weak items.

- **WHO (permission granted 14 Dec 2026, request 202612165):** include 1 WHO item every day (tag `crisis`) when `who` has a notice about a specific outbreak, meaning a disease in a named country or region. Prefer the newest such notice not already in `docs/world.json` in the last 14 days; if every recent one was used, take the newest anyway and pray for the people still affected, without adding new facts. Skip notices that are reports or summaries rather than an outbreak. At most 2 WHO items a day.
- Prefer events with human suffering or need: deadly conflict and attacks, disasters, displacement, hunger, disease outbreaks, persecution of Christians, grief after deadly accidents.
- Wikipedia `in_the_news` marks the biggest stories. GDELT `num_sources` shows how widely an event is reported.
- Include Morning Star News reports from the last 3 days when there are any (tag `persecution`), at most 2.
- Skip celebrity deaths, elections and government formation, sport, business and crime stories unless there is clear wide human need.
- Skip any event already in `docs/world.json` in the last 14 days, unless something major is new (then say what is new). This doesn't apply to the WHO fallback above or to gospel items.
- Mix places and topics; don't let one country take more than 2 items.
- Tags (exactly one each): disaster, crisis, persecution, unreached, mission, leaders, justice, grief.

**B. 3 gospel items.** Use the 3 places in the candidates' `gospel` list, in that order. They rotate every day so each least-reached place gets prayer in turn. Tag each one `unreached`. If `gospel` is missing, take the next 3 places from `lookups/gospel_places.json` after the ones used most recently in `docs/world.json`.

## 4. Write the items

For each item write a short `title` (2 to 6 words, a place and what happened) and a `text` that is ONE prayer sentence of 20 to 35 words, addressed to God, in our own words.

- Never copy or closely paraphrase headlines, summaries or article text, including Wikipedia's and WHO's wording.
- Use only facts the sources state. Use a number only if a source gives it. For Morning Star News, never add names or places the report leaves out.
- Pray for people; never blame a religion, ethnic group or nation. No political sides, no health or safety advice.
- **WHO items:** use only the disease, the country or region and the date from the notice title. Never give health or medical advice, never name WHO in the title or prayer, and never suggest WHO endorses or is linked to AmenGrow. No WHO logo anywhere. `url` = the notice's own `url` on who.int (a plain link).
- **Gospel items:** `title` names the place and the hope, for example "Japan: the good news". `text` prays that people there hear and receive the good news of Jesus, or for the few believers, local churches, Bible translation or those who serve there. Vary the angle so the 3 don't read alike. You may say Christians are few there; no numbers and no other facts. Never speak against another faith or people, never urge risky action, no politics. `url` = the place's `url` from the list (a Wikipedia page).
- Write both fields in all 12 languages: en, zh (Simplified), zht (Traditional), es, pt (Brazilian), ko, fr, fil, de, pl, it, ro. Natural, warm prayer language in each, not word-for-word.

Each item:

```json
{"id":"w-YYYYMMDD-NN","date":"YYYY-MM-DD","tag":"crisis","who":"others","kind":"req",
 "title":{"en":"…","zh":"…","zht":"…","es":"…","pt":"…","ko":"…","fr":"…","fil":"…","de":"…","pl":"…","it":"…","ro":"…"},
 "text":{ same 12 keys },
 "source":"Wikipedia|Morning Star News|GDACS|USGS|GDELT|WHO",
 "url":"link to the source page, or null for GDELT",
 "credit":"Wikipedia (CC BY-SA 4.0) | Morning Star News | Global Disaster Alert and Coordination System, GDACS | U.S. Geological Survey | The GDELT Project | World Health Organization, Disease Outbreak News"}
```

NN runs 01 to 10 in display order. URLs: Wikipedia = the linked article (`https://en.wikipedia.org/wiki/<Title_with_underscores>`) or the day's Current events page; Morning Star News, GDACS, USGS and WHO = their own `url` from the candidates; gospel items = the place's `url`; GDELT = `null` (never link to GDELT's sample news URLs).

Then rewrite `docs/world.json`:

- `version`: 1. `updated`: now, ISO 8601 with `+08:00`.
- `credits`: keep the six entries (GDELT, GDACS, USGS, Wikipedia, Morning Star News, WHO). If WHO is missing, add `{"source":"WHO","text":"World Health Organization, Disease Outbreak News","url":"https://www.who.int/emergencies/disease-outbreak-news"}`.
- `items`: today's items first, then earlier items from the last 14 days; drop anything older.

Check it with Python: it parses as JSON, every item has all 12 languages in `title` and `text`, ids are unique, today has 10 items (8 or 9 only when there were not enough real world needs), exactly 3 of today's items are tagged `unreached` and come last, and today has a WHO item whenever `who` had an outbreak notice. Fix and recheck until it passes.

Commit and push only `docs/world.json`:

```bash
cd "$R"
git add docs/world.json
git -c user.name=jefflai123git -c user.email=jefflai123git@users.noreply.github.com commit -q -m "World prayers for YYYY-MM-DD

Co-Authored-By: Claude <noreply@anthropic.com>"
git push -q origin main
```

## 5. Update the app's copy

The app page is a claude.ai artifact, which can't download from GitHub, so it reads its own copy of `world.json`.

1. Call `get_artifact` (claude-artifacts) with slug `48bcb671-0d05-4047-bd41-8d29fc5cb14f`. Note `version`, `read` and `artifact_title` (now "AmenGrow").
2. Call `list_files` for that slug.
3. Call `publish_files` with that slug, `base_version` = the version, `shared_live` = the `read` value, `artifact_title` = the title from get_artifact ("AmenGrow"), and only `files: [{"as": "world.json", "path": "<R>/docs/world.json"}]` (default patch mode, so the page itself is kept). Change nothing else.
4. If the publish is refused for a version conflict, read the artifact again and retry once.

### Cloud version of step 5 (Artifact tool)

Run this every day, including when step 2 found today's list already written (so a missed day catches up). The artifact can't download from GitHub, so it keeps its own copy of `world.json`.

1. Call the Artifact tool with `action: "read"` and `url: "https://claude.ai/artifact/9yx6Ppqfqqc26rzGhsRgte"`. The result names a saved file holding the full page.
2. Copy that saved file, unchanged, to `<scratchpad>/amengrow/index.html`. Don't edit the page.
3. Call the Artifact tool to publish with `url` = the same link, `file_path` = that `index.html`, `files: {"world.json": "docs/world.json"}` and `label: "World feed YYYY-MM-DD"`. Don't pass `icon` or `capabilities`.
4. If the publish is refused for a conflict, read the artifact again and retry once with the newer page.
5. Check: Artifact `action: "read"`, same `url`, `path: "world.json"`. Its first item must be dated today.
6. In the report, say whether the app copy was updated. If this step fails, report it, but the GitHub push still counts as done.

## 6. Report

Reply with today's date, the English titles with their tags, the commit SHA, and whether the app copy was updated. If anything failed, say exactly which step and why.
