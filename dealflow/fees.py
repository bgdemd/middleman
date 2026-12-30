"""Published fee schedules only. A buyer with no published amount returns None, not a guess."""


def king(paid):
    """King Surplus finder's program, read 2026-12-28. Based on what King pays the seller."""
    if paid <= 0:
        return 0
    if paid < 10_000:
        return 500
    if paid < 25_000:
        return 1_000
    fee, floor = 0.0, 0
    for ceiling, rate in ((100_000, .05), (500_000, .04), (1_000_000, .03), (float("inf"), .02)):
        if paid > floor:
            fee += (min(paid, ceiling) - floor) * rate
        floor = ceiling
    return round(fee, 2)


SCHEDULES = {"king": king}


def estimate(payer, paid):
    schedule = SCHEDULES.get(payer["rules"].get("schedule"))
    return schedule(paid) if schedule else None


GOAL = 5_000  # the least a deal should be able to pay


def payout(payer):
    """What this buyer could pay, in words. Unknown stays unknown."""
    if payer["rules"].get("schedule") == "king":
        return f"${king(100_000):,.0f} when it pays the seller $100,000, ${king(250_000):,.0f} at $250,000, no cap"
    if payer["rules"].get("payout"):
        return payer["rules"]["payout"]
    return "Unknown: no amount published" if payer["tier"] != "ask" else "Unknown: this asks whether it pays at all"


PLANT_PAYOUT = "Unknown until there is an equipment list. $5,000 needs about $100,000 paid to the seller, at King Surplus's rates"
