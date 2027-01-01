"""Closing surgery centers: the leads are only offered once the buyer has agreed, and only the person sends them."""
import datetime as dt
import json
from pathlib import Path

from dealflow import medical
from dealflow.answers import draft_answer
from dealflow.data import load
from dealflow.lanes import load_lanes
from dealflow.outbox import outbox
from dealflow.queue import build

DATA = Path(__file__).resolve().parents[1] / "data"
FIRST, LEADS = "medical-surgical-liquidations-terms", "medical-closed-surgery-centers-2026"


def test_leads_follow_a_yes_and_are_never_sent_automatically():
    day = dt.date(2027, 1, 5)
    plants, payers, _ = load(DATA)
    lanes = load_lanes(DATA / "lanes", day)[0]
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


def site(**k):
    return {"name": "Acme Hospital", "city": "Troy", "state": "OH", "kind": "hospital", "closes": dt.date(2026, 12, 1), "facts": "closed", "decides": "A trustee decides",
            "source": "https://news.com/a", "checked": dt.date(2027, 1, 1), "buyer": "b", "batch": 1, "hold": "", **k}


BUYER = {"key": "b", "role": "payer", "title": "Buyer", "company": "Buyer", "to": "a@buyer.com", "score": 90, "payout": "10%"}
DAY = dt.date(2027, 1, 5)


def test_live_sites_are_valid_and_every_buyer_waits_for_written_terms():
    sites, problems = medical.load_sites(DATA / "medical_sites.csv")
    lanes, more = load_lanes(DATA / "lanes", DAY)
    assert sites and not problems and not more
    lists = [i for i in lanes if i["lane"] == medical.LANE and i["role"] == "source"]
    assert len(lists) == 3 and all(i["after"] for i in lists)
    for s in sites:
        assert sum(s["name"] in i["body"] for i in lists) <= 1  # never offered to two buyers


def test_old_held_and_extra_sites():
    old = site(name="Old Center", kind="center", closes=dt.date(2026, 6, 30))
    assert medical.left_out(old, DAY) and not medical.left_out(site(closes=dt.date(2026, 6, 30)), DAY) and medical.left_out(site(hold="sold whole"), DAY)
    (one,), none = medical.sheets([BUYER], [site(), old, site(name="New Center", kind="center", closes=None)], DAY)
    assert not none and "Old Center" not in one["body"] and one["body"].index("Acme") < one["body"].index("New Center") and "A trustee decides" in one["body"]
    assert medical.sheets([BUYER], [old], DAY) == ([], [])
    (full,), warn = medical.sheets([BUYER], [site(name=f"H{n}") for n in range(9)], DAY)
    assert full["body"].count("\n- ") == medical.MOST and "batch 2" in warn[0]
    assert [i["key"] for i in medical.sheets([BUYER], [site(), site(name="Next", batch=2)], DAY)[0]] == ["b-sites", "b-sites-2"]
    assert "not in medical.json" in medical.sheets([BUYER], [site(buyer="x")], DAY)[1][0]


def test_bad_rows_are_reported(tmp_path):
    f = tmp_path / "medical_sites.csv"
    row = "{},Troy,OH,{},2026-12-01,closed,A trustee,https://news.com/a,2027-01-01,{},1,\n"
    f.write_text(",".join(medical.COLUMNS) + "\n" + row.format("A", "hospital", "b") + row.format("A", "hospital", "c") + row.format("B", "spa", "b") + row.format("C", "center", ""))
    sites, problems = medical.load_sites(f)
    assert [s["name"] for s in sites] == ["A"] and len(problems) == 3 and "listed twice" in problems[0]


def test_answers_to_medical_buyers_are_true_for_public_leads():
    terms = next(i for i in load_lanes(DATA / "lanes", DAY)[0] if i["id"] == FIRST)
    sheet = next(i for i in load_lanes(DATA / "lanes", DAY)[0] if i["id"] == LEADS)
    for item, said, topic in [(terms, "Do you have any leads right now?", "leads"), (terms, "Do you work in healthcare?", "background"), (terms, "Are you a device rep?", "background"),
                              (sheet, "Do you have a contact there?", "contact there"), (sheet, "Have you spoken with the hospital?", "contact there"), (sheet, "Can you send photos and serial numbers?", "details"),
                              (sheet, "What make and model is the MRI?", "details"), (sheet, "We already know about Sharon.", "known")]:
        got = draft_answer(said, item)
        assert got["topics"] == [topic], (said, got)
        assert "after they say yes" not in got["answer"]  # these facilities have not been asked
    assert draft_answer("We don't pay referral fees.", terms)["topics"] == ["no fee"]
    assert draft_answer("Please sign the attached contract.", sheet)["answer"] == "" and draft_answer("We'd like to proceed with all of these.", sheet)["answer"] == ""


def test_a_second_list_reaches_a_buyer_already_in_conversation():
    lanes = medical.sheets(json.loads((DATA / "lanes" / "medical.json").read_text())["items"], [site(buyer="surgical-liquidations-terms", batch=2)], DAY)[0]
    from dealflow.lanes import _item
    second = _item("medical", medical.LANE, lanes[0]) | {"after": FIRST}
    first = next(i for i in load_lanes(DATA / "lanes", DAY)[0] if i["id"] == FIRST)
    state = {FIRST: {"status": "agreed", "item": first}, LEADS: {"status": "sent", "sent_on": "2027-01-04", "item": {**second, "id": LEADS}}}
    assert second["id"] in [i["id"] for i in build([], [], state, [], DAY, [second])[0]]


def test_a_buyer_is_asked_before_its_list_is_lined_up():
    items, held = build([], [], {}, [], DAY, [i for i in load_lanes(DATA / "lanes", DAY)[0] if i["lane"] == medical.LANE])
    terms = {i["id"] for i in items if i["role"] == "payer"}
    assert len(terms) == 6 and not [h for h in held if h["id"] in terms]
