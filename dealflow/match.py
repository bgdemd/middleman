"""Score plants and pair them with buyers. Every point carries a reason a person can read."""
from .data import day, usable_email

EARLY = 30  # days before closing when auction firms and dealers start to appear
LAST_CALL = 15  # days before that in which a plant goes ahead of equals
FRESH = 60  # days since the closing notice


def score(plant, today):
    """Early beats urgent. On 2026-12-31 an auction firm or dealer already had 18 of the 78 plants on file that had closed or
    were closing within 30 days, and 1 of the 39 closing later. `sources` prints the current numbers.
    """
    pts, why = 0, []

    def add(n, reason):
        nonlocal pts
        pts += n
        why.append(f"{n:+d} {reason}")

    d = plant["closing_date"]
    if d is None:
        add(8, "closing date unknown")
    else:
        days = (d - today).days
        if days < -45:
            add(0, "closed over 45 days ago, machinery may be gone")
        elif days < 0:
            add(12, f"closed {-days} days ago, so someone may already be selling the machines")
        elif days <= EARLY:
            add(24, f"closes in {days} days" if days else "closes today")
        elif days <= 120:
            add(36, f"closes in {days} days, early enough to be first")
            if days <= EARLY + LAST_CALL:
                add(6, f"only {days - EARLY} days left to be early")
        elif days <= 270:
            add(26, f"closes in {days} days")
        else:
            add(12, f"closes in {days} days")
    noticed = day(plant.get("notice_date"))
    if noticed and 0 <= (today - noticed).days <= FRESH:
        add(8, f"announced {(today - noticed).days} days ago")
    if plant["event"] == "closure":
        add(25, "full closure")
    elif plant["event"] == "upgrade":
        add(18, "replacing equipment, and few other dealers watch for that")
    else:
        add(8, "work is moving, so machines may move too")
    n = plant["employees"]
    if n:
        add(40 if n >= 250 else 30 if n >= 100 else 15 if n >= 50 else 0, f"{n} employees, a rough sign of how much machinery there is")
    else:
        add(15, "number of jobs not published, so counted as a middling plant")
    if plant["machinery"] - {"general"}:
        add(10, "machinery type known" if plant["machinery_basis"] == "stated" else "machinery type inferred from product")
    if usable_email(plant):
        add(15, "company email published")
    elif plant.get("form_url"):
        add(5, "company web form published")
    if plant.get("signal") == "owner_run":
        add(5, "owner-run shop, so fewer dealers know")
    if plant["verified"] == "page_read":
        add(5, "source page read")
    return pts, why


def usable(payer):
    """Publishes a fee or agreed one with us, terms confirmed, and not an auction firm awaiting a legal check.

    Several states regulate soliciting for auctions or paying unlicensed people for it (NC G.S. 85B-1,
    225 ILCS 407/20-15), so auction firms stay out until payer_rules.json says "legal_ok": true.
    """
    rules = payer["rules"]
    return payer["tier"] in ("fee_published", "fee_agreed") and not rules.get("unconfirmed") and (not rules.get("auction") or bool(rules.get("legal_ok")))


def fits(plant, payer):
    """Does this buyer take this kind of machinery in this state?"""
    states = payer["rules"].get("states")
    return (not states or plant["state"] in states) and bool(plant["machinery"] & payer["buys"] or payer["buys"] & {"general", "whole_plant"})


def why_not(plant, payer):
    """The reason this buyer isn't offered this plant, or "" if it is."""
    rules, states = payer["rules"], payer["rules"].get("states")
    if payer["tier"] == "buyer_only":
        return "never contacted, by its own rules"
    if states and plant["state"] not in states:
        return f"buys only in {', '.join(states)}"
    if not fits(plant, payer):
        return "doesn't buy this kind of machinery"
    if payer["tier"] == "ask":
        return "hasn't agreed to pay a fee yet"
    if rules.get("unconfirmed"):
        return "its fee terms aren't confirmed"
    if rules.get("auction") and not rules.get("legal_ok"):
        return "runs auctions, so it waits for a legal check"
    return ""


def buyers_for(plant, payers):
    """Fee-paying buyers that fit, best first."""
    out = []
    for p in payers:
        rules = p["rules"]
        if not usable(p) or not fits(plant, p):
            continue
        exact = plant["machinery"] & p["buys"] - {"general"}
        rank = (bool(rules.get("exclusive")), not rules.get("schedule"), not exact, not rules.get("mdna"), p["name"])
        out.append((rank, p))
    return [p for _, p in sorted(out, key=lambda x: x[0])]
