"""The rules that keep automatic sending safe, one at a time. mutmut showed that these could be broken without a test noticing."""
import datetime as dt
from zoneinfo import ZoneInfo

import pytest

from dealflow.outbox import day_off, outbox
from dealflow.queue import DAILY_NEW

DAY = dt.date(2027, 1, 5)
ME = {"name": "Pat Example", "address": "1 Main St, Town, MA 01000"}
BODY = "Hello,\n\nA line.\n\nThis is a business solicitation. If you don't answer, I won't write again.\n\n{{NAME}}\n{{ADDRESS}}"


def item(n, **more):
    return {"id": f"i{n}", "kind": "lane_email", "lane": "Cars", "title": f"Firm {n}", "to": f"info@firm{n}.com", "subject": f"Cars {n}", "source": f"https://firm{n}.com/", "body": BODY, "score": 50, "low": False, "companies": [f"Firm {n}"], "state": "OH", **more}


def past(i, status="sent", on="2027-01-04", **more):
    return {i["id"]: {"status": status, "sent_on": on, "item": i, **more}}


def go(items, state=None, now=None, **auto):
    return [m["id"] for m in outbox(items, state or {}, ME, {"on": True, **auto}, [], DAY, now)[0]]


WARM = {k: v for n, day in enumerate(("2026-12-21", "2026-12-22", "2026-12-23")) for k, v in past(item(f"w{n}"), on=day).items()}


@pytest.mark.parametrize("status", ["replied", "agreed", "won"])
def test_nobody_else_at_a_company_in_conversation_is_written_to(status):
    talk = past(item("t", to="jo@talk.com", companies=["Talk Inc", "Talk Parent"]), status)
    same_domain, same_name, parent = item(1, to="sales@talk.com"), item(2, companies=["Talk Inc"]), item(3, companies=["Talk Parent"])
    more = past(item("u", to="al@other.com", companies=["Other"]), status)
    assert go([same_domain, same_name, parent, item(4)], {**talk, **more}) == ["i4"]


def test_one_email_a_day_per_domain_but_not_for_shared_mail():
    done = past(item("d", to="Info@Same.com"), on=str(DAY))
    assert go([item(1, to="sales@same.com"), item(2)], done) == ["i2"]
    assert go([item(1, to="a@new.com"), item(2, to="b@new.com"), item(3, to="a@gmail.com"), item(4, to="b@gmail.com")]) == ["i1", "i3", "i4"]


def test_what_was_sent_earlier_today_counts_for_the_lane():
    done = {k: v for n in range(DAILY_NEW - 1) for k, v in past(item(f"d{n}"), on=str(DAY)).items()}
    assert go([item(1), item(2), item(3, lane="Boats")], {**WARM, **done}) == ["i1", "i3"]


def test_a_follow_up_goes_only_after_an_unanswered_email_and_in_its_thread():
    first = item("f")
    follow = item(1, kind="follow_up", parent="if", to=first["to"], companies=[])
    for status in ("replied", "opted_out", "bounced", "check", "sending", "agreed"):
        assert go([follow, item(2)], past(first, status, thread="T1")) == ["i2"], status
    assert go([follow, item(2)]) == ["i2"]
    (m,), _ = outbox([follow], past(first, thread="T1"), ME, {"on": True}, [], DAY)
    assert m["thread"] == "T1" and m["subject"] and outbox([item(2)], {}, ME, {"on": True}, [], DAY)[0][0]["thread"] == ""


def test_a_body_with_something_left_to_fill_in_is_skipped_and_the_rest_goes_on():
    assert go([item(1, body=BODY + "\n[ADD price]"), item(2, body=BODY + "\n{{MORE}}"), item(3)]) == ["i3"]


def test_unclear_sends_count_as_trouble_for_a_week():
    bad = lambda day: {k: v for n, status in enumerate(("sending", "check", "bounced")) for k, v in past(item(f"b{n}"), status, day).items()}
    assert not go([item(1)], bad("2026-12-29")) and go([item(1)], bad("2026-12-28")) == ["i1"]


def test_only_places_in_business_hours():
    eight = dt.datetime(2027, 1, 5, 8, 30, tzinfo=ZoneInfo("America/New_York"))
    assert go([item(1, state="CA"), item(2, state=""), item(3, state="OH")], now=eight) == ["i3"]


def test_the_claim_says_what_was_sent_and_by_whom():
    (m,), why = outbox([item(1, status="queued")], {}, ME, {"on": True}, [], DAY)
    claim = m["claim"]
    assert (claim["status"], claim["sent_on"], claim["by"], why) == ("sending", str(DAY), "auto", "") and "status" not in claim["item"]


def test_days_off():
    off = ["2026-12-24", "2026-12-25", "2026-12-26", "2027-01-01", "2027-07-04", "2027-07-05", "2027-11-25", "2027-11-26", "2027-12-31"]  # July 5 and December 31, 2027: observed days
    assert [d for d in off if not day_off(dt.date.fromisoformat(d))] == []
    assert [d for d in ("2026-12-31", "2027-01-04", "2027-01-07", "2027-11-24") if day_off(dt.date.fromisoformat(d))] == []


def refused(i, **more):
    return past(i, "opted_out", **more)


def test_a_no_covers_the_whole_company_and_nobody_else():
    from dealflow.queue import Blocklist
    no = {**past(item("s", to="x@y.com")), **refused(item("n", to="Info@Nope.com", phone="(617) 555-0100", companies=["Nope Inc"], plants=["nope-lima-oh"]), reply_to="Boss@Parent.com"),
          **refused(item("g", to="shop@gmail.com", companies=["Corner Shop"]), reply_to="owner@yahoo.com")}
    blocks = lambda **more: Blocklist([], no).blocks(item(1, **more))
    for same in ({"to": "info@nope.com"}, {"to": "sales@NOPE.com"}, {"to": "a@mail.nope.com"}, {"phone": "617-555-0100"}, {"companies": ["Nope, Inc"]}, {"plants": ["nope-lima-oh"]}, {"source": "https://www.nope.com/fees"},
                 {"to": "boss@parent.com"}, {"to": "sales@parent.com"}, {"to": "shop@gmail.com"}, {"to": "owner@yahoo.com"}, {"companies": ["Corner Shop"]}):
        assert blocks(**same), same
    for other in ({}, {"to": "other@gmail.com"}, {"to": "other@yahoo.com"}, {"to": "x@y.com"}, {"to": "a@notnope.com"}, {"phone": "617-555-0199"}):
        assert not blocks(**other), other


def test_a_buyers_no_to_an_introduction_does_not_block_the_seller():
    from dealflow.queue import Blocklist
    no = {**refused(item("a", kind="introduction", to="deals@buyer.com", companies=["Seller Co"], plants=["seller-lima-oh"])), **refused(item("b", to="info@late.com"))}
    block = Blocklist([], no)
    assert not block.blocks(item(1, companies=["Seller Co"], plants=["seller-lima-oh"])) and block.blocks(item(2, to="deals@buyer.com")) and block.blocks(item(3, to="info@late.com"))


def test_every_line_of_the_suppression_file_is_read():
    from dealflow.queue import Blocklist
    block = Blocklist(["# people who said no", "", "A@One.com", "@two.com", "https://www.three.com/contact", "617 555 0100", "what is this", "four.com"], {})
    assert block.bad == ["what is this"]
    assert all(block.blocks(item(1, **x)) for x in ({"to": "a@one.com"}, {"to": "b@two.com"}, {"to": "c@three.com"}, {"phone": "+1 (617) 555-0100"}, {"to": "d@four.com"})) and not block.blocks(item(1, to="b@one.com"))


def test_nothing_goes_out_from_five_oclock():
    at = lambda hour, minute: dt.datetime(2027, 1, 5, hour, minute, tzinfo=ZoneInfo("America/New_York"))
    assert go([item(1)], now=at(16, 59)) == ["i1"] and go([item(1)], now=at(17, 0)) == [] and go([item(1)], now=at(7, 59)) == []
