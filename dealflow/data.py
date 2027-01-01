"""Load and validate the lead files. Bad rows are reported, never silently used."""
import csv
import datetime as dt
import hashlib
import json
import re
from pathlib import Path

CATEGORIES = {"machine_tools", "fabrication", "plastics", "packaging", "food", "printing",
              "electrical", "textile", "woodworking", "warehouse", "whole_plant", "general"}
EMAIL = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)+$")
# Press inboxes are for journalists; pitching them is misuse and never reaches an asset manager.
# Website, legal, privacy and job inboxes never reach one either.
PRESS = re.compile(r"^(media|press|news|pr)\b|media\.|hotline|communications|web-?(support|master)|^(privacy|legal|abuse|careers|jobs|recruiting|unsubscribe|no-?reply)\b", re.I)

# Reads like a press inbox, but the company's contact page gives it for general or corporate inquiries.
NOT_PRESS = {"corporate.communications@edgewell.com"}


def day(value):
    """A date typed by hand or written by the page, or None if it can't be read. One typo must not stop a run."""
    try:
        return dt.date.fromisoformat(str(value or "").strip())
    except ValueError:
        return None


def slug(*parts):
    text = "-".join(p for p in parts if p)
    base = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    if len(base) <= 60:
        return base
    return base[:51].rstrip("-") + "-" + hashlib.sha1(base.encode()).hexdigest()[:8]


def parse_date(value):
    return dt.date.fromisoformat(value) if value else None


def _rows(path, required):
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        missing = set(required) - set(reader.fieldnames or [])
        if missing:
            raise ValueError(f"{path}: missing columns {sorted(missing)}")
        return [{k: (v or "").strip() for k, v in row.items() if k} for row in reader]


def _tags(value):
    return {t for t in value.split("|") if t}


def load(data_dir):
    """Return (plants, payers, problems)."""
    data_dir, problems = Path(data_dir), []
    plants, payers, seen = [], [], set()
    for n, r in enumerate(_rows(data_dir / "plants.csv", ["company", "city", "state", "machinery", "machinery_basis", "source_url", "event", "closing_date", "employees", "email", "phone", "verified", "product"]), 2):
        try:
            r["id"] = slug(r["company"], r["city"], r["state"])
            r["machinery"] = _tags(r["machinery"])
            r["closing_date"] = parse_date(r["closing_date"])
            if r.get("form_url") and not r["form_url"].startswith("https://"):
                raise ValueError("form_url must be an https link")
            r["sites"] = int(r.get("sites") or 1)
            r["employees"] = int(r["employees"]) if r["employees"] else None
            _check(r, r["machinery"], seen, r["company"])
            plants.append(r)
        except ValueError as e:
            problems.append(f"plants.csv line {n}: {e}")
    seen = set()
    for n, r in enumerate(_rows(data_dir / "payers.csv", ["name", "tier", "buys", "source_url", "contact_url", "email", "phone", "fee_terms_quote"]), 2):
        try:
            r["id"] = slug(r["name"])
            r["buys"] = _tags(r["buys"])
            _check(r, r["buys"], seen, r["name"])
            payers.append(r)
        except ValueError as e:
            problems.append(f"payers.csv line {n}: {e}")
    problems += same_place(plants)
    from . import wanted  # here, because it uses the modules that use this one
    for buyer, ads in wanted.by_buyer(data_dir).items():
        if hit := next((p for p in payers if p["id"] == buyer), None):
            hit["wanted"] = ads
        else:
            problems.append(f"wanted_pages.csv: no buyer called {buyer}")
    rules = json.loads((data_dir / "payer_rules.json").read_text())
    unknown = set(rules) - {p["id"] for p in payers}
    if unknown:
        problems.append(f"payer_rules.json: no such buyer {sorted(unknown)}")
    for p in payers:
        p["rules"] = rules.get(p["id"], {})
    return plants, payers, problems


def same_place(plants):
    """Two rows for one plant under different names: same town, and the same inbox or job count. One news page can cover two plants, so sharing it proves nothing."""
    out, seen = [], {}
    for p in plants:
        for f in ("email", "employees"):
            if p[f]:
                k = (p["city"], p["state"], f, str(p[f]))
                if k in seen:
                    out.append(f"plants.csv: {p['company']} looks like {seen[k]}, already listed in {p['city']}")
                    break
                seen[k] = p["company"]
    return out


def _check(r, tags, seen, name):
    if not name:
        raise ValueError("no name")
    if r["id"] in seen:
        raise ValueError(f"duplicate {r['id']}")
    if not tags or tags - CATEGORIES:
        raise ValueError(f"bad categories {sorted(tags - CATEGORIES) or '(none)'}")
    if not r["source_url"].startswith("https://") and not r["source_url"].startswith("http://"):
        raise ValueError("no source link")
    if r["email"] and not EMAIL.match(r["email"]):
        raise ValueError(f"bad email {r['email']}")
    seen.add(r["id"])


def usable_email(row):
    e = row["email"]
    return e if e and (e.lower() in NOT_PRESS or not PRESS.search(e.split("@")[0])) else ""
