"""Closing surgery centers: the leads are only offered once the buyer has agreed, and only the person sends them."""
import datetime as dt
from pathlib import Path

from dealflow.data import load
from dealflow.lanes import load_lanes
from dealflow.outbox import outbox
from dealflow.queue import build

DATA = Path(__file__).resolve().parents[1] / "data"
FIRST, LEADS = "medical-surgical-liquidations-terms", "medical-closed-surgery-centers-2026"


def test_leads_follow_a_yes_and_are_never_sent_automatically():
    day = dt.date(2027, 1, 5)
    plants, payers, _ = load(DATA)
    lanes = load_lanes(DATA / "lanes")[0]
    first = next(i for i in lanes if i["id"] == FIRST)
    for status, shown in (("sent", False), ("replied", False), ("agreed", True), ("opted_out", False)):
        state = {FIRST: {"status": status, "sent_on": "2027-01-04", "thread": "t", "item": first}}
        items = build(plants, payers, state, [], day, lanes)[0]
        assert any(i["id"] == LEADS for i in items) == shown, status
        me, auto = {"name": "Pat Example", "address": "1 Main St, Town, MA 01000"}, {"on": True, "adult": True}
        assert LEADS not in [m["id"] for m in outbox(items, state, me, auto, [], day)[0]]
