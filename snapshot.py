#!/usr/bin/python3
"""Daily, anonymized snapshot of the U.S. Summer 2027 intern/co-op posting market.

Reads the posting pool that Job Hunter (a local job-search tool) collects and writes COUNTS ONLY:
postings by field, by U.S. state and by source, plus posting volume over time. It never writes company
names, job titles, links, descriptions, scores, or anything about applications.

  python3 snapshot.py            write today's snapshot (data/, history.csv, README tables)
  python3 snapshot.py --dry-run  print the counts without writing anything
"""
import collections
import csv
import datetime as dt
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
POOL = os.path.expanduser(os.environ.get("JH_POOL", "~/job-hunter/data/pool.json"))

FIELDS = [  # first match wins; checked against the lowercased title
    ("AI / ML", r"\b(machine learning|ml|ai|artificial intelligence|deep learning|nlp|llm|computer vision|genai|generative)\b"),
    ("Data", r"\b(data|analytics|analyst|business intelligence|bi)\b"),
    ("Security", r"\b(security|cyber|appsec|infosec)\b"),
    ("Cloud / DevOps / SRE", r"\b(cloud|devops|sre|site reliability|infrastructure|platform)\b"),
    ("Hardware / Embedded", r"\b(hardware|embedded|firmware|fpga|asic|silicon|chip|electrical|rtl|verification)\b"),
    ("Quant / Research", r"\b(quant|quantitative|research|scientist)\b"),
    ("Solutions / Consulting", r"\b(solutions?|consultant|consulting|sales engineer|customer engineer)\b"),
    ("Mobile / Frontend", r"\b(ios|android|mobile|front[- ]?end|ui|web)\b"),
    ("Software Engineering", r"\b(software|swe|developer|engineer|engineering|programmer|full[- ]?stack|back[- ]?end)\b"),
]
STATES = {
    "AL": "Alabama", "AK": "Alaska", "AZ": "Arizona", "AR": "Arkansas", "CA": "California", "CO": "Colorado",
    "CT": "Connecticut", "DE": "Delaware", "DC": "District of Columbia", "FL": "Florida", "GA": "Georgia",
    "HI": "Hawaii", "ID": "Idaho", "IL": "Illinois", "IN": "Indiana", "IA": "Iowa", "KS": "Kansas",
    "KY": "Kentucky", "LA": "Louisiana", "ME": "Maine", "MD": "Maryland", "MA": "Massachusetts",
    "MI": "Michigan", "MN": "Minnesota", "MS": "Mississippi", "MO": "Missouri", "MT": "Montana",
    "NE": "Nebraska", "NV": "Nevada", "NH": "New Hampshire", "NJ": "New Jersey", "NM": "New Mexico",
    "NY": "New York", "NC": "North Carolina", "ND": "North Dakota", "OH": "Ohio", "OK": "Oklahoma",
    "OR": "Oregon", "PA": "Pennsylvania", "RI": "Rhode Island", "SC": "South Carolina", "SD": "South Dakota",
    "TN": "Tennessee", "TX": "Texas", "UT": "Utah", "VT": "Vermont", "VA": "Virginia", "WA": "Washington",
    "WV": "West Virginia", "WI": "Wisconsin", "WY": "Wyoming",
}
NAME_TO_ABBR = {v.lower(): k for k, v in STATES.items()}
CITY_HINTS = {"nyc": "NY", "new york": "NY", "san francisco": "CA", "seattle": "WA", "boston": "MA",
              "chicago": "IL", "austin": "TX", "los angeles": "CA", "bay area": "CA", "washington, d.c": "DC",
              "menlo park": "CA", "mountain view": "CA", "santa clara": "CA", "san jose": "CA", "palo alto": "CA",
              "sunnyvale": "CA", "san diego": "CA", "redmond": "WA", "bellevue": "WA", "atlanta": "GA",
              "pittsburgh": "PA", "philadelphia": "PA", "denver": "CO", "dallas": "TX", "houston": "TX"}
NON_US = r"\b(united kingdom|england|london|canada|toronto|vancouver|montreal|ontario|india|bangalore|bengaluru|" \
    r"brazil|poland|warsaw|germany|berlin|munich|france|paris|worldwide|mexico|ireland|dublin|netherlands|" \
    r"amsterdam|spain|madrid|singapore|japan|tokyo|china|shanghai|australia|sydney|israel|tel aviv|" \
    r"switzerland|zurich|sweden|portugal|lisbon|romania|philippines|argentina|colombia|uk|emea|apac)\b"


def field_of(title):
    t = title.lower()
    for name, rx in FIELDS:
        if re.search(rx, t):
            return name
    return "Other"


def states_of(loc):
    l = (loc or "").lower()
    found = set()
    if "remote" in l:
        found.add("Remote")
    for name, ab in NAME_TO_ABBR.items():
        if re.search(r"\b" + re.escape(name) + r"\b", l):
            found.add(ab)
    for m in re.finditer(r"(?:,\s*|\bUS-)([A-Z]{2})\b", loc or ""):
        if m.group(1) in STATES:
            found.add(m.group(1))
    if not found - {"Remote"}:
        for hint, ab in CITY_HINTS.items():
            if hint in l:
                found.add(ab)
    if not found and re.search(NON_US, l):
        return {"Outside U.S."}
    return found or {"U.S., no state given"}


def parse_time(s):
    try:
        t = dt.datetime.fromisoformat(s.replace("Z", "+00:00"))
        return t if t.tzinfo else t.replace(tzinfo=dt.timezone.utc)
    except Exception:
        return None


def snapshot(now=None):
    now = now or dt.datetime.now(dt.timezone.utc)
    pool = json.load(open(POOL))
    jobs = [j for j in pool.values() if not j.get("removed") and not j.get("closed")
            and states_of(j.get("location", "")) != {"Outside U.S."}]
    by_field, by_state, by_source = collections.Counter(), collections.Counter(), collections.Counter()
    new_24h, new_7d = 0, 0
    for j in jobs:
        by_field[field_of(j.get("title", ""))] += 1
        for s in states_of(j.get("location", "")):
            by_state[s] += 1
        src = j.get("source", "Other")
        by_source["GitHub internship lists" if src.startswith("GitHub") else src] += 1
        t = parse_time(j.get("posted") or "")
        if t:
            age = now - t
            new_24h += age <= dt.timedelta(hours=24)
            new_7d += age <= dt.timedelta(days=7)
    for k in [k for k, v in by_source.items() if v < 50 or k == "career-ops"]:
        by_source["Other boards"] += by_source.pop(k)
    return {
        "date": now.astimezone().date().isoformat(),
        "open_postings": len(jobs),
        "posted_last_24h": new_24h,
        "posted_last_7d": new_7d,
        "by_field": dict(by_field.most_common()),
        "by_state": dict(by_state.most_common()),
        "by_source": dict(by_source.most_common()),
    }


def table(counter, total, head, limit=None):
    rows = list(counter.items())[:limit] if limit else list(counter.items())
    out = [f"| {head} | Postings | Share |", "| --- | ---: | ---: |"]
    for k, v in rows:
        name = STATES.get(k, k)
        out.append(f"| {name} | {v:,} | {100 * v / total:.1f}% |")
    return "\n".join(out)


def write(s):
    os.makedirs(os.path.join(ROOT, "data"), exist_ok=True)
    with open(os.path.join(ROOT, "data", f"{s['date']}.json"), "w") as f:
        json.dump(s, f, indent=2)
    hist = os.path.join(ROOT, "history.csv")
    rows = []
    if os.path.exists(hist):
        rows = [r for r in csv.DictReader(open(hist)) if r["date"] != s["date"]]
    rows.append({"date": s["date"], "open_postings": s["open_postings"], "posted_last_24h": s["posted_last_24h"],
                 "posted_last_7d": s["posted_last_7d"]})
    with open(hist, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["date", "open_postings", "posted_last_24h", "posted_last_7d"])
        w.writeheader()
        w.writerows(sorted(rows, key=lambda r: r["date"]))
    total = s["open_postings"] or 1
    trend = "\n".join(f"| {r['date']} | {int(r['open_postings']):,} | {int(r['posted_last_24h']):,} |"
                      for r in sorted(rows, key=lambda r: r["date"])[-14:])
    readme = f"""# Internship market, daily 🤖

> **This repo is updated automatically by a script, once a day.** The commits are made by a bot, not
> written by hand. They're labeled `🤖 bot:` and come from `snapshot.py` in this repo.

A daily, anonymized count of **U.S. Summer 2027 intern and co-op postings** collected by a personal
job-search tool from GitHub internship lists and public ATS job boards (Greenhouse, Lever, Ashby,
Workable, SmartRecruiters and others). It contains **counts only**: no company names, job titles, links or
personal data. The pool is filtered to U.S. locations and tech roles, so it's a sample, not a census.
Fields are guessed from job-title keywords.

## Latest: {s['date']}

**{s['open_postings']:,}** open postings · **{s['posted_last_24h']:,}** posted in the last 24 hours · **{s['posted_last_7d']:,}** in the last 7 days

### By field
{table(s['by_field'], total, 'Field')}

### Top 15 locations
A posting that lists several states counts once in each.

{table(s['by_state'], total, 'State', 15)}

### By source
{table(s['by_source'], total, 'Source')}

## Last 14 days
| Date | Open postings | Posted in last 24h |
| --- | ---: | ---: |
{trend}

Full history: [`history.csv`](history.csv) · daily files: [`data/`](data/)
"""
    with open(os.path.join(ROOT, "README.md"), "w") as f:
        f.write(readme)


if __name__ == "__main__":
    s = snapshot()
    if "--dry-run" in sys.argv:
        print(json.dumps(s, indent=2))
    else:
        write(s)
        print(f"Wrote snapshot for {s['date']}: {s['open_postings']} open postings")
