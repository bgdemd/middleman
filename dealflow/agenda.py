"""Dates coming up in open deals, like the task list in HubSpot or Pipedrive. Only dates someone stated or a rule here sets."""
import datetime as dt

from .answers import CLOSED
from .data import day
from .money import credit_until, ledger
from .queue import STATUS_DAYS


def coming(state, plants, today, days=14):
    """[(day, what happens)] from today on, soonest first."""
    closing = {p["id"]: p["closing_date"] for p in plants}
    out = []
    for key, s in state.items():
        item, status = s.get("item") or {}, s.get("status")
        title = item.get("title", key)
        if status == "replied" and (d := day(s.get("later_until"))):
            out.append((d, f"{title} asked to be written to again"))
        if status in ("sent", "replied") and (d := day(s.get("away_until"))):
            out.append((d, f"{title} is back in the office"))
        if item.get("kind", "").startswith("plant") and not key.startswith(("names-", "ref-")) and status in ("replied", "agreed") and not CLOSED & set(s.get("topics") or []):
            if d := day(s.get("out_by")):
                out.append((d, f"{title}: the machines must be out"))
            if ends := [closing[p] for p in item.get("plants", []) if closing.get(p)]:
                out.append((min(ends), f"{title} closes, and the deal is still open"))
    for r in ledger(state, today):
        s = state[r["id"]]
        if r["stage"] == "owed":
            out.append((r["due"], f"Fee due from {r['title']}" + (f": ${r['fee']:,.2f}" if r["fee"] else "")))
        if r["stage"] == "open" and (sent := day(s.get("sent_on"))):
            until, _ = credit_until(s["sent_on"], (state.get("terms-" + r["payer"]) or {}).get("terms"))
            out.append((until, f"Your credit ends: {r['title']}"))
            out += [(sent + dt.timedelta(days=n), f"Ask the buyer how it went: {r['title']}") for n in STATUS_DAYS]
    return sorted((d, what) for d, what in out if today <= d <= today + dt.timedelta(days=days))
