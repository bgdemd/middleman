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


def test_lead_search_marks_medical_closings():
    from dealflow import leads
    page = "\n".join(f"Title: {t}\nURL: https://news.com/{n}" for n, t in enumerate(
        ["Twin Falls imaging center closes Dec. 11", "Hospital to end labor and delivery unit, closing it in April", "Acme plant closing in Ohio"]))
    found, failed = leads.find(dt.date(2027, 1, 5), [], [], search=lambda q, n: page)
    assert [t for t, _ in found] == ["Medical: Twin Falls imaging center closes Dec. 11", "Acme plant closing in Ohio"] and not failed
    assert any("hospital" in q or "center closing" in q for q in leads.queries(dt.date(2027, 1, 5)))


def test_an_urgent_buyer_is_asked_on_the_first_day():
    plants, payers, _ = load(DATA)
    lanes = load_lanes(DATA / "lanes")[0]
    day = dt.date(2027, 1, 4)
    items = build(plants, payers, {}, [], day, lanes)[0]
    first_day = outbox(items, {}, {"name": "Pat Example", "address": "1 Main St, Town, MA 01000"}, {"on": True}, [], day)[0]
    assert len(first_day) == 10 and FIRST in [m["id"] for m in first_day]
