"""Other middleman lanes. Each prepares finished drafts in data/lanes/<lane>.json; the same safety rules apply to all.

See docs/LANES.md for the format.
"""
import datetime as dt
import json
from pathlib import Path

from . import drafts, medical
from .data import EMAIL, PRESS, slug

KINDS = {"email": "lane_email", "form": "lane_form"}  # nothing here may ask for a phone call
FIRST = {"Medical equipment", "Real estate wholesaling", "Company records", "Companies for investors"}  # with factory machinery, the kinds of deal the person wants first
NEEDED = ("key", "channel", "role", "title", "company", "subject", "body", "source", "why", "score", "payout")


def load_lanes(folder, today=None):
    """Return (items, problems). A bad item is reported and skipped."""
    items, problems, seen = [], [], set()
    for path in sorted(Path(folder).glob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            lane, name, drafts_ = slug(data["lane"]), data["name"], data["items"]
            if not isinstance(name, str) or not name.strip() or not isinstance(drafts_, list):
                raise ValueError("name must be text and items a list")
        except (ValueError, KeyError, TypeError) as e:
            problems.append(f"{path.name}: {type(e).__name__} {e}")
            continue
        if name == medical.LANE:  # the closing sites come from their own table, one email for each buyer
            sites, bad = medical.load_sites(Path(folder).parent / "medical_sites.csv")
            try:
                more, worse = medical.sheets(drafts_, sites, today or dt.date.today())
            except (KeyError, TypeError) as e:
                more, worse = [], [f"{path.name}: closing sites not added, {type(e).__name__} {e}"]
            drafts_, problems = drafts_ + more, problems + bad + worse
        keys = {d["key"] for d in drafts_ if isinstance(d, dict) and isinstance(d.get("key"), str)}
        for n, d in enumerate(drafts_, 1):
            try:
                item = _item(lane, name, d)
                if d.get("after"):  # stays locked until that item is marked agreed
                    if d["after"] not in keys - {d["key"]}:
                        raise ValueError(f"after must be another key in this file, not {d['after']!r}")
                    item["after"] = f"{lane}-{slug(d['after'])}"
                if item["id"] in seen:
                    raise ValueError(f"duplicate key {d['key']}")
                seen.add(item["id"])
                items.append(item)
            except (ValueError, KeyError, TypeError, AttributeError) as e:
                problems.append(f"{path.name} item {n}: {e}")
    return items, problems


def _item(lane, name, d):
    missing = [k for k in NEEDED if d.get(k) in (None, "", [])]
    if missing:
        raise ValueError(f"missing {missing}")
    kind = KINDS.get(d["channel"])
    if not kind:
        raise ValueError(f"channel must be one of {sorted(KINDS)}")
    if d["role"] not in ("payer", "source"):
        raise ValueError("role must be payer or source")
    to, phone = d.get("to") or "", d.get("phone") or ""
    texts = (to, phone, d["key"], d["title"], d["company"], d["subject"], d["body"], d["source"], d.get("topic") or "", d["payout"], d.get("hold") or "")
    if not all(isinstance(t, str) for t in texts):
        raise ValueError("key, title, company, to, phone, subject, body, source, topic, payout and hold must be text")
    if kind == "lane_email" and (not EMAIL.match(to) or PRESS.search(to.split("@")[0])):
        raise ValueError(f"bad or press-only email {to!r}")
    if not d["source"].startswith("https://"):
        raise ValueError("source must be an https link")
    if not isinstance(d["why"], list) or not 0 <= d["score"] <= 100:
        raise ValueError("why must be a list and score 0 to 100")
    issues = drafts.problems(kind, d["subject"], d["body"])
    if issues:
        raise ValueError("; ".join(issues))
    return {"id": f"{lane}-{slug(d['key'])}", "kind": kind, "lane": name, "role": d["role"], "title": d["title"], "to": to, "phone": phone,
            "score": d["score"] + (100 if d.get("urgent") is True or name in FIRST else 0), "why": [str(w) for w in d["why"]], "subject": d["subject"], "body": d["body"], "source": d["source"],
            "topic": d.get("topic") or "", "plants": [], "companies": [d["company"]], "payer": "", "parent": "",
            "payout": d["payout"], "low": d.get("low") is True, **({"hold": d["hold"]} if d.get("hold") else {}),
            **({"seen_on": str(dt.date.fromisoformat(d["seen_on"]))} if d.get("seen_on") else {})}
