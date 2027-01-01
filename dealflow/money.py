"""Fees owed, when they are due and what each buyer has paid, like the forecast in a CRM or a commission tracker.

Reads three fields of a credited introduction's state row (`lead-...`): `fee` in dollars, `sold_on` and, once paid, status `won`.
No chance of winning is made up: open introductions are counted, never turned into expected dollars.
"""
import datetime as dt
import re

from .data import day

DEFAULT_DAYS = 30  # our own agreement's term, used when the buyer stated none
REMIND_AFTER = (3, 14, 30)  # days past due
PAY_DAYS = re.compile(r"\b(?:within|net|in)[ -]?(\d{1,3})\b(?: ?(?:calendar |business )?days)?", re.I)


def pay_days(terms):
    """Days the buyer said it takes to pay, from its own words, or None."""
    m = PAY_DAYS.search(terms or "")
    return int(m[1]) if m and 0 < int(m[1]) <= 180 else None


CREDIT = re.compile(r"\b(?:credit\w*|regist\w*|valid|protect\w*|good|honou?r\w*|expires?|yours)\b[^.\n]{0,40}?\b(?:for|after|within) (\d{1,3})[ -]?(day|month|year)s?\b", re.I)


def credit_until(sent_on, terms):
    """(day the lead stops being credited to the finder, did the buyer say so). Our own agreement's 12 months if the buyer stated nothing."""
    start = day(sent_on)
    if not start:
        return None, False
    m = CREDIT.search(terms or "")
    days = int(m[1]) * {"day": 1, "month": 30, "year": 365}[m[2].lower()] if m else 365
    return start + dt.timedelta(days=days), bool(m)


def amount(value):
    try:
        n = float(re.sub(r"[$,\s]", "", str(value or 0)))
    except ValueError:
        return 0.0
    return n if 0 < n < 1e9 else 0.0


def ledger(state, today):
    """One row for each introduction a buyer credited."""
    rows = []
    for key, s in state.items():
        if not key.startswith("lead-") or s.get("status") not in ("agreed", "won"):
            continue
        item = s.get("item") or {}
        payer = item.get("payer", "")
        fee, sold = amount(s.get("fee")), day(s.get("sold_on"))
        stated = pay_days((state.get("terms-" + payer) or {}).get("terms"))
        due = sold + dt.timedelta(days=stated or DEFAULT_DAYS) if sold else None
        stage = "paid" if s["status"] == "won" else "needs a date" if not sold and (s.get("sold_on") or fee) else "open" if not sold else "overdue" if due < today else "owed"
        if stage == "open" and "passed" in {s.get("outcome"), *(v.get("outcome") for k, v in state.items() if k.startswith(("status-", "credit-")) and k.endswith("-" + key))}:
            stage = "passed"
        rows.append({"id": key, "title": item.get("title", key), "payer": payer, "fee": fee, "due": due, "stated": stated is not None, "stage": stage})
    return rows


def reminder(row, today):
    """Which overdue reminder is due now: 0 for none, else 1 to 3."""
    return sum((today - row["due"]).days >= d for d in REMIND_AFTER) if row["stage"] == "overdue" else 0


def summary(state, today):
    rows = ledger(state, today)
    if not rows:
        return "No introduction has been credited yet, so no fee is owed."
    out = []
    for stage, label in (("overdue", "Overdue"), ("owed", "Owed, not due yet"), ("needs a date", "Sold, but the sale date is missing or unreadable"), ("paid", "Paid"), ("open", "Introduced, no sale reported"), ("passed", "The buyer passed")):
        some = [r for r in rows if r["stage"] == stage]
        if not some:
            continue
        total = sum(r["fee"] for r in some)
        out.append(f"{label}: {len(some)}" + (f", ${total:,.2f}" if total else ""))
        for r in sorted(some, key=lambda r: (r["due"] or dt.date.max, r["id"])):
            note = "" if stage in ("open", "paid", "needs a date", "passed") else f", due {r['due']}" + ("" if r["stated"] else f" (assumes {DEFAULT_DAYS} days, the buyer stated none)")
            out.append(f"  {r['title']}: {'$%s' % format(r['fee'], ',.2f') if r['fee'] else 'no sale yet' if stage in ('open', 'passed') else 'amount not entered'}{note}")
    out.append("By buyer:")
    for payer in sorted({r["payer"] for r in rows}):
        mine = [r for r in rows if r["payer"] == payer]
        count = lambda *stages: sum(r["stage"] in stages for r in mine)
        out.append(f"  {payer or 'unknown'}: {len(mine)} credited, {count('owed', 'overdue', 'paid', 'needs a date')} bought, {count('paid')} paid, {count('overdue')} overdue")
        out += [f"    {x}" for x in record(state, payer)]
    return "\n".join(out)


def passes(state, payer):
    """[(machinery, their reason)] for the leads this buyer passed on. Losing one to another buyer says nothing about what it wants."""
    return [(set(s["item"].get("machinery") or []), s["outcome_words"]) for s in state.values()
            if (s.get("item") or {}).get("payer") == payer and s.get("outcome") == "passed" and s.get("outcome_words")
            and not re.search(r"\b(?:went|going|gone) with\b|\bsold (?:it )?(?:to|elsewhere)\b", s["outcome_words"], re.I)]


def record(state, payer):
    """How fast a buyer answers, and what it said about leads it passed on, in its own words."""
    mine = {k: s for k, s in state.items() if (s.get("item") or {}).get("payer") == payer}
    waits = sorted((b - a).days for s in mine.values() if (a := day(s.get("sent_on"))) and (b := day(s.get("replied_on"))) and b >= a)
    out = [f"answers in about {waits[len(waits) // 2]} days ({len(waits)} answers)"] if waits else []
    return out + [f"passed on {(s['item'].get('companies') or ['a lead'])[0]}: {s['outcome_words']}" for k, s in sorted(mine.items()) if s.get("outcome") == "passed" and s.get("outcome_words")]
