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
