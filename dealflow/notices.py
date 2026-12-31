"""New closing and layoff notices from about 40 states at once, from Big Local News at Stanford (Apache-2.0).

warn-transformer publishes every state's official list as one clean file. It names the employer, never its email,
and it can lag a state's own page by a few days. Rows are leads to look up, not facts to put in plants.csv unread.
"""
import csv
import datetime as dt
import html
import io
import json
import re
import urllib.request

from . import names

FEED = "https://raw.githubusercontent.com/biglocalnews/warn-github-flow/transformer/data/warn-transformer/processed/integrated.csv"
# The feed's Michigan rows stop in 2025, so the state's own list is read as well. Address from warn-scraper (Apache-2.0).
MICHIGAN = ("https://www.michigan.gov/leo/sxa/search/results/?s=%7B8E97AB1D-D2D4-47F8-8CC4-3F1039C8854F%7D&itemid=%7BBE81F7C2-36A8-4FDE-853C-B05B6E090055%7D"
            "&sig=&autoFireSearch=true&v=%7B1FFFCC21-5151-4A2B-ABFC-F7FE4E5C9783%7D&p=300&o=Created%20Date%20sort%2CDescending")
MAX_BYTES = 80 * 1024 * 1024
MAKER = re.compile(r"manufactur|\bmfg\b|foods?\b|packag|plastic|steel|metal|foundry|casting|forg(?:e|ing)|machin|\btool|paper|mills?\b|textile|"
                   r"furniture|wood|lumber|cabinet|print|industr|automotive|\bparts\b|chemical|glass|rubber|electric|semiconductor|bak(?:ery|ing)|"
                   r"beverage|brew|bottling|dairy|meats?\b|poultry|pharma|fabricat|mold|components?\b|equipment|battery|aerospace|cement|pipe|wire|container", re.I)
OTHER = re.compile(r"hotel|resort|\binns?\b|restaurant|\bcafe|\bgrill|hospital|health|medical center|clinic|hospice|nursing|school|universit|college|"
                   r"\bbanks?\b|airlines?\b|airport|casino|theat(?:er|re)|staffing|security|child ?care|church|insurance|realty|stores?\b|"
                   r"supermarket|pharmacy|catering|fitness|software|consulting|janitorial|\bcity of\b|\bcounty\b|foundation|entertainment|recovery cent|mortgage|roofing|crowd management|logistics", re.I)
MEDICAL = re.compile(r"hospital|medical ?cent|surg(?:ery|ical|icenter)|imaging|radiology|\bmri\b|clinic(?!al)|dialysis|endoscopy|cardiology|oncology|cancer cent|orthop|health ?(?:system|cent|care)|birth(?:ing)? cent|laborator", re.I)
NO_DEVICES = re.compile(r"home ?(?:health|care)|hospice|insurance|staffing|billing|recovery|behavioral|food|catering|laundry|software|animal|veterinar|\btree\b", re.I)


def download(url=FEED, timeout=90):
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "dealflow"}), timeout=timeout) as r:
        body = r.read(MAX_BYTES + 1)
    if len(body) > MAX_BYTES:
        raise ValueError("the notice file is too large")
    return body.decode("utf-8", errors="replace")


def _day(text):
    try:
        return dt.date.fromisoformat((text or "")[:10])
    except ValueError:
        return None


def also_called(company):
    """The name as written, plus any trade name in it: "Jobbers Meat (Randall Foods) LLC", "Miro Inc dba Realtime"."""
    parts = re.findall(r"\(([^)]{4,})\)", company) + re.split(r"\s+/\s+|\bd/?b/?a\b", re.sub(r"\(.*?\)", " ", company), flags=re.I)
    return [company] + [p.strip(" ,.-") for p in parts if len(p.strip(" ,.-")) > 3]


def same_town(row, plants):
    """Plants on file in the town of this notice. A plant is often listed under its parent's or brand's name (New Dairy, Borden)."""
    text = f" {re.sub(r'[^a-z]+', ' ', row['location'].lower())} "
    towns = lambda p: [re.sub(r"[^a-z]+", " ", t.lower()).strip() for t in re.split(r" and |/|\(", p["city"])]
    return sorted({p["company"] for p in plants if p["state"] == row["state"] and any(t and f" {t} " in text for t in towns(p))})


def another_plant(row, known, plants):
    """Towns on file for a known company when this notice is about a different one: a new lead, and one email can cover both. In the same state it can still be the same plant under a county or mailing town, so a person checks. Empty if it's the same plant or no plant of ours."""
    ours = [p for p in plants if p["company"] in known]
    if len({p["company"] for p in ours}) < len(known) or not row["location"].strip() or any(p["state"] == row["state"] for p in ours) and not re.search(r"[a-z]", row["location"], re.I):
        return []
    here = same_town(row, ours) or any(p["state"] == row["state"] and re.search(r"\bcounty\b", row["location"], re.I) for p in ours)
    return [] if here else sorted({f"{p['company']}, {p['city']}, {p['state']}" for p in ours})


def new(text, since, today, least_jobs=0, medical=False):
    """(rows first published since that day and worth a look, how many were left out as clearly something else, newest publication day)."""
    reader = csv.DictReader(io.StringIO(text))
    missing = {"first_inserted_date", "notice_date", "effective_date", "postal_code", "company", "location", "jobs", "is_closure", "is_superseded"} - set(reader.fieldnames or [])
    if missing:
        raise ValueError(f"the notice file changed: no {sorted(missing)}")
    rows, skipped, newest = {}, 0, None
    for r in reader:
        seen = _day(r["first_inserted_date"])
        if seen and (newest is None or seen > newest):
            newest = seen
        if not seen or seen < since or r["is_superseded"] == "True" or not r["company"].strip():
            continue
        notice, ends = _day(r["notice_date"]), _day(r["effective_date"])
        # Old lists are sometimes loaded late. Without a recent date the machines are probably gone.
        if max(notice or dt.date.min, ends or dt.date.min) < today - dt.timedelta(days=90) and (notice or ends):
            continue
        company = " ".join(r["company"].split())
        maker = bool(MAKER.search(company))
        if not wanted(company, medical):
            skipped += 1
            continue
        jobs = int(r["jobs"]) if r["jobs"].isdigit() else None
        if jobs is not None and jobs < least_jobs:
            continue
        row = {"company": company, "location": " ".join(r["location"].split()), "state": r["postal_code"], "jobs": jobs,
               "notice": r["notice_date"], "ends": r["effective_date"], "closure": r["is_closure"] == "True", "maker": maker,
               **({"temporary": True} if r.get("is_temporary") == "True" else {}), **({"state_says": "not a closure"} if r["is_closure"] == "False" else {})}
        rows[(names.plain(company), row["state"], row["location"].lower())] = row
    if newest is None:
        raise ValueError("the notice file came back empty")
    return best_first(rows.values()), skipped, newest


def best_first(rows):
    return sorted(rows, key=lambda r: (bool(r.get("temporary") or r.get("state_says")), not r["maker"], not r["closure"], -(r["jobs"] or 0), r["company"]))


def michigan(text, today, least_jobs=0, medical=False):
    """Michigan's list, in the same form. It gives no notice date, so rows whose jobs end from a month ago onward count as current."""
    rows = []
    for r in json.loads(text)["Results"]:
        name = re.search(r"<h\d[^>]*>(.*?)</h\d>", r["Html"], re.S)
        clean = lambda x: " ".join(html.unescape(re.sub(r"<[^>]+>", " ", x)).split())
        facts = {}
        for label, value in re.findall(r"<strong>(.*?)</strong>(.*?)(?=</li>|<br|</p>|<strong>|$)", r["Html"], re.S):
            facts[clean(label).rstrip(": ").lower()] = clean(value).lstrip(": ")
        get = lambda *keys: next((v for k in keys for name_, v in facts.items() if k in name_ and v), "")
        days = [dt.date(int(y), int(m), int(d)) for m, d, y in re.findall(r"\b(1[0-2]|0?[1-9])/([12]\d|3[01]|0?[1-9])/(20\d\d)\b", get("closure date") + " " + get("layoff date", "commencing")) if int(d) <= 28 or _real(y, m, d)]
        if not name or not days or max(days) < today - dt.timedelta(days=30):
            continue
        company, jobs = clean(name[1]), re.search(r"\d+", get("number of jobs", "jobs").replace(",", ""))
        if not company or not wanted(company, medical) or jobs and int(jobs[0]) < least_jobs:
            continue
        action = get("type of company action")
        rows.append({"company": company, "location": get("site address", "city", "cities", "count"), "state": "MI", "jobs": int(jobs[0]) if jobs else None, "notice": "",
                     "ends": str(max(days)), "closure": "clos" in action.lower(), "maker": bool(MAKER.search(company))})
    return rows


def _real(y, m, d):
    try:
        return bool(dt.date(int(y), int(m), int(d)))
    except ValueError:
        return False


def wanted(company, medical):
    if medical:
        return bool(MEDICAL.search(company)) and not NO_DEVICES.search(company)
    return bool(MAKER.search(company)) or not OTHER.search(company)
