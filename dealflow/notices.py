"""New closing and layoff notices from about 40 states at once, from Big Local News at Stanford (Apache-2.0).

warn-transformer publishes every state's official list as one clean file. It names the employer, never its email,
and it can lag a state's own page by a few days. Rows are leads to look up, not facts to put in plants.csv unread.
"""
import csv
import datetime as dt
import io
import re
import urllib.request

from . import names

FEED = "https://raw.githubusercontent.com/biglocalnews/warn-github-flow/transformer/data/warn-transformer/processed/integrated.csv"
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
        if (not MEDICAL.search(company) or NO_DEVICES.search(company)) if medical else OTHER.search(company) and not maker:
            skipped += 1
            continue
        jobs = int(r["jobs"]) if r["jobs"].isdigit() else None
        if jobs is not None and jobs < least_jobs:
            continue
        row = {"company": company, "location": " ".join(r["location"].split()), "state": r["postal_code"], "jobs": jobs,
               "notice": r["notice_date"], "ends": r["effective_date"], "closure": r["is_closure"] == "True", "maker": maker}
        rows[(names.plain(company), row["state"], row["location"].lower())] = row
    if newest is None:
        raise ValueError("the notice file came back empty")
    return sorted(rows.values(), key=lambda r: (not r["maker"], not r["closure"], -(r["jobs"] or 0), r["company"])), skipped, newest
