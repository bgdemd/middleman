"""Closing hospitals, surgery centers and imaging centers, and who gets each one. Why it works this way: docs/MEDICAL.md.

Rules copied from how used medical equipment is really bought and sold:
- One buyer per site. Programs pay whoever named the facility first, so a site offered to two buyers ends in a dispute.
- Say who decides. In a bankruptcy that is a trustee or the court, not the hospital's staff.
- Fresh sites first, and old ones drop off: equipment leaves a surgery center within months.
"""
import csv
import datetime as dt
from pathlib import Path

from . import drafts

LANE = "Medical equipment"
KEEP_DAYS = {"hospital": 365, "center": 180, "imaging": 120}  # our own estimate of how long there is something left to buy
MOST = 8  # sites in one email
COLUMNS = ("name", "city", "state", "kind", "closes", "facts", "decides", "source", "checked", "buyer", "batch", "hold")


def load_sites(path):
    """Return (sites, problems)."""
    sites, problems, seen = [], [], set()
    if not Path(path).exists():
        return sites, problems
    with open(path, encoding="utf-8", newline="") as f:
        for n, row in enumerate(csv.DictReader(f), 2):
            try:
                s = {k: (row[k] or "").strip() for k in COLUMNS}
                if missing := [k for k in COLUMNS if not s[k] and k not in ("closes", "hold")]:
                    raise ValueError(f"missing {missing}")
                if s["kind"] not in KEEP_DAYS:
                    raise ValueError(f"kind must be one of {sorted(KEEP_DAYS)}")
                if not s["source"].startswith("https://"):
                    raise ValueError("source must be an https link")
                s["closes"] = dt.date.fromisoformat(s["closes"]) if s["closes"] else None
                s["checked"], s["batch"] = dt.date.fromisoformat(s["checked"]), int(s["batch"])
                if (s["name"].lower(), s["city"].lower()) in seen:
                    raise ValueError(f"{s['name']} is listed twice. One site goes to one buyer")
                seen.add((s["name"].lower(), s["city"].lower()))
                sites.append(s)
            except (ValueError, KeyError, AttributeError) as e:
                problems.append(f"{Path(path).name} line {n}: {type(e).__name__} {e}")
    return sites, problems


def left_out(s, today):
    """Why this site is not offered now, or an empty string."""
    if s["hold"]:
        return s["hold"]
    if s["closes"] and (today - s["closes"]).days > KEEP_DAYS[s["kind"]]:
        return f"closed over {KEEP_DAYS[s['kind']]} days ago, so the equipment has probably gone"
    return ""


def _order(s, today):
    return s["kind"] == "center", s["closes"] is None, abs((today - s["closes"]).days) if s["closes"] else 0, s["name"]


def pick(sites, today):
    """Hospitals and imaging centers first, then those closing nearest to today."""
    return sorted((s for s in sites if not left_out(s, today)), key=lambda s: _order(s, today))[:MOST]


def _line(s):
    return f"- {s['name']}, {s['city']}, {s['state']}: {s['facts']}. {s['decides']} ({s['source']})"


def sheets(items, sites, today):
    """One lane item for each buyer and batch. It stays locked until that buyer's terms are confirmed in writing."""
    out, problems = [], []
    buyers = {i.get("key"): i for i in items if isinstance(i, dict) and i.get("role") == "payer"}
    for s in sites:
        if s["buyer"] not in buyers:
            problems.append(f"medical_sites.csv: {s['name']} names buyer {s['buyer']!r}, which is not in medical.json")
    for key, b in buyers.items():
        for batch in sorted({s["batch"] for s in sites if s["buyer"] == key}):
            ours = [s for s in sites if s["buyer"] == key and s["batch"] == batch]
            chosen = pick(ours, today)
            if not chosen:
                continue
            if more := sum(not left_out(s, today) for s in ours) - len(chosen):
                problems.append(f"{b['title']} batch {batch}: {more} more sites than fit in one email. Give them batch {batch + 1}")
            body = ("Hello,\n\nThank you for confirming your terms. These sites have publicly announced that they are closing:\n\n" + "\n".join(map(_line, chosen)) +
                    "\n\nI haven't contacted any of them, and I don't know what equipment is left, whether it is leased, or whether it is for sale.\n\n"
                    "Before you reach out, please tell me which of these are new to you, and confirm my fee for each in writing. You're welcome to say you heard about them from me." + drafts.SIGN + drafts.OPT_OUT)
            out.append({"key": (b.get("sites_key") or f"{key}-sites") + (f"-{batch}" if batch > 1 else ""), "channel": "email", "role": "source", "title": f"{b['title']}: closing sites", "company": b["company"],
                        "to": b["to"], "phone": "", "subject": "Hospitals and medical centers that are closing", "body": body, "source": chosen[0]["source"],
                        "why": [f"{len(chosen)} closings, each with a public source", "Offered to this buyer only, so nobody else can claim the same site", "Nobody at these sites has been contacted"],
                        "score": max(0, b["score"] - 1), "after": key, "seen_on": str(min(s["checked"] for s in chosen)), "topic": "closing hospitals and medical centers", "payout": b["payout"], "low": b.get("low") is True})
    return out, problems


KNOWN = ("Thanks for telling me. So we both have a clear record, could you tell me which ones, and the date you first had contact with each about its equipment? "
         "I'll drop my claim on any you were already in talks with.")
ANSWERS = [  # questions buyers of medical equipment ask. True of every lead here: public news, nobody contacted
    ("leads", r"(?:have|got) any(?:thing|\w* (?:leads?|sites?|facilit\w+))\b|what (?:do you have|leads?|sites?)\b|(?:which|what) (?:facilit|hospital|cent(?:er|re)|site)|send (?:me|us|over) (?:the |your |any )?(?:leads?|names?|details|sites?)\b|send (?:them|leads?) (?:over|along|to|my way|our way)\b|do you have (?:any|a) (?:\w+ )?(?:leads?|sites?|facilit\w+|hospitals?)\b",
     "My leads are hospitals, clinics and medical centers that have publicly announced they are closing. Once your terms are confirmed here in writing, I'll send the names that fit what you buy, with the public source for each."),
    ("background", r"\bdo you (?:currently )?(?:work|sell) (?:in|for|into|with)\b[^.\n]{0,60}\?|\bare you (?:an? )?(?:\w+ )?(?:rep|salesperson|employee|employed|dealer|broker|biomed)\b[^.\n]{0,60}\?|\byour (?:background|relationship|connection)\b",
     "I don't work in healthcare. I'm not employed or paid by any of these facilities, and I don't know anyone there personally. I'm an independent finder, and I start from public closing news."),
    ("contact there", r"(?:who(?:'s| is)|do you have|have you got|can you (?:give|send|get)|what is)\b[^.?\n]{0,40}\b(?:contact|decision[- ]maker|person in charge)\b[^.\n]{0,40}\?|\b(?:have|did) you (?:spoken|talked|speak|talk|contacted)\b[^.\n]{0,40}\?",
     "I don't have a personal contact there. Where it is public who decides on a sale, such as a bankruptcy trustee or the owner, I'll tell you that with the source."),
    ("details", r"\b(?:make|model|year|serial|photos?|pictures?|equipment list|inventory|tube|coils?|software|service (?:records?|history)|slices?|tesla)\b[^.\n]{0,60}\?|\b(?:send|need|have)\b[^.?\n]{0,25}\b(?:photos?|pictures?|equipment list|inventory list|serial numbers?|make and model)\b",
     "I only know what each site has said in public, so I can't confirm makes, models, photos or service history. The facility would have those, along with any lease and the date the equipment must be out."),
    ("known", r"already (?:know|knew|aware|in (?:touch|talks|contact)|spoke|contacted|have|working with)\b", KNOWN),
]


def answers(table):
    """The general answers for partners, with the medical ones in place of any on the same subject."""
    ours = {topic for topic, _, _ in ANSWERS}
    return ANSWERS + [row for row in table if row[0] not in ours]
