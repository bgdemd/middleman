"""Failures found by simulating the first weeks before any real email went out."""
import datetime as dt

import pytest

from dealflow import answers, inbox
from dealflow.queue import Blocklist, build
from dealflow.replies import sort_reply

DAY = dt.date(2027, 1, 12)


def row(key="plant-a", kind="plant_email", to="info@acme.com", status="sent", thread="t1", **more):
    item = {"id": key, "kind": kind, "to": to, "subject": more.pop("subject", "Equipment at Troy"), "title": "Acme", "companies": ["Acme"], "plants": ["a"], "parent": more.pop("parent", "")}
    return {"status": status, "sent_on": "2027-01-04", "thread": thread, "item": item, **more}


def msg(body, sender="Jo <info@acme.com>", subject="Re: Equipment at Troy"):
    return {"id": "m1", "sender": sender, "subject": subject, "plaintextBody": body, "labelIds": ["INBOX"], "toRecipients": []}


def read(state, m, thread="t1"):
    return inbox.changes([{"id": thread, "messages": [m]}], state, DAY)


@pytest.mark.parametrize("want, body", [
    ("person", "I was out of the office last week, sorry. Yes, we have three presses to sell."),
    ("person", "Yes, we want to sell two presses. I'll get back to you within two days with a list."),
    ("person", "We'll pass this along to our facilities manager."),
    ("person", "Yes we are interested. Please don't contact the plant, write to me directly."),
    ("person", "We do not contact sellers until the agreement is signed. Our fee is 10%."),
    ("person", "Yes we have presses.\n\nUnsubscribe | Privacy Policy"),
    ("no", "We'll pass on this, good luck."),
    ("no", "We're not currently interested."),
    ("no", "We are not really interested in this."),
    ("no", "Not at all interested."),
    ("no", "Please do not reach out again."),
    ("no", "Please do not contact Acme again."),
    ("no", "We aren't interested.\nJo, info@acme.com"),
    ("no", "This has no value to us. Leave us alone."),
    ("no", "Do not write again."),
    ("no", "No further emails please."),
    ("no", "Please cease all communication"),
    ("no", "Don't ever email here again"),
    ("no", "I'll pass, thanks"),
    ("no", "We've got no interest"),
    ("person", "Please don't hesitate to write again."),
    ("person", "I'll pass it to our plant manager."),
    ("away", "I am out of the office until January 20."),
    ("auto", "We received your message and will reply within 24 hours."),
])
def test_sorting(want, body):
    assert sort_reply("Jo <info@acme.com>", "Re: Equipment at Troy", body) == want


def test_a_blank_email_can_say_unsubscribe():
    assert sort_reply("a@b.com", "Unsubscribe", "") == "no"


def test_a_no_from_the_parent_company_covers_the_parent_company():
    state = {"plant-a": row()}
    out, look = read(state, msg("Please remove us from your list.", "cy@parentco.com"))
    assert out["plant-a"]["reply_to"] == "cy@parentco.com" and "remove us" in out["plant-a"]["said"] and look
    block = Blocklist([], {"plant-a": {**state["plant-a"], **out["plant-a"]}})
    assert block.hits("info@parentco.com") and block.hits("x@acme.com") and not block.hits("info@other.com")


def test_an_answer_nobody_can_place_is_reported():
    state = {f"terms-{n}": row(f"terms-{n}", "buyer_terms", f"a@b{n}.com", thread=f"b{n}", subject="Finder's fee terms") for n in range(3)}
    out, look = read(state, msg("Unsubscribe us\n\n> This is a business solicitation.", "al@group.com", "RE: Finder's fee terms"), "new")
    assert out == {} and "al@group.com" in look[0]


def test_an_answer_to_the_follow_up_counts_for_the_first_email():
    state = {"followup-plant-a": row("followup-plant-a", "follow_up", parent="plant-a"), "plant-a": row()}
    out, _ = read(state, msg("Yes, we have two presses."))
    assert out["plant-a"]["status"] == "replied" and out["plant-a"]["answer"] and "followup-plant-a" not in out


def test_turning_down_one_thing_does_not_close_the_company():
    out, _ = read({"plant-a": row(status="agreed")}, msg("We're not interested in selling the forklifts. Everything else can go."))
    assert "status" not in out["plant-a"]
    lead = {"lead-king-a": row("lead-king-a", "introduction", "buy@king.com")}
    assert read(lead, msg("No thanks, this one isn't for us.", "buy@king.com"))[0]["lead-king-a"]["status"] == "replied"
    assert read(lead, msg("Stop emailing us.", "buy@king.com"))[0]["lead-king-a"]["status"] == "opted_out"
    lead["lead-king-a"]["status"] = "opted_out"
    block = Blocklist([], lead)
    assert block.hits("buy@king.com") and not block.hits("info@acme.com", companies=["Acme"], plant_ids=["a"])


def test_a_bounced_answer_is_reported():
    state = {"plant-a": row(status="replied", said="hi", answered_on="2027-01-10", reply_to="bob@acme.com")}
    out, look = read(state, msg("Address not found: bob@acme.com", "mailer-daemon@googlemail.com", "Delivery failure"))
    assert "status" not in out["plant-a"] and "bob@acme.com" in look[0]


def test_no_follow_up_for_a_partner_we_ruled_out():
    lane = {"id": "b2b-x", "kind": "lane_email", "lane": "B2B", "title": "X", "to": "a@x.com", "phone": "", "companies": ["X"], "plants": [], "source": "https://x.com", "score": 50,
            "subject": "Hi", "body": "b", "low": False, "payout": "", "parent": "", "why": []}
    state = {"b2b-x": {"status": "sent", "sent_on": "2027-01-04", "item": lane}}
    go = lambda item: [i["id"] for i in build([], [], state, [], DAY, [item])[0]]
    assert go(lane) == ["followup-b2b-x"] and go({**lane, "hold": "stopped its program"}) == []


def test_a_no_is_never_answered_with_a_request():
    assert "yes" not in answers.draft_answer("We aren't interested. See jo@acme.com", {"kind": "plant_email", "to": "info@acme.com"})["topics"]
