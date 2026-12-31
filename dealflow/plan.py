"""The coming days' emails, worked out with the same code that picks the real ones. Nothing is sent or saved.

It assumes nobody answers, so real days will differ: replies stop follow-ups and start conversations.
"""
import copy
import datetime as dt

from .outbox import day_off, outbox
from .queue import build


def plan(plants, payers, lane_items, state, me, auto, suppressed, today, days=14, restarts=None):
    """[(day, [messages], reason if none)] for each working day, with automatic sending imagined as on."""
    state, out = copy.deepcopy(state), []
    me = {"name": me.get("name") or "Your name", "address": me.get("address") or "your postal address"}
    for n in range(days):
        day = today + dt.timedelta(days=n)
        if day_off(day):
            continue
        # The queue is rebuilt from copies, because build() adds scores to the plants it is given.
        items = build(copy.deepcopy(plants), payers, state, suppressed, day, lane_items)[0]
        messages, reason = outbox(items, state, me, {**auto, "on": True}, suppressed, day, restarts=restarts)
        out.append((day, messages, reason))
        for m in messages:
            state[m["id"]] = {**m["claim"], "status": "sent", "thread": m["thread"] or "planned"}
    return out


def runs_out(days):
    """(new companies written to in the plan, last day with a new one, does it stop before the plan ends)."""
    new = [(day, sum(m["claim"]["item"]["kind"] != "follow_up" for m in messages)) for day, messages, _ in days]
    busy = [day for day, n in new if n]
    last = busy[-1] if busy else None
    return sum(n for _, n in new), last, bool(new) and last != new[-1][0]


def warning(days):
    total, last, stops = runs_out(days)
    if not stops:
        return ""
    return (f"New companies run out after {last}: {total} are left to write to. Find more leads before then." if total else "There are no new companies left to write to. Find more leads.")
