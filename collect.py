#!/usr/bin/env python3
"""AmenGrow world feed: collect today's candidate events from open sources.

Sources (all free to use; see README for terms):
  1. GDELT raw event files  - which world events are most widely reported (last 24 h)
  2. GDACS                  - Orange and Red natural-disaster alerts (last 7 days)
  3. USGS                   - significant earthquakes (last 24 h)
  4. Wikipedia              - "Current events" daily pages (last 2 days), with the
                              "In the news" box marking the top stories (CC BY-SA 4.0)
  5. Morning Star News      - persecuted Christians (last 7 days); reprint allowed with credit
  6. WHO Disease Outbreak News - outbreak notices (last 30 days). WHO permission 202612165
                              (14 Dec 2026): own words + credit + link; no WHO logo, never
                              imply WHO endorsement
  7. Gospel rotation        - 3 least-reached places a day, in turn, from
                              lookups/gospel_places.json (links to Wikipedia, CC BY-SA 4.0)

Output: data/candidates/YYYY-MM-DD.json and data/candidates/latest.json.
These are raw candidates only. The daily Claude task (added later) picks the
items, writes the prayer lines and publishes docs/world.json.

Standard library only. Run:  python3 collect.py [--out data/candidates]
"""
import argparse
import collections
import html
import concurrent.futures as cf
import datetime as dt
import io
import json
import os
import re
import ssl
import subprocess
import sys
import time
import urllib.error
import urllib.request
import zipfile
from urllib.parse import urlparse

UA = "Mozilla/5.0 (compatible; daily-amen-world-collector/1.0)"
HERE = os.path.dirname(os.path.abspath(__file__))
KEEP_DAYS = 14
MYT = dt.timezone(dt.timedelta(hours=8))  # AmenGrow's "day" is Malaysia time

# GDELT CAMEO root codes that signal crisis: 14 protest, 18 assault, 19 fight, 20 mass violence
CRISIS_ROOTS = {"14", "18", "19", "20"}
CRISIS_WORDS = re.compile(
    r"refugee|famine|flood|earthquake|displac|hunger|cyclone|typhoon|hurricane|storm|"
    r"killed|attack|massacre|bomb|war|ceasefire|hostage|outbreak|cholera|ebola|drought|"
    r"landslide|wildfire|persecut|church|christian|aid|humanitarian",
    re.I,
)
STOP = set(
    "news article articles world story stories index html with from that this after will have "
    "more says over into amid were what their about been than they when could would year years "
    "local today latest video live update updates politics national international region africa "
    "asia europe middle east americas home content php aspx amp www com print share".split()
)


def log(*a):
    print(*a, file=sys.stderr, flush=True)


def fetch(url, timeout=60, tries=3):
    """GET a URL. Falls back to curl if this Python's TLS is too old (seen on macOS 3.9)."""
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except (ssl.SSLError, urllib.error.URLError) as e:
            last = e
            if isinstance(getattr(e, "reason", e), ssl.SSLError) or isinstance(e, ssl.SSLError):
                out = subprocess.run(
                    ["curl", "-sfL", "-m", str(timeout), "-A", UA, url], capture_output=True
                )
                if out.returncode == 0:
                    return out.stdout
            time.sleep(2 * (i + 1))
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(2 * (i + 1))
    raise RuntimeError(f"fetch failed: {url}: {last}")


def load_fips():
    names = {}
    with open(os.path.join(HERE, "lookups", "fips_countries.tsv"), encoding="utf-8") as f:
        for line in f:
            parts = line.rstrip("\r\n").split("\t")
            if len(parts) == 2:
                names[parts[0]] = parts[1]
    return names


# ---------------------------------------------------------------- GDELT
def gdelt(top_n=15):
    last = fetch("https://data.gdeltproject.org/gdeltv2/lastupdate.txt").decode()
    m = re.search(r"/(\d{14})\.export\.CSV\.zip", last)
    if not m:
        raise RuntimeError("GDELT lastupdate.txt has no export file")
    newest = dt.datetime.strptime(m.group(1), "%Y%m%d%H%M%S")
    stamps = [(newest - dt.timedelta(minutes=15 * i)).strftime("%Y%m%d%H%M%S") for i in range(96)]

    def one(stamp):
        try:
            raw = fetch(f"https://data.gdeltproject.org/gdeltv2/{stamp}.export.CSV.zip", tries=2)
            z = zipfile.ZipFile(io.BytesIO(raw))
            return z.read(z.namelist()[0]).decode("utf-8", "replace")
        except Exception as e:  # noqa: BLE001  (a missing 15-minute file is normal)
            log("gdelt skip", stamp, e)
            return None

    fips = load_fips()
    agg = collections.defaultdict(
        lambda: {"sources": 0, "mentions": 0, "events": 0, "roots": collections.Counter(),
                 "words": collections.Counter(), "urls": collections.Counter(),
                 "places": collections.Counter()}
    )
    files = rows = 0
    with cf.ThreadPoolExecutor(8) as ex:
        for txt in ex.map(one, stamps):
            if not txt:
                continue
            files += 1
            for line in txt.split("\n"):
                r = line.split("\t")
                if len(r) < 61:
                    continue
                rows += 1
                root, cc, url = r[28], r[53], r[60]
                if not cc or not (root in CRISIS_ROOTS or CRISIS_WORDS.search(url)):
                    continue
                try:
                    ns, nm = int(r[32]), int(r[31])
                except ValueError:
                    continue
                a = agg[cc]
                a["sources"] += ns
                a["mentions"] += nm
                a["events"] += 1
                a["roots"][root] += 1
                if r[52]:
                    a["places"][r[52]] += ns
                for w in re.findall(r"[a-z]{4,}", urlparse(url).path.lower()):
                    if w not in STOP:
                        a["words"][w] += ns
                a["urls"][url] += ns

    countries = []
    for cc, a in sorted(agg.items(), key=lambda x: -x[1]["sources"])[:top_n]:
        countries.append({
            "fips": cc,
            "country": fips.get(cc, cc),
            "num_sources": a["sources"],
            "num_mentions": a["mentions"],
            "num_events": a["events"],
            "cameo_roots": dict(a["roots"].most_common(5)),
            "top_places": [p for p, _ in a["places"].most_common(5)],
            "keywords": [w for w, _ in a["words"].most_common(20)],
            # For the Claude task to understand the story only. Never shown in the app.
            "sample_urls": [u for u, _ in a["urls"].most_common(5)],
        })
    return {
        "window_end_utc": newest.isoformat() + "Z",
        "files_read": files,
        "events_read": rows,
        "countries": countries,
    }


# ---------------------------------------------------------------- GDACS
def gdacs(today):
    frm = (today - dt.timedelta(days=7)).isoformat()
    url = (
        "https://www.gdacs.org/gdacsapi/api/events/geteventlist/SEARCH"
        f"?eventlist=EQ;TC;FL;VO;DR;WF&alertlevel=Orange;Red&fromdate={frm}&todate={today.isoformat()}"
    )
    data = json.loads(fetch(url) or b"{}")
    out = []
    for f in data.get("features", []):
        p = f.get("properties", {})
        u = p.get("url")
        out.append({
            "event_type": p.get("eventtype"),
            "event_id": p.get("eventid"),
            "alert_level": p.get("alertlevel"),
            "name": p.get("name"),
            "country": p.get("country"),
            "from_date": (p.get("fromdate") or "")[:10],
            "to_date": (p.get("todate") or "")[:10],
            "severity": (p.get("severitydata") or {}).get("severitytext"),
            "url": u.get("report") if isinstance(u, dict) else u,
        })
    return out


# ---------------------------------------------------------------- USGS
def usgs():
    seen, out = set(), []
    for feed in ("significant_day", "4.5_day"):
        data = json.loads(fetch(f"https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/{feed}.geojson"))
        for f in data.get("features", []):
            p = f.get("properties", {})
            mag = p.get("mag") or 0
            if f.get("id") in seen:
                continue
            # keep: orange/red alert, M6.5+, or a "significant" quake of M5.5+ (skips small felt quakes)
            if not (p.get("alert") in ("orange", "red") or mag >= 6.5 or (feed == "significant_day" and mag >= 5.5)):
                continue
            seen.add(f.get("id"))
            out.append({
                "id": f.get("id"),
                "title": p.get("title"),
                "magnitude": mag,
                "place": p.get("place"),
                "time_utc": dt.datetime.utcfromtimestamp(p["time"] / 1000).isoformat() + "Z" if p.get("time") else None,
                "alert": p.get("alert"),
                "tsunami": p.get("tsunami"),
                "felt": p.get("felt"),
                "url": p.get("url"),
            })
    return sorted(out, key=lambda q: -(q["magnitude"] or 0))


# ---------------------------------------------------------------- Wikipedia
# Current events sections worth praying about; sports, arts and science are skipped.
WIKI_KEEP = {
    "Armed conflicts and attacks", "Disasters and accidents", "Health and environment",
    "Law and crime", "Politics and elections", "International relations",
    "Business and economy", "Religion",
}


def _plain(fragment):
    t = re.sub(r"<sup[^>]*>.*?</sup>", "", fragment, flags=re.S)  # drop [1] style refs
    t = re.sub(r"<[^>]+>", "", t)
    return re.sub(r"\s+", " ", html.unescape(t)).strip()


def _top_links(li):
    """Wikipedia article titles linked from one list item, in order."""
    out = []
    for href in re.findall(r'href="/wiki/([^"#?]+)', li):
        title = urllib.request.unquote(href).replace("_", " ")
        if ":" not in title and title not in out:
            out.append(title)
    return out[:6]


def wikipedia(now_utc):
    """Today's and yesterday's Current events pages, plus the In the news box.

    Each Current events item is a nested list: the outer items name the topic
    (e.g. "Gaza war"), the inner items are the day's events. We keep the inner
    events with their topic, under the sections in WIKI_KEEP.
    """
    days, seen = [], set()
    for back in (1, 0):  # yesterday first: it is complete; today may still be filling in
        d = (now_utc - dt.timedelta(days=back)).date()
        page = f"Portal:Current_events/{d.year}_{d.strftime('%B')}_{d.day}"
        url = ("https://en.wikipedia.org/w/api.php?action=parse&prop=text&format=json"
               f"&formatversion=2&page={urllib.request.quote(page)}")
        data = json.loads(fetch(url))
        text = (data.get("parse") or {}).get("text", "")
        items = []
        if text:
            body = text.split('class="current-events-content', 1)[-1]
            # split into sections by the bold <p><b>Heading</b></p> lines
            parts = re.split(r"<p><b>(.*?)</b>\s*</p>", body, flags=re.S)
            for i in range(1, len(parts) - 1, 2):
                section = _plain(parts[i])
                if section not in WIKI_KEEP:
                    continue
                # walk outer <li>: "Topic <ul><li>event</li>...</ul>" or a plain event
                for li in _outer_items(parts[i + 1]):
                    inner = _outer_items("<ul>" + li.split("<ul>", 1)[1]) if "<ul>" in li else []
                    topic = _plain(li.split("<ul>", 1)[0]) if inner else ""
                    for ev in inner or [li]:
                        if "<ul>" in ev:  # a third level: flatten its children
                            sub = _outer_items("<ul>" + ev.split("<ul>", 1)[1])
                            topic2 = _plain(ev.split("<ul>", 1)[0])
                            evs = [(f"{topic} / {topic2}" if topic else topic2, x) for x in sub]
                        else:
                            evs = [(topic, ev)]
                        for tp, e in evs:
                            line = _plain(e)
                            key = line[:120]
                            if len(line) < 25 or key in seen:
                                continue
                            seen.add(key)
                            items.append({"section": section, "topic": tp, "text": line,
                                          "links": _top_links(e)})
        days.append({"date": d.isoformat(), "page": page, "items": items})

    itn = []
    d = now_utc.date()
    feat = json.loads(fetch(f"https://api.wikimedia.org/feed/v1/wikipedia/en/featured/{d:%Y/%m/%d}"))
    for n in feat.get("news", []):
        itn.append({
            "text": _plain(n.get("story", "")),
            "links": [l.get("titles", {}).get("normalized") or l.get("title", "") for l in n.get("links", [])][:6],
        })
    return {
        "note": "Wikipedia text is CC BY-SA 4.0. Use only to understand events; write prayer lines in our own words.",
        "in_the_news": itn,  # editors' pick of the biggest stories; they stay up for several days
        "current_events": days,
    }


def _outer_items(fragment):
    """Top-level <li> contents of the first list level in an HTML fragment."""
    out, depth, start, i = [], 0, None, 0
    for m in re.finditer(r"<(/?)(ul|li)\b[^>]*>", fragment):
        closing, tag = m.group(1) == "/", m.group(2)
        if tag == "ul":
            depth += -1 if closing else 1
            continue
        if not closing and depth == 1 and start is None:
            start = m.end()
        elif closing and depth == 1 and start is not None:
            out.append(fragment[start:m.start()])
            start = None
    return out


# ---------------------------------------------------------------- Morning Star News
def morning_star(now_utc, days=7):
    """Recent reports on persecuted Christians. Terms on every article:
    "Articles/photos may be reprinted with credit to Morning Star News."
    """
    import email.utils
    raw = fetch("https://morningstarnews.org/feed/").decode("utf-8", "replace")
    out = []
    for it in re.findall(r"<item>(.*?)</item>", raw, flags=re.S):
        def tag(name):
            m = re.search(rf"<{name}>(.*?)</{name}>", it, flags=re.S)
            return _plain(re.sub(r"<!\[CDATA\[|\]\]>", "", m.group(1))) if m else ""
        try:
            when = email.utils.parsedate_to_datetime(tag("pubDate")).astimezone(dt.timezone.utc).replace(tzinfo=None)
        except (TypeError, ValueError):
            continue
        if now_utc - when > dt.timedelta(days=days):
            continue
        out.append({
            "title": tag("title"),
            "published_utc": when.isoformat() + "Z",
            "summary": tag("description")[:400],  # for understanding only; never shown in the app
            "categories": re.findall(r"<category><!\[CDATA\[(.*?)\]\]></category>", it)[:6],
            "url": tag("link"),
        })
    return out


# ---------------------------------------------------------------- WHO
def who(now_utc, days=30):
    """WHO Disease Outbreak News notices. Use only the facts (disease, country, date)
    in our own words, with credit and a link to the notice on who.int."""
    url = ("https://www.who.int/api/news/diseaseoutbreaknews?$top=12"
           "&$orderby=PublicationDateAndTime%20desc&$select=Title,PublicationDateAndTime,ItemDefaultUrl")
    data = json.loads(fetch(url) or b"{}")
    out = []
    for v in data.get("value", []):
        when = (v.get("PublicationDateAndTime") or "")[:10]
        try:
            d = dt.date.fromisoformat(when)
        except ValueError:
            continue
        if (now_utc.date() - d).days > days:
            continue
        out.append({
            "title": (v.get("Title") or "").strip(),
            "published": when,
            "url": "https://www.who.int/emergencies/disease-outbreak-news/item" + (v.get("ItemDefaultUrl") or ""),
        })
    return out


# ---------------------------------------------------------------- gospel rotation
GOSPEL_START = dt.date(2026, 12, 16)

def gospel(today, n=3):
    """The next n places in turn from lookups/gospel_places.json (same for everyone on a day)."""
    with open(os.path.join(HERE, "lookups", "gospel_places.json"), encoding="utf-8") as f:
        places = json.load(f)["places"]
    start = ((today - GOSPEL_START).days * n) % len(places)
    return [places[(start + i) % len(places)] for i in range(n)]


# ---------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join(HERE, "data", "candidates"))
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)

    now = dt.datetime.utcnow().replace(microsecond=0)
    today = dt.datetime.now(MYT).date()
    result = {
        "generated_utc": now.isoformat() + "Z",
        "date": today.isoformat(),  # Malaysia date
        "note": "Raw candidates. Not prayer items. Write prayer lines in our own words; never copy source text.",
        "credits": {
            "gdelt": "The GDELT Project (https://www.gdeltproject.org/)",
            "gdacs": "Global Disaster Alert and Coordination System, GDACS",
            "usgs": "U.S. Geological Survey",
            "wikipedia": "Wikipedia, Portal:Current events and In the news (CC BY-SA 4.0)",
            "morning_star": "Morning Star News (https://morningstarnews.org)",
            "who": "World Health Organization, Disease Outbreak News (https://www.who.int/emergencies/disease-outbreak-news)",
            "gospel": "Wikipedia (CC BY-SA 4.0), pages on Christianity and religion by place",
        },
        "errors": {},
    }
    sources = (
        ("gdelt", gdelt),
        ("gdacs", lambda: gdacs(today)),
        ("usgs", usgs),
        ("wikipedia", lambda: wikipedia(now)),
        ("morning_star", lambda: morning_star(now)),
        ("who", lambda: who(now)),
        ("gospel", lambda: gospel(today)),
    )
    for key, fn in sources:
        try:
            result[key] = fn()
            log(key, "ok")
        except Exception as e:  # noqa: BLE001  (one source failing must not stop the others)
            result[key] = None
            result["errors"][key] = str(e)[:300]
            log(key, "FAILED", e)

    ok = [k for k, _ in sources if result.get(k) is not None]
    if not ok:
        # Every source failed (for example the network blocked them). Keep the last good
        # latest.json instead of overwriting it with an empty file.
        log("all sources failed; nothing written")
        return 1

    body = json.dumps(result, ensure_ascii=False, indent=1)
    for name in (f"{today.isoformat()}.json", "latest.json"):
        with open(os.path.join(args.out, name), "w", encoding="utf-8") as f:
            f.write(body + "\n")

    cutoff = today - dt.timedelta(days=KEEP_DAYS)
    for name in os.listdir(args.out):
        m = re.fullmatch(r"(\d{4}-\d{2}-\d{2})\.json", name)
        if m and dt.date.fromisoformat(m.group(1)) < cutoff:
            os.remove(os.path.join(args.out, name))

    log("wrote", today, "sources ok:", ok)
    return 0


if __name__ == "__main__":
    sys.exit(main())
