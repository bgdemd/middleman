"""Reading several conversations at once, and the money papers. mutmut showed that these rules could be broken without a test noticing."""
import datetime as dt

import pytest

from dealflow import fees, inbox, paperwork

DAY = dt.date(2027, 1, 5)


def row(name, status="sent", on="2027-01-04", **more):
    item = {"id": name, "kind": "plant_email", "to": f"info@{name}.com", "subject": f"Equipment at {name}", "title": name, "companies": [name], "plants": []} | more.pop("item", {})
    return {"status": status, "sent_on": on, "thread": f"t-{name}", "item": item, **more}


def thread(tid, *messages):
    return {"id": tid, "messages": list(messages)}


def msg(body, sender, mid="m1", subject="Re: Equipment", labels=("INBOX",), **more):
    return {"id": mid, "sender": sender, "subject": subject, "plaintextBody": body, "labelIds": list(labels), "toRecipients": [], **more}


def test_every_company_in_a_batch_is_settled_whatever_the_others_said():
    state = {n: row(n) for n in ("one", "two", "three", "four", "five")} | {"seen": row("seen", "replied", seen=["old"])}
    out, look = inbox.changes([thread("t-seen", msg("Read before", "info@seen.com", "old")), thread("t-one", msg("No thanks", "info@one.com")), thread("t-two", msg("Yes, we have two presses.", "info@two.com")),
                               thread("t-three", msg("I am out of the office and back on January 12.", "info@three.com", subject="Lunch")), thread("t-four", msg("Your ticket #12 has been created.", "info@four.com")),
                               thread("t-five", msg("Yes, call me about the lathe.", "info@five.com"))], state, DAY)
    assert {k: v.get("status") for k, v in out.items()} == {"one": "opted_out", "two": "replied", "three": None, "four": None, "five": "replied"}
    assert any(x.startswith("one: closed") for x in look) and any(x.startswith("three: read as automatic") and "January 12" in x for x in look) and any(x.startswith("four: read as automatic") for x in look)


def test_what_was_read_before_stays_read_and_the_thread_stays_the_same():
    state = {"one": row("one", "replied", seen=["m1", "m2"], reply_to="jo@one.com")}
    got = inbox.changes([thread("new", msg("Anything else?", "Jo <jo@one.com>", "m3"))], state, DAY)[0]["one"]
    assert got["seen"] == ["m1", "m2", "m3"] and "thread" not in got and got["nudged"] is False
    fresh = {"one": row("one") | {"thread": ""}}
    assert inbox.changes([thread("new", msg("Yes", "info@one.com"))], fresh, DAY)[0]["one"]["thread"] == "new"


def test_the_person_hears_only_about_an_answer_from_another_company():
    look = lambda sender: [x for x in inbox.changes([thread("t-one", msg("Yes, we have two presses. How do you get paid?", sender))], {"one": row("one")}, DAY)[1] if "another company" in x]
    assert not look("Info@One.com") and not look("Jo <jo@one.com>") and look("Al <al@parent.com>")


def test_mail_from_an_address_used_twice_belongs_to_the_latest_email():
    state = {"old": row("old", on="2026-11-01", item={"to": "info@same.com"}), "new": row("new", on="2027-01-04", item={"to": "info@same.com"}), "mid": row("mid", on="2026-12-01", item={"to": "info@same.com"})}
    assert list(inbox.changes([thread("x", msg("Yes, we do", "info@same.com"))], state, DAY)[0]) == ["new"]


def test_an_answer_that_quotes_us_from_an_unknown_company_is_pointed_out():
    body = "Please call me.\n\nThis is a business solicitation. If you don't answer, I won't write again."
    out, look = inbox.changes([thread("x", msg(body, "al@nobody.com", subject="Hi")), thread("y", msg("Lunch?", "friend@home.com", subject="Lunch"))], {"one": row("one"), "two": row("two")}, DAY)
    assert out == {} and len(look) == 1 and "al@nobody.com" in look[0] and "Please call me" in look[0]


def test_a_sent_follow_up_is_found_in_the_sent_folder_behind_a_draft():
    state = {"one": row("one", "check", item={"subject": "Re: Equipment at one"}) | {"thread": ""}}
    mail = thread("s", msg("x", "me@home.com", "a", labels=("DRAFT",)), msg("y", "me@home.com", "b", "Equipment at one", ("SENT",), toRecipients=["Info <INFO@one.com>"]))
    assert inbox.changes([mail], state, DAY)[0] == {"one": {"status": "sent", "thread": "s"}}


def test_the_search_covers_the_address_that_answered_too():
    assert any("from:parent.com" in q for q in inbox.queries({"one": row("one", "replied", reply_to="al@parent.com")}))


@pytest.mark.parametrize("paid, fee", [(0, 0), (9_999, 500), (10_000, 1_000), (24_999, 1_000), (25_000, 1_250), (100_000, 5_000), (500_000, 21_000), (1_000_000, 36_000), (3_000_000, 76_000)])
def test_the_published_fee_at_every_step(paid, fee):
    assert fees.king(paid) == fee


def test_what_a_buyer_could_pay_is_said_in_plain_words():
    assert fees.payout({"rules": {"schedule": "king"}}) == "$5,000 when it pays the seller $100,000, $11,000 at $250,000, no cap"
    assert "no amount published" in fees.payout({"rules": {}, "tier": "fee_published"}) and "asks whether it pays" in fees.payout({"rules": {}, "tier": "ask"})


def test_an_invoice_is_due_thirty_days_after_it_is_issued():
    text = paperwork.invoice("7", "Pat", "Buyer Inc", "Acme", 5000, "5%", dt.date(2027, 1, 5))
    assert "Issued: 2027-01-05" in text and "Due: 2027-02-04" in text and "TOTAL DUE: $5,000.00" in text
    with pytest.raises(ValueError):
        paperwork.invoice("7", "Pat", "Buyer Inc", "Acme", 0, "5%", DAY)
