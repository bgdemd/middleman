"""Records that look like the same company twice, and which sources of leads are worth reading, like a CRM's data tools."""
import datetime as dt
import re
from collections import defaultdict

from .data import day, usable_email
from .names import maybe, same


def duplicates(plants, shared=()):
    """[(id, id, why)] for a person or the daily job to check. Several sites of one company are normal, so only odd pairs are listed."""
    out = []
    for n, a in enumerate(plants):
        for b in plants[n + 1:]:
            place = (a["city"].lower(), a["state"]) == (b["city"].lower(), b["state"])
            alike = same(a["company"], b["company"])
            mail = [(x["email"] or "").lower().split("@")[-1] for x in (a, b)]
            if place and (alike or maybe(a["company"], [b["company"]])):
                out.append((a["id"], b["id"], "same place, and nearly the same name"))
            elif place and a["source_url"] == b["source_url"] and a["employees"] and a["employees"] == b["employees"]:
                out.append((a["id"], b["id"], "same place, source and number of jobs"))
            elif not alike and mail[0] and mail[0] == mail[1] and mail[0] not in shared:
                out.append((a["id"], b["id"], f"different names but one email domain, {mail[0]}, so probably one owner"))
    return out


def breakdown(plants, state, group):
    """{group: counts} from leads found to sellers who agreed. `group` turns a plant into its label."""
    out = defaultdict(lambda: dict.fromkeys(("leads", "reachable", "on hold", "written to", "answered", "agreed"), 0))
    reached = defaultdict(set)
    for s in state.values():
        item = s.get("item") or {}
        if item.get("kind") in ("plant_email", "plant_form") and s.get("sent_on"):
            for p in item.get("plants", []):
                reached[p].add(s["status"])
    for p in plants:
        r, statuses = out[group(p)], reached[p["id"]]
        r["leads"] += 1
        r["reachable"] += bool(usable_email(p) or p.get("form_url"))
        r["on hold"] += bool(p.get("hold"))
        r["written to"] += bool(statuses)
        r["answered"] += bool(statuses & {"replied", "agreed", "won", "opted_out"})
        r["agreed"] += bool(statuses & {"agreed", "won"})
    return dict(sorted(out.items(), key=lambda x: (-x[1]["agreed"], -x[1]["answered"], -x[1]["reachable"], x[0])))


TAKEN = re.compile(r"auction|liquidat|(?:already|being|dealer)[^.]{0,25}\b(?:sold|selling)\b", re.I)


def timing(plants, today):
    """[(how long until it closes, plants, how many another firm already had)]. Shows how early a first email has to be."""
    steps = [("closed already", -10**6, -1), ("closes within 30 days", 0, 30), ("closes in 31 to 120 days", 31, 120), ("closes later than that", 121, 10**6)]
    out = []
    for name, low, high in steps:
        some = [p for p in plants if p["closing_date"] and low <= (p["closing_date"] - today).days <= high]
        if some:
            out.append((name, len(some), sum(bool(TAKEN.search(p.get("hold") or "")) for p in some)))
    return out


FINAL = re.compile(r"auction|sold\b(?! as)|\bselling its|mov(?:es?|ed|ing)\b|demolish|not closing", re.I)
AGAIN = re.compile(r"\b(?:again|until|after|on)\b[^.;]{0,25}?\b(january|february|march|april|may|june|july|august|september|october|november|december)\b", re.I)
REVIEW_DAYS = 21


def holds_to_review(plants, today):
    """[(plant, why now)] for holds that were only "not yet". A hold is never lifted here: someone looks and edits plants.csv."""
    months = "january february march april may june july august september october november december".split()
    out = []
    for p in plants:
        hold, read = p.get("hold") or "", day(p.get("checked_at"))
        if not hold or FINAL.search(hold) or not read:
            continue
        due = read + dt.timedelta(days=REVIEW_DAYS)
        if m := AGAIN.search(hold):
            month = months.index(m[1].lower()) + 1
            year = read.year + (month < read.month)
            due = max(read + dt.timedelta(days=1), dt.date(year + month // 12, month % 12 + 1, 1) if "after" in m[0].lower() else dt.date(year, month, 1))
        if due <= today:
            out.append((p, f"read on {read}: {hold}"))
    return out


REASONS = (  # the first that fits
    ("an auctioneer or liquidator already has it", r"auction|liquidat"),
    ("the machines are already sold", r"already (?:been )?sold|sold (?:it|them|everything|the)|nothing (?:is )?(?:left|for sale)"),
    ("the machines are moving or staying", r"(?:moving|moved|transferr\w*|relocat\w*|going) to|keeping|stay(?:ing)? (?:in place|here)|not (?:for sale|selling)"),
    ("it's already handled", r"already (?:\w+ ){0,3}(?:handled|arranged|taken care|contracted|working|engaged)|have (?:a|someone)"),
    ("they pay no finder's fee", r"(?:don't|do not|never|no) (?:\w+ ){0,2}(?:pay|offer|fee|commission|finder|referral)"),
    ("the machines are too old or don't fit", r"too (?:old|small|big|far)|not a (?:good )?fit|don't buy|not what we"),
    ("the price didn't work", r"price|too (?:high|expensive)|couldn't agree|could not agree"),
)


def losses(state):
    """{reason: [companies]} for every no, most common first. Knowing why shows what to change: reach them earlier, or offer something else."""
    out = defaultdict(list)
    for key, s in state.items():
        lost = s.get("status") == "opted_out" or s.get("outcome") == "passed" or "handled" in (s.get("topics") or []) or "no fee" in (s.get("topics") or [])
        if not lost or not s.get("item"):
            continue
        text = " ".join(str(s.get(f) or "") for f in ("said", "outcome_words")).replace("\u2019", "'")
        why = next((name for name, pattern in REASONS if re.search(pattern, text, re.I)), "no reason given" if len(text.split()) < 8 else "another reason")
        out[why].append((s["item"].get("companies") or [key])[0])
    return dict(sorted(out.items(), key=lambda x: (-len(x[1]), x[0])))


def funnel(state):
    """[(who, [(stage, how many got that far)])] for sellers and for buyers, each stage a part of the one before."""
    good = ("replied", "agreed", "won", "opted_out")
    sellers = {k: s for k, s in state.items() if (s.get("item") or {}).get("kind") in ("plant_email", "plant_form") and s.get("sent_on") and not k.startswith(("names-", "ref-"))}
    agreed = {k for k, s in sellers.items() if s["status"] in ("agreed", "won")}
    leads = [s for k, s in state.items() if k.startswith("lead-") and s.get("sent_on") and s.get("status") not in ("ready", "skipped") and (s.get("item") or {}).get("parent") in agreed]
    parents = lambda rows: len({s["item"]["parent"] for s in rows})
    buyers = [s for k, s in state.items() if k.startswith("terms-") and s.get("sent_on")]
    return [(who, steps) for who, steps in (
        ("Sellers", [("written to", len(sellers)), ("answered", sum(s["status"] in good for s in sellers.values())), ("agreed", len(agreed)), ("introduced", parents(leads)),
                     ("sold", parents(s for s in leads if s.get("sold_on") or s["status"] == "won")), ("fee paid", parents(s for s in leads if s["status"] == "won"))]),
        ("Buyers", [("asked", len(buyers)), ("answered", sum(s["status"] in good for s in buyers)), ("agreed terms", sum(s["status"] in ("agreed", "won") for s in buyers))])) if steps[0][1]]


def funnel_text(state):
    out = []
    for who, steps in funnel(state):
        parts, last = [], None
        for stage, n in steps:
            parts.append(f"{n} {stage}" + (f" ({n * 100 // last}%)" if last else ""))
            last = n
            if not n:
                break  # nothing after this can have happened
        out.append(f"  {who}: {', '.join(parts)}")
    return "\n".join(out)


def size(plant):
    n = plant["employees"]
    return "size unknown" if not n else "250 or more jobs" if n >= 250 else "100 to 249 jobs" if n >= 100 else "under 100 jobs"
