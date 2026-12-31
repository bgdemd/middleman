"""Warnings on open deals, like Gong's deal monitor: what is stuck, and the one thing that would move it."""
import datetime as dt

from .answers import CLOSED, fee_gaps, missing
from .data import day
from .money import credit_until

UNANSWERED, STALLED, CLOSING_SOON, ONE_BUYER, CREDIT_ENDS = 2, 14, 21, 14, 45


def _since(s, today, *fields):
    days = [d for f in fields if (d := day(s.get(f)))]
    return (today - max(days)).days if days else None


def introductions(state, seller_key):
    """Introduction rows for one seller. Registering a lead without naming the company is not an introduction yet."""
    return {k: s for k, s in state.items() if k.startswith("lead-") and k.endswith("-" + seller_key) and s.get("status") not in ("skipped", "ready")}


def warnings(state, plants, today):
    """[(title, [warnings])] for every open deal that has one, most warnings first."""
    closing = {p["id"]: p["closing_date"] for p in plants}
    terms = [s for k, s in state.items() if k.startswith("terms-") and s.get("status") == "agreed"]
    out = []
    for key, s in state.items():
        item, status = s.get("item") or {}, s.get("status")
        if key.startswith("names-"):
            if status == "sent" and (_since(s, today, "sent_on") or 0) >= UNANSWERED + 1:
                out.append((item.get("title", key), ["The seller hasn't said yes to the buyers yet, so no introduction can go out. Write to them in the same thread"]))
            if status != "replied":
                continue
        if status not in ("replied", "agreed") or not item or status == "agreed" and key.startswith(("status-", "overdue-", "credit-", "asked-", "claim-")):
            continue
        found = []
        quiet = _since(s, today, "moved_on", "answered_on", "sent_on")
        if day(s.get("later_until")) and day(s["later_until"]) > today:
            continue  # they asked for time
        if s.get("answered_on") and CLOSED & set(s.get("topics") or []):
            continue  # finished, or with a colleague who will answer
        if status == "replied" and not s.get("answered_on") and s.get("papers") and (quiet or 0) >= 1:
            found.append(f"They asked for {' and '.join(s['papers'])} {quiet} day{'s' if quiet != 1 else ''} ago. Nothing moves until it is sent")
        elif status == "replied" and not s.get("answered_on") and (quiet or 0) >= UNANSWERED:
            found.append(f"They wrote {quiet} days ago and nobody has answered. " + ("The prepared answer is on Finder desk." if s.get("answer") else "It needs an answer written by hand."))
        elif quiet is not None and quiet >= STALLED and not (key.startswith("lead-") or key.startswith("terms-") and status == "agreed"):
            found.append(f"Nothing has happened for {quiet} days")
        if item.get("kind", "").startswith("plant") and status == "agreed":
            intros = introductions(state, key)
            if not intros:
                found.append("The seller said yes but no buyer has been introduced. " + ("No buyer has confirmed terms yet." if not terms else "The buyers must be named to the seller first. Look for that email on Finder desk, or for their answer to it."))
                if gaps := missing(s.get("equipment", ""), s.get("contact", ""), s.get("said", "")):
                    found.append("Still missing from the seller: " + ", ".join(gaps))
                if day(s.get("out_by")) and 0 <= (day(s["out_by"]) - today).days <= CLOSING_SOON:
                    found.append(f"The machines must be out in {(day(s['out_by']) - today).days} days")
                ends = [closing[p] for p in item.get("plants", []) if closing.get(p)]
                if ends and 0 <= (min(ends) - today).days <= CLOSING_SOON:
                    found.append(f"The plant closes in {(min(ends) - today).days} days")
            elif len(intros) == 1 and (_since(next(iter(intros.values())), today, "sent_on") or 0) >= ONE_BUYER and next(iter(intros.values()))["status"] != "won":
                found.append("Only one buyer has seen this deal")
        if key.startswith("lead-") and status == "agreed" and not s.get("sold_on") and not (state.get("terms-" + item.get("payer", "")) or {}).get("terms"):
            found.append("The buyer's fee terms aren't on file in their own words. Find them in the email thread before a sale closes")
        if key.startswith("lead-") and not s.get("sold_on"):
            for v in state.values():
                if v.get("sold_to") and v["sold_to"] == item.get("payer") and (v.get("item") or {}).get("parent") == item.get("parent"):
                    found.append(f"The seller says it sold to them: \"{v.get('sold_words', '')}\". Ask the buyer for the date and your fee")
                    break
        if key.startswith("terms-") and status == "agreed" and s.get("terms") and not s.get("answered_on"):
            if gaps := fee_gaps(s["terms"] + "\n" + "\n".join(x.get("said", "") for x in s.get("log") or [])):
                found.append("You accepted this buyer's terms, but it never stated " + ", ".join(gaps) + ". Ask before the first introduction")
        if key.startswith("lead-") and status == "agreed" and not s.get("sold_on") and s.get("outcome") != "passed":
            until, stated = credit_until(s.get("sent_on"), (state.get("terms-" + item.get("payer", "")) or {}).get("terms"))
            if until and (until - today).days <= CREDIT_ENDS:
                source = "by the buyer's own terms" if stated else "if your agreement says 12 months, the usual draft"
                found.append(f"Your credit for this lead {'ran out' if until < today else 'runs out'} on {until}, {source}. Ask the buyer where it stands")
        if found:
            out.append((item.get("title", key), found))
    return sorted(out, key=lambda x: (-len(x[1]), x[0]))
