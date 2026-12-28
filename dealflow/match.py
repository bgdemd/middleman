"""Score plants and pair them with buyers. Every point carries a reason a person can read."""
from .data import usable_email


def score(plant, today):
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
            add(18, f"closed {-days} days ago")
        elif days <= 120:
            add(30, f"closes in {days} days")
        elif days <= 270:
            add(18, f"closes in {days} days")
        else:
            add(6, f"closes in {days} days")
    if plant["event"] == "closure":
        add(25, "full closure")
    else:
        add(8, "work is moving, so machines may move too")
    n = plant["employees"]
    if n:
        add(15 if n >= 100 else 10 if n >= 50 else 5, f"{n} employees")
    if plant["machinery"] - {"general"}:
        add(10, "machinery type known" if plant["machinery_basis"] == "stated" else "machinery type inferred from product")
    if usable_email(plant):
        add(15, "company email published")
    elif plant["phone"]:
        add(10, "company phone published")
    if plant["verified"] == "page_read":
        add(5, "source page read")
    return pts, why


def buyers_for(plant, payers):
    """Fee-paying buyers that fit, best first."""
    out = []
    for p in payers:
        rules = p["rules"]
        if p["tier"] != "fee_published" or rules.get("unconfirmed"):
            continue
        if rules.get("states") and plant["state"] not in rules["states"]:
            continue
        exact = plant["machinery"] & p["buys"] - {"general"}
        broad = p["buys"] & {"general", "whole_plant"}
        if not exact and not broad:
            continue
        rank = (bool(rules.get("exclusive")), not rules.get("schedule"), not exact, p["name"])
        out.append((rank, p))
    return [p for _, p in sorted(out, key=lambda x: x[0])]
