#!/usr/bin/env python3
"""Daily Amen world feed: collect today's candidate events from three open sources.

Sources (all free to use; see README for terms):
  1. GDELT raw event files  - which world events are most widely reported (last 24 h)
  2. GDACS                  - Orange and Red natural-disaster alerts (last 7 days)
  3. USGS                   - significant earthquakes (last 24 h)

Output: data/candidates/YYYY-MM-DD.json and data/candidates/latest.json.
These are raw candidates only. The daily Claude task (added later) picks the
items, writes the prayer lines and publishes docs/world.json.

Standard library only. Run:  python3 collect.py [--out data/candidates]
"""
import argparse
import collections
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
MYT = dt.timezone(dt.timedelta(hours=8))  # Daily Amen's "day" is Malaysia time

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
        },
        "errors": {},
    }
    for key, fn in (("gdelt", gdelt), ("gdacs", lambda: gdacs(today)), ("usgs", usgs)):
        try:
            result[key] = fn()
            log(key, "ok")
        except Exception as e:  # noqa: BLE001  (one source failing must not stop the others)
            result[key] = None
            result["errors"][key] = str(e)[:300]
            log(key, "FAILED", e)

    body = json.dumps(result, ensure_ascii=False, indent=1)
    for name in (f"{today.isoformat()}.json", "latest.json"):
        with open(os.path.join(args.out, name), "w", encoding="utf-8") as f:
            f.write(body + "\n")

    cutoff = today - dt.timedelta(days=KEEP_DAYS)
    for name in os.listdir(args.out):
        m = re.fullmatch(r"(\d{4}-\d{2}-\d{2})\.json", name)
        if m and dt.date.fromisoformat(m.group(1)) < cutoff:
            os.remove(os.path.join(args.out, name))

    ok = [k for k in ("gdelt", "gdacs", "usgs") if result.get(k) is not None]
    log("wrote", today, "sources ok:", ok)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
