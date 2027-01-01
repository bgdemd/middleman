"""Features rebuilt from outreach, CRM and deal products. Kept apart from test_dealflow.py so parallel work rarely conflicts."""
import datetime as dt

import pytest

from dealflow.data import usable_email
from dealflow.outbox import day_off, outbox
from dealflow.queue import build
from test_dealflow import JL, TODAY, act, approve, ids, leads  # noqa: F401  (leads is a fixture)


@pytest.mark.parametrize("text,day", [
    ("We haven't decided yet, check back in March.", "2027-03-01"),
    ("Not ready. Try us again in two weeks", "2027-01-11"),
    ("Too early. Reach out after the first of the year.", "2027-01-04"),
    ("Please contact us next month", "2027-01-01"),
    ("We won't know more until February 15", "2027-02-15"),
    ("We may sell it", None),
    ("We closed in March and sold everything", None),
])
def test_not_yet_names_a_day(text, day):
    from dealflow.replies import later_on
    got = later_on(text, TODAY)
    assert (str(got) if got else None) == day


def test_later_reply_is_picked_up_again_on_that_day():
    from dealflow.answers import draft_answer, nudges
    item = {"kind": "plant_email", "to": "info@plant.example", "source": "https://x.example"}
    a = draft_answer("We haven't decided yet. Check back in March.", item, today=TODAY)
    assert a["topics"] == ["later"] and a["later_until"] == "2027-03-01" and "around March 1" in a["answer"] and "rough list" not in a["answer"].lower()
    s = {"k": {"status": "replied", "answered_on": "2026-12-28", "topics": ["later"], "later_until": a["later_until"], "item": item}}
    assert not nudges(s, dt.date(2027, 2, 20))
    assert "check back around now" in nudges(s, dt.date(2027, 3, 1))["k"]["answer"]


def test_referral_gets_its_own_first_email(leads):
    from dealflow.answers import draft_answer
    live, _ = build(*leads, {}, [], TODAY)
    first = next(i for i in live if i["kind"] == "plant_email")
    domain = first["to"].split("@")[1]
    a = draft_answer(f"I don't handle this. Please contact Jim Smith at jim@{domain}\n\nBob\nbob@{domain}", first, f"bob@{domain}")
    assert a["referred"] == f"jim@{domain}" and a["topics"] == ["referral"]
    for text in (f"You can reach me at sue@{domain}", f"Please do not contact jim@{domain}", f"Best,\nBob\nbob@{domain}"):
        assert "referred" not in draft_answer(text, first, f"bob@{domain}")
    for text in (f"I do not handle this, please reach out to Ann at ann@{domain}.", f"ann@{domain} handles this now"):
        assert draft_answer(text, first, f"bob@{domain}")["referred"] == f"ann@{domain}"
    passed_on = draft_answer(f"I have forwarded this to our plant manager, ann@{domain}.", first, f"bob@{domain}")
    assert passed_on["topics"] == ["forwarded"] and "referred" not in passed_on  # Ann will answer, so nobody writes to her
    state = {first["id"]: {"status": "replied", "sent_on": "2026-12-21", "referred": a["referred"], "item": first}}
    items = ids(build(*leads, state, [], TODAY)[0])
    ref = items["ref-" + first["id"]]
    assert ref["to"] == f"jim@{domain}" and "they gave me your address" in ref["body"] and "Could you pass this" not in ref["body"]
    me, on = {"name": "Pat Example", "address": "1 Main St, Town, PA 10000"}, {"on": True}
    assert ref["id"] not in {m["id"] for m in outbox(list(items.values()), state, me, on, [], dt.date(2026, 12, 29))[0]}  # the person sends it
    assert "ref-" + first["id"] not in ids(build(*leads, state, [a["referred"]], TODAY)[0])


def test_old_sources_are_read_again_before_emailing(leads):
    later = TODAY + dt.timedelta(days=60)
    live, held = build(*leads, {}, [], later)
    assert not [i for i in live if i["kind"] in ("plant_email", "plant_form")]
    assert any("read it again" in h["reason"] for h in held)


def test_buyer_is_asked_how_an_introduction_went(leads):
    item = {"id": "lead-king-surplus-plant-x", "kind": "introduction", "title": "Introduce X to King Surplus", "to": "a@king.example", "phone": "", "source": "https://x.example",
            "plants": ["x"], "companies": ["X Foods"], "payer": "king-surplus"}
    state = {item["id"]: {"status": "agreed", "sent_on": "2026-12-01", "item": item}}
    find = lambda day: [i["id"] for i in build(*leads, state, [], day)[0] if i["id"].startswith("status-")]
    assert find(dt.date(2026, 12, 15)) == []
    assert find(TODAY) == ["status-1-" + item["id"]]
    state["status-1-" + item["id"]] = {"status": "sent", "sent_on": str(TODAY), "item": {**item, "id": "status-1-" + item["id"]}}
    assert find(dt.date(2027, 1, 5)) == [] and find(dt.date(2027, 1, 20)) == ["status-2-" + item["id"]]
    state[item["id"]]["status"] = "won"
    assert find(dt.date(2027, 1, 20)) == []


def test_history_lists_every_contact(leads):
    from dealflow.history import history
    p = leads[0][0]
    state = {"k": {"status": "replied", "sent_on": "2026-12-20", "said": "Not yet", "later_until": "2027-03-01", "item": {"title": "T", "companies": [p["company"]]}}}
    lines = history(p["company"], *leads, [], state)
    assert lines[0].startswith("plant") and any("write again 2027-03-01" in x for x in lines) and any("Not yet" in x for x in lines)
    assert history("Nobody At All Ltd", *leads, [], state) == []


def test_fees_owed_overdue_and_reminded(leads):
    from dealflow import money
    assert money.pay_days("Payment goes out within 45 days of pickup") == 45 and money.pay_days("net 30") == 30 and money.pay_days("We pay 10%") is None
    item = {"id": "lead-b-x", "kind": "introduction", "title": "Introduce X to B", "to": "a@b.example", "phone": "", "source": "https://x.example",
            "plants": ["x"], "companies": ["X Foods"], "payer": "b"}
    state = {"terms-b": {"status": "agreed", "terms": "We pay within 10 days."},
             "lead-b-x": {"status": "agreed", "sent_on": "2026-11-01", "fee": "$5,250", "sold_on": "2026-12-10", "item": item}}
    row = money.ledger(state, TODAY)[0]
    assert (row["stage"], row["fee"], str(row["due"])) == ("overdue", 5250, "2026-12-20")
    late = [i for i in build(*leads, state, [], TODAY)[0] if i["id"].startswith(("overdue-", "status-"))]
    assert [i["id"] for i in late] == ["overdue-1-lead-b-x"] and "$5,250.00" in late[0]["body"] and "December 20, 2026" in late[0]["body"]
    me, on = {"name": "Pat Example", "address": "1 Main St, Town, PA 10000"}, {"on": True}
    assert not outbox(late, state, me, on, [], dt.date(2026, 12, 29))[0]
    assert "Overdue: 1, $5,250.00" in money.summary(state, TODAY)
    state["lead-b-x"]["status"] = "won"
    assert not [i for i in build(*leads, state, [], TODAY)[0] if i["id"].startswith("overdue-")] and "Paid: 1" in money.summary(state, TODAY)
    assert money.summary({}, TODAY).startswith("No introduction")


def test_referral_email_is_never_sent_automatically(leads):
    live, _ = build(*leads, {}, [], TODAY)
    item = next(i for i in live if i["kind"] == "plant_email")
    me, on, day = {"name": "Pat Example", "address": "1 Main St, Town, PA 10000"}, {"on": True}, dt.date(2026, 12, 29)
    assert [m["id"] for m in outbox([item], {}, me, on, [], day)[0]] == [item["id"]]
    assert outbox([{**item, "id": "ref-" + item["id"]}], {}, me, on, [], day)[0] == []


def test_mistyped_dates_do_not_stop_a_run(leads):
    from dealflow import money
    item = {"id": "lead-b-x", "kind": "introduction", "title": "Introduce X to B", "to": "a@b.example", "phone": "", "source": "https://x.example",
            "plants": ["x"], "companies": ["X Foods"], "payer": "b"}
    for sold in ("12/10/2026", "2026-13-40", ""):
        state = {"lead-b-x": {"status": "agreed", "sent_on": "2026-11-01", "fee": "5000", "sold_on": sold, "item": item}}
        assert money.ledger(state, TODAY)[0]["stage"] == "needs a date" and "sale date is missing" in money.summary(state, TODAY)
        assert not [i for i in build(*leads, state, [], TODAY)[0] if i["id"].startswith(("overdue-", "status-"))]
    plants, payers = leads
    _, held = build([{**p, "checked_at": "2026-12-2x"} for p in plants], payers, {}, [], TODAY)
    assert any("read it again" in h["reason"] for h in held)


def test_seller_is_asked_only_for_what_is_missing():
    from dealflow.answers import draft_answer, missing
    item = {"kind": "plant_email", "to": "info@plant.example"}
    a = draft_answer("Yes, we are selling.\n- 2015 Haas VF-2SS mill\n- 2012 Mazak lathe\nBoth run in good condition. Photos attached.", item, today=TODAY)["answer"]
    assert "could you also send me" in a and "1. The name and email" in a and "must be out" in a and "photos" not in a and "still run" not in a and "serial number" not in a
    assert "A rough list" in draft_answer("Yes, interested.", item, today=TODAY)["answer"]
    assert missing("- 2015 Haas VF-2SS", "jane@x.example", "It runs, photos attached, must be out by May, nothing leased, no known faults") == []
    assert missing("", "", "")[0] == "the equipment list"


def test_buyer_outcome_is_read_and_stops_further_questions(leads):
    from dealflow import money
    from dealflow.answers import draft_answer, outcome
    assert outcome("We bought the two mills on May 3.")[0] == "sold"
    assert outcome("We passed, the presses were too old.") == ("passed", "We passed, the presses were too old.")
    for text in ("We haven't bought anything yet.", "I'll let you know once we have closed.", "Did the deal close?", "Still talking."):
        assert outcome(text)[0] == "", text
    lead = {"kind": "introduction", "title": "Introduce X to B", "to": "a@b.example", "phone": "", "source": "https://x.example", "plants": ["x"], "companies": ["X Foods"], "payer": "b"}
    assert "Enter the fee" in draft_answer("We bought it for $90,000. Send your invoice.", lead)["note"]
    d = draft_answer("We passed, the presses were too old.", lead)
    assert d["outcome"] == "passed" and "Thank you for telling me" in d["answer"]
    state = {"lead-b-x": {"status": "agreed", "sent_on": "2026-11-01", "replied_on": "2026-11-04", "item": lead},
             "status-1-lead-b-x": {"status": "replied", "sent_on": "2026-11-25", "replied_on": "2026-11-30", "outcome": "passed", "outcome_words": d["outcome_words"], "item": lead}}
    assert not [i for i in build(*leads, state, [], TODAY)[0] if i["id"].startswith("status-")]
    text = money.summary(state, TODAY)
    assert "too old" in text and "(2 answers)" in text and "The buyer passed: 1" in text


def test_stuck_deals_say_what_would_move_them(leads):
    from dealflow.health import warnings
    p = next(p for p in leads[0] if p["closing_date"])
    item = {"kind": "plant_email", "title": "Plant X", "to": "a@x.example", "plants": [p["id"]], "companies": ["X"]}
    today = p["closing_date"] - dt.timedelta(days=5)
    state = {"plant-x": {"status": "agreed", "sent_on": str(today - dt.timedelta(days=20)), "moved_on": str(today), "item": item}}
    lines = dict(warnings(state, leads[0], today))["Plant X"]
    assert any("No buyer has confirmed terms" in x for x in lines) and any("closes in 5 days" in x for x in lines) and any("equipment list" in x for x in lines)
    state = {"plant-x": {"status": "replied", "moved_on": "2026-12-20", "answer": "Hi", "item": item}}
    assert "nobody has answered" in warnings(state, [], TODAY)[0][1][0]
    state["plant-x"]["later_until"] = "2027-03-01"
    assert warnings(state, [], TODAY) == []


def test_board_carries_the_warnings(tmp_path):
    import json
    import subprocess
    import sys
    from test_dealflow import DATA, HERE
    item = {"kind": "plant_email", "title": "Plant X", "to": "a@x.example", "phone": "", "plants": [], "companies": ["X"], "source": "", "score": 1, "subject": "S"}
    (tmp_path / "s.json").write_text(json.dumps({"plant-x": {"status": "replied", "sent_on": "2026-12-15", "moved_on": "2026-12-20", "answer": "Hi", "item": item}}))
    r = subprocess.run([sys.executable, "-m", "dealflow", "run", "--data", str(DATA), "--state", str(tmp_path / "s.json"), "--out", str(tmp_path / "out"), "--today", str(TODAY)],
                       cwd=HERE.parent, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    title, lines = json.loads((tmp_path / "out" / "board.json").read_text())["warnings"][0]
    assert title == "Plant X" and "nobody has answered" in lines[0]


def test_one_first_email_per_domain(leads):
    plants, payers = leads
    a, b = [p for p in plants if p["email"] and p["verified"] == "page_read" and usable_email(p)][:2]
    a, b = {**a, "email": "one@owner.example"}, {**b, "email": "two@owner.example"}
    live, held = build([a, b], payers, {}, [], TODAY)
    mails = [i for i in live if i["kind"] == "plant_email"]
    assert len(mails) == 1 and any("owner.example" in h["reason"] for h in held)
    state = {mails[0]["id"]: {"status": "sent", "sent_on": str(TODAY), "item": mails[0]}}
    assert not [i for i in build([a, b], payers, state, [], TODAY)[0] if i["kind"] == "plant_email"]
    state[mails[0]["id"]]["status"] = "bounced"  # a dead address doesn't block a working one
    assert [i for i in build([a, b], payers, state, [], TODAY)[0] if i["kind"] == "plant_email"]


def test_duplicates_and_sources(leads):
    from dealflow import quality
    p = {**leads[0][0], "company": "Acme Foods Inc", "city": "Troy", "state": "OH", "email": "a@acme.example", "employees": 120}
    twin, brand, site = {**p, "id": "b", "company": "ACME Foods"}, {**p, "id": "c", "company": "Zeta Snacks", "city": "Erie"}, {**p, "id": "d", "city": "Akron"}
    found = {(x, y) for x, y, _ in quality.duplicates([p, twin, brand, site])}
    assert (p["id"], "b") in found and (p["id"], "c") in found and (p["id"], "d") not in found
    state = {"k": {"status": "agreed", "sent_on": "2026-12-01", "item": {"kind": "plant_email", "plants": ["b"]}}}
    r = quality.breakdown([p, twin], state, quality.size)["100 to 249 jobs"]
    assert (r["leads"], r["written to"], r["agreed"]) == (2, 1, 1)


def test_buyer_that_passed_on_similar_machinery_comes_last(leads):
    from dealflow.match import buyers_for
    plants, payers = leads
    plant = next(p for p in plants if len([b for b in buyers_for(p, payers) if not b["rules"].get("exclusive")]) > 1)
    a, b = [x for x in buyers_for(plant, payers) if not x["rules"].get("exclusive")][:2]
    seller = {"id": "plant-x", "kind": "plant_email", "title": "X", "to": "a@x.example", "phone": "", "source": "https://x.example", "score": 1, "plants": [plant["id"]], "companies": [plant["company"]], "subject": "S"}
    old = {"kind": "introduction", "title": "Old", "to": a["email"], "phone": "", "source": "https://x.example", "plants": ["old"], "companies": ["Old Co"], "payer": a["id"], "machinery": sorted(plant["machinery"])}
    state = {"plant-x": {"status": "agreed", "sent_on": "2026-12-01", "equipment": "- 2015 Haas VF-2SS", "item": seller},
             **{"terms-" + x["id"]: {"status": "agreed", "item": {"kind": "buyer_terms", "to": x["email"], "companies": [x["name"]], "title": x["name"]}} for x in (a, b)},
             "status-1-lead-old": {"status": "replied", "sent_on": "2026-12-01", "outcome": "passed", "outcome_words": "Too old for us.", "item": old}}
    approve(build(plants, payers, state, [], TODAY)[0], state)
    offers = {i["payer"]: i for i in build(plants, payers, state, [], TODAY)[0] if i["kind"].startswith("introduction")}
    assert any("Too old for us." in w for w in offers[a["id"]]["why"]) and not any("Too old" in w for w in offers[b["id"]]["why"])
    assert offers[a["id"]]["score"] <= offers[b["id"]]["score"]


def test_failing_lane_pauses_itself(leads):
    from dealflow.replies import paused, report
    row = lambda status, sent, kind="lane_email", lane="Cars": {"status": status, "sent_on": sent, "item": {"to": "a@b.example", "lane": lane, "kind": kind, "title": "T"}}
    dead = {str(n): row("bounced" if n < 3 else "sent", "2026-12-20") for n in range(10)}
    assert "3 of 10" in paused(dead, TODAY)["Cars"]
    silent = {str(n): row("sent", "2026-12-10") for n in range(40)}
    assert "nobody answered 40" in paused(silent, TODAY)["Cars"] and "Paused by itself: Cars" in report(silent, TODAY)
    assert not paused(silent, TODAY, {"Cars": "2026-12-28"}) and not paused({**silent, "x": row("opted_out", "2026-12-10")}, TODAY)
    assert not paused({k: {**s, "sent_on": "2026-12-27"} for k, s in silent.items()}, TODAY)  # too soon to expect answers
    item = next(i for i in build(*leads, {}, [], TODAY)[0] if i["kind"] == "plant_email")
    me, on, day = {"name": "Pat Example", "address": "1 Main St, Town, PA 10000"}, {"on": True}, dt.date(2026, 12, 29)
    state = {k: {**s, "item": {**s["item"], "lane": "Equipment"}} for k, s in silent.items()}
    out, why = outbox([item], state, me, on, [], day)
    assert out == [] and "Equipment is paused" in why
    assert outbox([item], state, me, on, [], day, restarts={"Equipment": "2026-12-29"})[0]


def test_buyer_credit_is_chased_and_its_end_is_watched(leads):
    from dealflow.health import warnings
    from dealflow.money import credit_until
    assert credit_until("2026-12-01", "Leads stay credited to you for 90 days.") == (dt.date(2027, 3, 1), True)
    assert credit_until("2026-12-01", "We pay 10% within 30 days of the sale.") == (dt.date(2027, 12, 1), False)
    item = {"kind": "introduction", "title": "Introduce X to B", "to": "a@b.example", "phone": "", "source": "https://x.example", "plants": ["x"], "companies": ["X Foods"], "payer": "b"}
    state = {"terms-b": {"status": "agreed", "terms": "Leads stay credited to you for 60 days.", "item": {"companies": ["B"]}}, "lead-b-x": {"status": "sent", "sent_on": "2026-12-20", "item": item}}
    asks = [i for i in build(*leads, state, [], TODAY)[0] if i["id"].startswith("credit-")]
    assert len(asks) == 1 and "credited to me" in asks[0]["body"]
    state[asks[0]["id"]] = {"status": "sent", "sent_on": str(TODAY), "item": asks[0]}
    assert not [i for i in build(*leads, state, [], TODAY + dt.timedelta(9))[0] if i["id"].startswith("credit-")]
    state["lead-b-x"]["status"] = "agreed"
    assert any("runs out on 2027-02-18, by the buyer's own terms" in x for _, lines in warnings(state, [], dt.date(2027, 1, 20)) for x in lines)
    assert not any("runs out" in x for _, lines in warnings(state, [], dt.date(2026, 12, 29)) for x in lines)


def test_seller_approves_buyers_by_name(leads):
    from dealflow.answers import draft_answer
    from test_dealflow import JL, act
    state = {**act(leads, JL, "agreed"), **act(leads, "terms-king", "agreed")}
    ask = next(i for i in build(*leads, state, [], TODAY)[0] if i["id"].startswith("names-"))
    assert ask["to"] == state[JL]["item"]["to"] and "Until you answer, I share nothing" in ask["body"]
    me, on = {"name": "Pat Example", "address": "1 Main St, Town, PA 10000"}, {"on": True}
    assert not outbox([ask], state, me, on, [], dt.date(2026, 12, 29))[0]
    assert draft_answer("Yes, go ahead.", ask)["topics"] == ["approved"]
    d = draft_answer("Yes, but leave out King Surplus.", ask)
    assert d["buyer_choices"] == {"king-surplus": "no"} and not d["answer"] and "every buyer" in d["note"]
    for status, count in (("sent", 0), ("opted_out", 0), ("agreed", 1)):
        s = {**state, ask["id"]: {"status": status, "sent_on": str(TODAY), "item": ask}}
        live = build(*leads, s, [], TODAY)[0]
        assert len([i for i in live if i["kind"].startswith("introduction")]) == count
        assert not [i for i in live if i["id"].startswith("names-")]


def test_signature_gives_name_and_title():
    from dealflow.answers import signature
    assert signature("Yes, we can talk.\n\nBest regards,\nBob Lee\nPlant Manager\nbob@x.example") == "Bob Lee, Plant Manager"
    assert signature("Sure.\nThanks,\nAnn O'Neil, CFO") == "Ann O'Neil, CFO"
    assert signature("Thanks, that works for us.") == "" and signature("Regards,\nThe Purchasing Team") == ""


def test_every_buyer_is_offered_or_has_a_reason(leads):
    from dealflow.match import buyers_for, why_not
    for plant in leads[0]:
        offered = {b["id"] for b in buyers_for(plant, leads[1])}
        assert all((b["id"] in offered) == (why_not(plant, b) == "") for b in leads[1])


@pytest.mark.parametrize("text,king,indi", [
    ("Fine, but not King Surplus.", "no", None),
    ("Yes to all except King Surplus and IndiQuip.", "no", "no"),
    ("OK. We're already talking to King, so leave them out.", "no", None),
    ("King Surplus is fine. We already work with IndiQuip.", "yes", "no"),
    ("Only IndiQuip please.", "no", "yes"),
    ("What do you know about King Surplus?", "unclear", None),
    ("Yes, but not the second one.", "unclear", "unclear"),
    ("Yes, go ahead with them.", None, None),
    ("IndiQuip isn't someone we want to deal with.", None, "no"),
])
def test_seller_can_leave_a_buyer_out(text, king, indi):
    from dealflow.answers import buyer_choices
    got = buyer_choices(text, {"king-surplus": "King Surplus", "indiquip": "IndiQuip"})
    assert (got.get("king-surplus"), got.get("indiquip")) == (king, indi)


def test_left_out_buyer_is_never_introduced(leads):
    from dealflow import inbox
    from test_dealflow import JL, act
    state = {**act(leads, JL, "agreed"), **act(leads, "terms-king", "agreed"), **act(leads, "terms-liberty", "agreed")}
    ask = next(i for i in build(*leads, state, [], TODAY)[0] if i["id"].startswith("names-"))
    assert len(ask["buyers"]) == 2
    row = {"status": "sent", "sent_on": str(TODAY), "thread": "t", "item": ask}
    said = lambda n, text: [{"id": "t", "messages": [{"id": n, "labelIds": ["INBOX"], "sender": ask["to"], "subject": "Re: x", "plaintextBody": text, "date": "2026-12-28T10:00:00Z"}]}]
    first = inbox.changes(said("m1", "Fine, but not King Surplus."), {**state, ask["id"]: row}, TODAY)[0][ask["id"]]
    assert "leave out King Surplus" in first["answer"]
    offered = lambda r: {i["payer"] for i in build(*leads, {**state, ask["id"]: r}, [], TODAY)[0] if i["kind"].startswith("introduction")}
    row = {**row, **first, "status": "agreed"}
    assert offered(row) == {"liberty-machinery"}
    row = {**row, **inbox.changes(said("m2", "How big is Liberty Machinery?"), {**state, ask["id"]: row}, TODAY)[0][ask["id"]]}
    assert row["buyer_choices"] == {"king-surplus": "no", "liberty-machinery": "unclear"} and offered(row) == set()
    held = build(*leads, {**state, ask["id"]: row}, [], TODAY)[1]
    assert any("isn't clear" in h["reason"] for h in held)


def test_list_sent_with_the_approval_goes_to_the_seller_row(leads):
    from dealflow import inbox
    from test_dealflow import JL, act
    state = {**act(leads, JL, "agreed"), **act(leads, "terms-king", "agreed")}
    ask = next(i for i in build(*leads, state, [], TODAY)[0] if i["id"].startswith("names-"))
    state[ask["id"]] = {"status": "sent", "sent_on": str(TODAY), "thread": "t", "item": ask}
    mail = [{"id": "t", "messages": [{"id": "m1", "labelIds": ["INBOX"], "sender": ask["to"], "subject": "Re: x", "date": "2026-12-28T10:00:00Z",
                                      "plaintextBody": "Yes, go ahead.\n- 2015 Haas VF-2SS mill\nAnn decides: ann@plant.example"}]}]
    out, look = inbox.changes(mail, state, TODAY)
    assert "VF-2SS" in out[JL]["equipment"] and "ann@plant.example" in out[JL]["contact"] and "status" not in out[JL]
    assert "equipment" not in out[ask["id"]] and "contact" not in out[ask["id"]]
    merged = {k: {**s, **out.get(k, {})} for k, s in state.items()}
    merged[ask["id"]]["status"] = "agreed"
    assert any("VF-2SS" in i["body"] for i in build(*leads, merged, [], TODAY)[0] if i["kind"].startswith("introduction"))
    state[JL]["equipment"] = "- 1 old press"
    out, look = inbox.changes(mail, state, TODAY)
    assert "equipment" not in out[JL] and any("another equipment list" in x for x in look)


def test_plan_shows_the_days_ahead_and_when_leads_run_out(leads):
    from dealflow import plan
    plants, payers = leads
    state = {}
    days = plan.plan(plants, payers, [], state, {}, {}, [], dt.date(2027, 1, 4), 21)
    start = dt.date(2027, 1, 4)
    assert state == {} and [d for d, _, _ in days] == [d for n in range(21) if not day_off(d := start + dt.timedelta(n))]
    sent = [m["id"] for _, ms, _ in days for m in ms]
    assert len(sent) == len(set(sent)) and len(days[0][1]) <= 10 and not any("{{" in m["body"] for _, ms, _ in days for m in ms)
    total, last, stops = plan.runs_out(days)
    assert total and stops and str(last) in plan.warning(days)
    assert "no new companies" in plan.warning(plan.plan([], [], [], {}, {}, {}, [], dt.date(2027, 1, 4), 3))


def test_export_is_importable_and_safe(tmp_path):
    import csv
    from dealflow import export
    state = {"k": {"status": "replied", "sent_on": "2026-12-20", "said": "=HYPERLINK(\"x\")\nhi", "signed": "Bob Lee, CFO", "item": {"kind": "plant_email", "to": "a@x.example", "companies": ["X, Inc"], "source": "https://x.example"}},
             "followup-k": {"status": "sent", "sent_on": "2026-12-27", "item": {"kind": "follow_up"}}}
    assert export.write(state, tmp_path / "c.csv") == 1
    (row,) = csv.DictReader(open(tmp_path / "c.csv"))
    assert row["Company"] == "X, Inc" and row["Role"] == "seller" and row["Contact"] == "Bob Lee, CFO" and row["Their words"].startswith("'=")


def test_similar_companies_skip_what_is_on_file(leads):
    from dealflow import similar
    plants = [{"id": "a", "company": "Acme Snacks (Bigfood Corp)", "city": "Troy", "state": "OH", "employees": 200, "product": "snack foods"},
              {"id": "b", "company": "Zeta Tools LLC", "city": "Erie", "state": "PA", "employees": 90, "product": "hand tools"}]
    assert similar.owner(plants[0]["company"]) == "Bigfood" and similar.owner("Pella (Reidsville plant)") == "Pella"
    row = lambda title, url, body="", date="2026-12-01": f"Title: {title}\nURL: {url}\nPublished: {date}T00:00:00Z\n{body}"
    pages = "\n".join([row("Bigfood to close Ohio plant", "https://n.example/1"), row("Bigfood to close Reno plant", "https://n.example/2"), row("Bigfood closing second factory", "https://n.example/3", "in Troy"),
                       row("Quality Chips plant closing in Boise", "https://n.example/4"), row("Quality Chips closing, 90 jobs at factory", "https://n.example/5"), row("Snack factory closing", "https://n.example/6", "Acme Snacks of Troy"),
                       row("Crisp Co closing Ontario plant", "https://n.example/7"), row("Oldies plant closing", "https://n.example/8", date="2025-01-01"),
                       row("Erie pressing plant closes, 76 jobs cut", "https://n.example/9")])
    found, failed = similar.find(plants, {}, TODAY, {p["company"] for p in plants}, set(), search=lambda q, n: pages)
    urls = {u for _, _, u in found}
    assert "https://n.example/2" in urls and "https://n.example/4" in urls and not failed
    assert "check it is not Zeta Tools LLC" in next(why for why, _, u in found if u.endswith("/9"))
    assert not urls & {f"https://n.example/{n}" for n in (1, 3, 5, 6, 7, 8)}

    def down(q, n):
        raise ValueError("limit")
    assert similar.find(plants, {}, TODAY, set(), set(), search=down)[1]
    state = {"k": {"status": "agreed", "item": {"plants": ["b"]}}}
    assert similar.ranked(plants, state)[0]["id"] == "b"


def test_losses_group_the_reasons():
    from dealflow.quality import losses
    row = lambda said, **x: {"status": "opted_out", "said": said, "item": {"companies": [said[:5]]}, **x}
    got = losses({"a": row("We already hired an auction company, thanks."), "b": row("An auctioneer has it."), "c": row("No thanks"), "d": {"status": "replied", "outcome": "passed", "outcome_words": "The presses were too old.", "item": {"companies": ["X"]}},
                  "e": {"status": "sent", "item": {"companies": ["Y"]}}})
    assert list(got)[0] == "an auctioneer or liquidator already has it" and len(got["an auctioneer or liquidator already has it"]) == 2
    assert got["no reason given"] == ["No th"] and got["the machines are too old or don't fit"] == ["X"] and sum(map(len, got.values())) == 4


def test_news_that_changes_a_closing():
    from dealflow import news
    row = lambda title, url, date="2026-12-01", body="in Macon": f"Title: {title}\nURL: {url}\nPublished: {date}T00:00:00Z\n{body}"
    pages = "\n".join([row("CONAGRA Brands to close sooner than anticipated: tomorrow", "https://n.example/1"), row("Conagra plant in Macon to stay open after all", "https://n.example/2"), row("New owner for Conagra plant", "https://n.example/3"),
                       row("Conagra Brands to close Macon plant Jan. 15", "https://n.example/4"), row("Conagra plant saved", "https://n.example/5", "2025-06-01"), row("Conagra plant to stay open", "https://n.example/6", body="in Omaha"),
                       row("Other Foods plant to stay open", "https://n.example/7")])
    got = news.changed("Conagra Brands", "Macon", pages, dt.date(2026, 12, 31))
    assert [(why.split()[1], url[-1]) for why, _, url, _ in got] == [("closing", "1"), ("closing", "2"), ("plant", "3")] and "called off" in got[1][0]

    def down(q, n):
        raise ValueError("limit")
    assert news.check([{"id": "a", "company": "Conagra Brands", "city": "Macon", "state": "MO"}], TODAY, search=down) == ({}, {"a": "limit"})


@pytest.mark.parametrize("said, states, kinds, not_kinds, only", [
    ("5. Midwest and Texas, CNC machines and press brakes", {"OH", "TX"}, {"machine_tools", "fabrication"}, set(), False),
    ("We only buy injection molding machines in Ohio, IN and MI.", {"OH", "IN", "MI"}, {"plastics"}, set(), True),
    ("We buy nationwide. We want packaging lines but not food equipment.", set(), {"packaging"}, {"food"}, False),
    ("Looking for food equipment in South Carolina.", {"SC"}, {"food"}, set(), False),
    ("We are located in West Virginia and buy machine tools anywhere.", set(), {"machine_tools"}, set(), False),
])
def test_what_a_buyer_wants(said, states, kinds, not_kinds, only):
    from dealflow import wants
    got = wants.read(said)
    assert "SC" not in states or got["states"] == ["SC"]  # not the whole South
    assert states <= set(got["states"]) and bool(states) == bool(got["states"]) and set(got["kinds"]) == kinds and set(got["not_kinds"]) == not_kinds and got["only"] == only


def test_wants_choose_the_order_of_introductions():
    from dealflow import wants
    assert wants.read("Thanks, we pay 5% within 30 days. Or call me.") == {} and wants.judge({"machinery": {"food"}, "state": "OH"}, {}) == (0, "")
    plant = {"machinery": {"plastics"}, "state": "OH"}
    assert wants.judge(plant, wants.read("We want plastics machinery in Ohio."))[0] == 1
    assert wants.judge(plant, wants.read("We only buy machine tools."))[0] == -1
    assert wants.judge(plant, wants.read("We mostly want machine tools."))[0] == 0
    assert wants.judge(plant, wants.read("We buy machine tools but not plastics."))[0] == -1


def test_paperwork_is_named_and_chased(leads):
    from dealflow import health
    from dealflow.answers import papers
    from dealflow.inbox import reply_row
    said = "We pay 5%. Please send a W-9 and sign the attached NDA. We want machine tools in Ohio."
    row = reply_row("Bo <bo@king.example>", said, {"kind": "buyer_terms", "to": "bo@king.example", "id": "terms-king"}, TODAY)
    assert row["papers"] == ["a W-9", "a non-disclosure agreement"] and "W-9" in row["note"] and not row["answer"] and row["wants"]["kinds"] == ["machine_tools"]
    assert papers("No contract is needed, and we don't need a W-9.") == []
    state = {"terms-king": {**row, "sent_on": str(TODAY - dt.timedelta(days=5)), "moved_on": str(TODAY - dt.timedelta(days=1)), "item": {"title": "King", "kind": "buyer_terms"}}}
    ((title, lines),) = health.warnings(state, [], TODAY)
    assert "W-9" in lines[0] and len(lines) == 1
    assert not health.warnings({"terms-king": {**state["terms-king"], "answered_on": str(TODAY)}}, [], TODAY)


def test_introduction_shows_what_the_buyer_wants(leads):
    from dealflow import wants
    scores = {}
    for said in ("We want packaging lines in Pennsylvania.", "We only buy sawmills."):
        full = {**act(leads, JL, "agreed"), **act(leads, "terms-king", "agreed")}
        next(s for k, s in full.items() if k.startswith("terms-king"))["wants"] = wants.read(said)
        approve(build(*leads, full, [], TODAY)[0], full)
        (item,) = [i for i in build(*leads, full, [], TODAY)[0] if i["kind"].startswith("introduction")]
        assert any(said in w for w in item["why"]) and said not in item["body"]
        scores[said] = item["score"]
    assert list(scores.values())[0] > list(scores.values())[1]


@pytest.mark.parametrize("text, kind", [
    ("Address not found. Your message wasn't delivered because the address couldn't be found. 550 5.1.1 user unknown", "dead"),
    ("550 5.7.1 message rejected due to spam policy", "blocked"),
    ("550 5.1.1 rejected: no such user here", "dead"),
    ("Delivery failed", "dead"),
])
def test_why_an_email_came_back(text, kind):
    from dealflow.replies import bounce_kind
    assert bounce_kind(text) == kind


def test_a_full_mailbox_is_not_dead():
    from dealflow.replies import sort_reply
    assert sort_reply("mailer-daemon@googlemail.com", "Delivery Status Notification (Failure)", "552 5.2.2 The recipient's mailbox is full") == "delayed"
    assert sort_reply("mailer-daemon@googlemail.com", "Delivery Status Notification (Failure)", "Address not found") == "bounced"


def test_a_bounced_plant_gets_another_way_in(leads):
    plants, payers, *rest = leads
    state = act(leads, JL, "bounced")
    clark = next(p for p in plants if p["company"].startswith("J.L."))
    others = [p for p in plants if p is not clark and p["email"]]  # leaves room under the daily limit for forms
    show = lambda **new: build([*others, dict(clark, **new)], payers, *rest, state, [], TODAY)
    live, held = show(form_url="")
    assert not [i for i in live if clark["id"] in i["plants"]] and "doesn't exist" in next(h["reason"] for h in held if h["id"] == clark["id"])
    (form,) = [i for i in show(form_url="https://jlclark.com/contact/")[0] if clark["id"] in i["plants"]]
    assert form["kind"] == "plant_form" and not form["to"]
    (new,) = [i for i in show(email="info@jlclark.com")[0] if clark["id"] in i["plants"]]
    assert new["to"] == "info@jlclark.com" and new["kind"] == "plant_email"
    state[new["id"]] = {"status": "sent", "sent_on": str(TODAY), "item": new}  # written to once, and never twice
    assert not [i for i in show(email="info@jlclark.com")[0] if clark["id"] in i["plants"]]


def test_agenda_lists_dates_in_order(leads):
    from dealflow.agenda import coming
    d = lambda n: str(TODAY + dt.timedelta(days=n))
    state = {"plant-a": {"status": "replied", "later_until": d(3), "item": {"title": "A", "kind": "plant_email", "plants": ["x"]}},
             "lead-k-b": {"status": "agreed", "sent_on": d(-19), "item": {"title": "B", "payer": "k", "kind": "introduction"}},
             "lead-k-c": {"status": "agreed", "sent_on": d(-60), "sold_on": d(-25), "fee": 5000, "item": {"title": "C", "payer": "k", "kind": "introduction"}},
             "plant-d": {"status": "replied", "topics": ["handled"], "item": {"title": "D", "kind": "plant_email", "plants": ["x"]}}}
    got = coming(state, [{"id": "x", "closing_date": TODAY + dt.timedelta(days=9)}], TODAY)
    assert [(str(day), what[:12]) for day, what in got] == [(d(2), "Ask the buye"), (d(3), "A asked to b"), (d(5), "Fee due from"), (d(9), "A closes, an")]


def test_how_long_answers_take():
    from dealflow.replies import answer_times, patience
    row = lambda n, **x: {"status": "replied", "sent_on": "2026-12-01", "replied_on": f"2026-12-{1 + n:02}", "item": {"kind": "plant_email"}, **x}
    few = {str(n): row(n) for n in range(3)}
    assert patience(few) == "" and answer_times(few) == [0, 1, 2]
    quick = {str(n): row(n % 4) for n in range(12)}
    assert "sooner" in patience(quick)
    assert "3 came after" in patience({**quick, **{f"x{n}": row(12) for n in range(3)}})


BUYER = {"kind": "buyer_terms", "to": "bo@king.example", "id": "terms-king", "title": "King", "companies": ["King Surplus"], "payer": "king", "body": "x"}


def test_a_buyer_is_asked_only_for_what_its_terms_leave_open():
    from dealflow.answers import draft_answer, fee_gaps
    got = draft_answer("We pay 5% of the purchase price.", BUYER)
    assert "When you pay it" in got["answer"] and "calculated on" not in got["answer"] and "Wait for it" in got["note"]
    more = draft_answer("We pay the 5% within 30 days. Leads are credited to you for 12 months, and public closings qualify.", BUYER, earlier="We pay 5% of the purchase price.")
    assert "covers everything" in more["answer"] and "answered every question" in more["note"]
    assert "that a publicly announced closing counts" in fee_gaps("Is the closing public?")  # a question isn't an answer
    assert not draft_answer("We pay 5%. Please sign the attached contract.", BUYER)["answer"]
    assert "fee terms" not in draft_answer("We don't pay finder's fees, only 5% to staff.", BUYER)["topics"]


def test_every_reply_is_kept_and_changed_terms_are_pointed_out():
    from dealflow.inbox import changes
    mail = lambda n, day, body: {"id": "t", "messages": [{"id": f"m{n}", "sender": "bo@king.example", "date": f"2026-12-{day}T10:00:00Z", "subject": "Re: fee", "plaintextBody": body}]}
    state = {"terms-king": {"status": "sent", "sent_on": "2026-12-20", "thread": "t", "item": BUYER}}
    out, _ = changes([mail(1, 22, "We pay 5% of the purchase price.")], state, dt.date(2026, 12, 22))
    state["terms-king"].update(out["terms-king"])
    out, look = changes([mail(2, 24, "Sorry, we pay 3% within 30 days.")], state, dt.date(2026, 12, 24))
    state["terms-king"].update(out["terms-king"])
    row = state["terms-king"]
    assert [x["on"] for x in row["log"]] == ["2026-12-22", "2026-12-24"] and row["terms"].startswith("Sorry, we pay 3%") and "5%" in row["terms"]
    assert any("now say 3%, and before it was 5%" in x for x in look)


def test_proof_of_an_introduction():
    from dealflow import health, proof
    state = {"terms-king": {"status": "agreed", "sent_on": "2026-12-01", "terms": "We pay 5%.", "log": [{"on": "2026-12-02", "said": "We pay 5%."}], "item": BUYER},
             "names-1-plant-a": {"status": "agreed", "sent_on": "2026-12-05", "said": "Yes, fine", "replied_on": "2026-12-06", "item": {"parent": "plant-a", "buyers": ["king"], "companies": ["Acme Foods"]}},
             "lead-king-plant-a": {"status": "sent", "sent_on": "2026-12-07", "thread": "abc", "item": {"title": "Introduce", "payer": "king", "parent": "plant-a", "companies": ["Acme Foods"], "to": "bo@king.example", "subject": "Lead", "body": "Here is a lead"}},
             "credit-lead-king-plant-a": {"status": "replied", "sent_on": "2026-12-12", "log": [{"on": "2026-12-13", "said": "Yes, credited to you"}], "item": {"subject": "Please confirm", "companies": ["Acme Foods"]}}}
    assert proof.find(state, "Acme Foods") == proof.find(state, "King Surplus") == ["lead-king-plant-a"] and not proof.find(state, "Other")
    text = proof.build(state, "lead-king-plant-a")
    order = [text.index(x) for x in ("We pay 5%", "Yes, fine", "Here is a lead", "Yes, credited to you")]
    assert order == sorted(order) and "Not on file: king's written confirmation" in text
    assert "never stated" in " ".join(line for _, lines in health.warnings({"terms-king": state["terms-king"]}, [], dt.date(2026, 12, 8)) for line in lines)


@pytest.mark.parametrize("said, day", [
    ("Everything must be out by February 15.", "2027-02-15"),
    ("The building has to be empty by the end of January", "2027-01-31"),
    ("Our lease ends March 31, 2027.", "2027-03-31"),
    ("It needs to be removed by 1/20", "2027-01-20"),
    ("I am out of the office until January 5", None),
    ("We may sell the press in March", None),
    ("Does it have to be out by March 1?", "2027-03-01"),
    ("The lease isn't up until May 1. No rush.", None),
])
def test_when_the_machines_must_be_out(said, day):
    from dealflow.answers import out_by
    assert str(out_by(said, dt.date(2026, 12, 31))) == str(day)


def test_partners_are_asked_for_missing_terms_too():
    from dealflow.answers import draft_answer
    lane = {"kind": "lane_email", "role": "payer", "lane": "Energy", "to": "a@b.com", "id": "x"}
    got = draft_answer("Yes, you can take part. We pay 15%.", lane)["answer"]
    assert "calculated on\n" in got and "public" not in got and "the seller" not in got


def test_one_deal_through_the_inbox_to_a_paid_fee(leads):
    """Every reply goes through the real reader and every item comes from the real queue."""
    from dealflow import agenda, health, money, proof, quality
    from dealflow.inbox import changes
    state, day = {}, TODAY

    def send(prefix, when):
        item = next(i for i in build(*leads, state, [], when)[0] if i["id"].startswith(prefix))
        state[item["id"]] = {"status": "sent", "sent_on": str(when), "thread": "t-" + item["id"], "item": item}
        return item["id"]

    def answer(key, when, body, who):
        mail = {"id": f"{key}{when}", "sender": who, "subject": "Re: x", "date": f"{when}T15:00:00Z", "plaintextBody": body, "labelIds": ["INBOX"]}
        for k, fields in changes([{"id": state[key]["thread"], "messages": [mail]}], state, when)[0].items():
            state[k].update(fields)
        return state[key]
    at = lambda n: day + dt.timedelta(days=n)
    buyer, seller = send("terms-king", day), send(JL, day)
    king = state[buyer]["item"]["to"]
    first = answer(buyer, at(1), "We pay 5% of what we pay the seller.", king)
    assert "When you pay it" in first["answer"]
    assert "covers everything" in answer(buyer, at(2), "Within 30 days of closing. Leads stay credited to you for 12 months. Public closings qualify.", king)["answer"]
    state[buyer]["status"] = "agreed"
    got = answer(seller, at(1), "Yes, we want to sell.\n- 2015 Haas VF-2 mill, runs\n- 2012 Amada press brake\nIt must be out by March 1.\n\nThanks,\nJo Hall, Plant Manager", "jo@jlclark.com")
    assert got["out_by"] == f"{at(1).year + (at(1).month > 3)}-03-01" and "Haas" in got["equipment"] and got["signed"].startswith("Jo Hall")
    state[seller]["status"] = "agreed"
    names = send("names-1-", at(2))
    assert "press Seller said yes" in answer(names, at(3), "Yes, that's fine.", "jo@jlclark.com")["note"]
    state[names]["status"] = "agreed"
    if reg := next((i["id"] for i in build(*leads, state, [], at(3))[0] if i["id"].startswith("register-")), None):
        send(reg, at(3))
        state[reg]["status"] = "agreed"
    lead = send("lead-", at(4))
    assert "Must be out of the building by: March 1" in state[lead]["item"]["body"] and "Haas" in state[lead]["item"]["body"]
    answer(lead, at(5), "New to us, credited to you.", king)
    state[lead]["status"] = "agreed"
    assert any("must be out" in what for _, what in agenda.coming(state, [], at(5), 90))
    status = send("status-1-", at(26))
    assert answer(status, at(27), "We bought both machines on January 20.", king)["outcome"] == "sold"
    state[lead].update(sold_on=str(at(25)), fee=5000)
    assert money.ledger(state, at(27))[0]["stage"] == "owed" and money.ledger(state, at(80))[0]["stage"] == "overdue"
    state[lead]["status"] = "won"
    assert "1 fee paid (100%)" in quality.funnel_text(state) and "Not on file: nothing is missing" in proof.build(state, lead)
    assert not any(lead in str(w) for w in health.warnings(state, [], at(30)))


def test_a_machine_list_alone_does_not_approve_the_buyers():
    from dealflow.answers import draft_answer
    said = "- 2015 Haas VF-2 mill\n- 2012 Amada press brake"
    ask = {"kind": "plant_email", "to": "a@b.com", "id": "names-1-plant-a", "buyer_names": {"king": "King Surplus"}}
    assert "approved" not in draft_answer(said, ask)["topics"] and "yes" in draft_answer(said, {**ask, "id": "plant-a"})["topics"]


def test_early_closings_come_before_last_minute_ones(leads):
    from dealflow.match import score
    at = lambda days, notice="": score(dict(leads[0][0], closing_date=TODAY + dt.timedelta(days=days), notice_date=notice), TODAY)[0]
    assert at(60) > at(200) > at(10) > at(-10) > at(-60)
    assert at(60, str(TODAY - dt.timedelta(days=5))) > at(60, str(TODAY - dt.timedelta(days=90))) == at(60, "not a date")


def test_timing_and_holds_that_come_back(leads):
    from dealflow.quality import holds_to_review, timing
    make = lambda days, hold="", checked="2026-12-20": dict(leads[0][0], closing_date=TODAY + dt.timedelta(days=days), hold=hold, checked_at=checked)
    plants = [make(5, "an equipment auction is already listed"), make(5), make(60), make(60, "a dealer already sold its equipment"), make(-9, "owner may sell the whole business, so check first")]
    assert timing(plants, TODAY) == [("closed already", 1, 0), ("closes within 30 days", 2, 1), ("closes in 31 to 120 days", 2, 1)]
    due = lambda hold, when: bool(holds_to_review([make(5, hold)], when))
    january = "being sold as a going business; look again after January"
    assert not due(january, dt.date(2027, 1, 31)) and due(january, dt.date(2027, 2, 1))
    assert not due("owner may sell, so check first", dt.date(2027, 1, 5)) and due("owner may sell, so check first", dt.date(2027, 1, 12))
    assert not due("its equipment was already auctioned (Apex, December 4)", dt.date(2027, 6, 1)) and not due("", dt.date(2027, 6, 1))


@pytest.mark.parametrize("said", ["Yes, fine, but I'm not sure about King Surplus.", "Yes, but don't share it with King Surplus.", "Yes, go ahead. Please do not contact King Surplus though."])
def test_a_doubt_about_one_buyer_survives_every_other_rule(said):
    from dealflow.answers import draft_answer
    from dealflow.replies import sort_reply
    ask = {"kind": "plant_email", "to": "a@b.com", "id": "names-1-plant-a", "buyer_names": {"king": "King Surplus", "mfo": "Machine Factory Outlet"}}
    assert sort_reply("a@b.com", "Re: Buyers", said) == "person"
    assert draft_answer(said, ask).get("buyer_choices", {}).get("king") in ("no", "unclear")


WANTED = """# Equipment Wanted - Loeb Equipment
Call 773-548-4131 or sales@loeb.example
### (2) Vemag Robot 500 Vacuum Fillers
OEM: Reiser Vemag
### Okuma LB3000 Lathe
We are always looking for good presses.
### Yamato Dataweigh Combination Scale
- 1200 Main St, Troy, OH 45373
"""


def test_wanted_pages_are_read_and_matched():
    from dealflow import wanted
    ads = wanted.lines(WANTED)
    assert ads == ["(2) Vemag Robot 500 Vacuum Fillers", "Okuma LB3000 Lathe", "Yamato Dataweigh Combination Scale"]
    got = wanted.matches("- 2012 Okuma LB-3000\n- Vemag HP30 vacuum filler\n- forklift\n- (2) 40 HP air compressor\n- Okuma VTM vertical grinder", ads)
    assert got == [("2012 Okuma LB-3000", ads[1]), ("Vemag HP30 vacuum filler", ads[0])] and wanted.matches(None, ads) == []


def test_wanted_pages_are_read_weekly_and_kept_when_a_page_fails():
    from dealflow import wanted
    rows, calls = [{"name": "Loeb", "url": "https://l.example", "payer": ""}], []
    read = lambda u: calls.append(u) or WANTED
    saved, failed = wanted.refresh(rows, {}, TODAY, read)
    assert not failed and wanted.refresh(rows, saved, TODAY + dt.timedelta(days=3), read) == (saved, []) and len(calls) == 1

    def down(u):
        raise ValueError("HTTP 500")
    assert wanted.refresh(rows, saved, TODAY + dt.timedelta(days=9), down) == (saved, ["Loeb: HTTP 500"])


def test_the_sellers_own_list_brings_in_specialists(leads):
    from dealflow.match import buyers_for
    from dealflow.wants import kinds_listed
    assert kinds_listed("- 2015 Haas VF-2 mill\n- 480V switchgear\n- forklift") == {"machine_tools", "electrical"} and kinds_listed("") == set()
    plants, payers = leads
    king = next(p for p in payers if p["name"].startswith("King"))
    volt = {**king, "id": "volt", "name": "Volt Buyers", "buys": {"electrical"}, "email": "a@volt.example", "contact_url": "https://volt.example", "rules": {}, "wanted": ["Square D 480V Switchgear"]}
    clark = next(p for p in plants if p["company"].startswith("J.L."))
    assert volt not in buyers_for(clark, [volt])
    crowd = (plants, [volt, dict(king, buys={"general"})])
    other = {**clark, "id": "other", "machinery": {"electrical"}, "email": "x@other.example", "company": "Other"}
    state = {**act(crowd, JL, "agreed"), **act(([other], [volt]), "terms-volt", "agreed")}
    names = lambda: [b for i in build(*crowd, state, [], TODAY)[0] if i["id"].startswith("names-") for b in i["buyers"]]
    assert "volt" not in names()
    state[JL]["equipment"] = "- Square D 480V switchgear"
    assert "volt" in names()
    approve(build(*crowd, state, [], TODAY)[0], state)
    (lead,) = [i for i in build(*crowd, state, [], TODAY)[0] if i["id"].startswith("lead-volt")]
    assert any("publicly ask for" in w for w in lead["why"])


def test_buyers_and_agreed_sellers_get_one_reminder(leads):
    ask = next(i for i in build(*leads, {}, [], TODAY)[0] if i["kind"] == "buyer_terms")
    state = {ask["id"]: {"status": "sent", "sent_on": str(TODAY), "thread": "t1", "item": ask}}
    on = lambda n, st=state, no=(): ids(build(*leads, st, list(no), TODAY + dt.timedelta(days=n))[0])
    key = "followup-" + ask["id"]
    assert key not in on(6) and "finder's fee" in on(7)[key]["body"]
    assert key not in on(7, no=[ask["to"]]) and key not in on(7, {ask["id"]: {**state[ask["id"]], "status": "replied"}})
    me, auto = {"name": "Pat Example", "address": "1 Main St, Town, PA 10000"}, {"on": True}
    later = TODAY + dt.timedelta(days=7)
    (sent,) = [m for m in outbox(list(on(7).values()), state, me, auto, [], later)[0] if m["id"] == key]
    assert sent["thread"] == "t1" and sent["subject"].startswith("Re: ")
    state[key] = {**sent["claim"], "status": "sent"}
    assert not [k for k in on(30) if k.startswith("followup-") and ask["id"] in k]


def test_a_seller_who_agreed_is_reminded_to_approve_the_buyers(leads):
    state = act(leads, JL, "agreed")
    king = next(p for p in leads[1] if p["name"].startswith("King"))
    state["terms-" + king["id"]] = {"status": "agreed", "item": {"kind": "buyer_terms", "to": king["email"], "companies": [king["name"]], "title": king["name"]}}
    naming = next(i for i in build(*leads, state, [], TODAY)[0] if i["id"].startswith("names-"))
    state[naming["id"]] = {"status": "sent", "sent_on": str(TODAY), "thread": "t2", "item": naming}
    on = lambda n: ids(build(*leads, state, [], TODAY + dt.timedelta(days=n))[0])
    key = "followup-" + naming["id"]
    assert key not in on(2)
    item = on(3)[key]
    assert "King Surplus" in item["body"] and "haven't shared anything" in item["body"] and item["score"] == 298
    me, auto = {"name": "Pat Example", "address": "1 Main St, Town, PA 10000"}, {"on": True}
    assert key not in {m["id"] for m in outbox([item], state, me, auto, [], TODAY + dt.timedelta(days=3))[0]}  # the person sends it
    from dealflow.inbox import changes
    state[key] = {"status": "sent", "sent_on": str(TODAY + dt.timedelta(days=3)), "thread": "t2", "item": item}
    mail = [{"id": "t2", "messages": [{"id": "m1", "sender": item["to"], "date": "2027-01-04", "subject": "Re: x", "plaintextBody": "Yes, that's fine."}]}]
    got, _ = changes(mail, state, TODAY + dt.timedelta(days=4))
    assert naming["id"] in got and key not in got
    state[naming["id"]]["status"] = "agreed"
    del state[key]
    assert key not in on(3)


def test_dealers_the_seller_already_knows_are_left_out(leads):
    from dealflow.seller import talking_to
    firms = [{"id": n.split()[0].lower().strip(","), "name": n} for n in ("King Surplus", "EquipNet, Inc.", "First Place Machinery", "Machine Factory Outlet Inc. (MFO)", "Liberty Machinery", "World Equipment Source")]
    talks = lambda t: set(talking_to({"said": t}, firms))
    assert talks("Yes. We already spoke with King Surplus and EquipNet.") == {"king", "equipnet"}
    assert talks("Dealers so far: MFO, first place machinery") == {"machine", "first"}
    assert not talks("First, the world is changing. The machine list is attached. We value liberty.")
    assert not talks("We haven't talked to King Surplus. I'd like to meet EquipNet. Do you know Liberty Machinery?")
    king = next(p for p in leads[1] if p["name"].startswith("King"))
    state = {**act(leads, JL, "agreed"), "terms-" + king["id"]: {"status": "agreed", "item": {"kind": "buyer_terms", "to": king["email"], "companies": [king["name"]], "title": king["name"]}}}
    named = lambda: [b for i in build(*leads, state, [], TODAY)[0] if i["id"].startswith("names-") for b in i["buyers"]]
    assert king["id"] in named()
    state[JL]["said"] = "We already talk to King Surplus."
    held = build(*leads, state, [], TODAY)[1]
    assert king["id"] not in named() and any("already talks to them" in h["reason"] and "King Surplus" in h["reason"] for h in held)
    state[JL]["allow"] = king["id"]
    assert king["id"] in named()


def test_leases_and_photos_reach_the_buyer():
    from dealflow.drafts import buyer_lead
    from dealflow.seller import claims, photos
    s = {"said": "It all runs.", "log": [{"on": "2026-12-28", "said": "The Haas is leased from DLL. The building is leased too. Is a loan a problem?\nPhotos: https://www.dropbox.com/s/abc/x?dl=0. Also https://evil.example/x"}, {"on": "2026-12-29", "said": "It all runs."}]}
    assert claims(s) == ["The Haas is leased from DLL."] and photos(s) == ["https://www.dropbox.com/s/abc/x?dl=0"]
    plant = {"company": "Acme", "city": "Troy", "state": "OH", "product": "parts", "source_url": "https://x.example"}
    body = buyer_lead({}, [plant], "a@acme.example", "- Haas", "Jo", None, claims(s), photos(s))[1]
    assert "in the seller's words: The Haas is leased from DLL." in body and "Photos from the seller: https://www.dropbox.com" in body
    assert "Leases" not in buyer_lead({}, [plant], "a@acme.example")[1]


def test_the_seller_reveals_a_sale_the_buyer_never_reported(leads):
    from dealflow import proof
    from dealflow.answers import draft_answer
    from dealflow.health import warnings
    from dealflow.inbox import changes
    from dealflow.seller import report
    king = next(p for p in leads[1] if p["name"].startswith("King"))
    state = act(leads, JL, "agreed")
    lead = {"id": f"lead-{king['id']}-{JL}", "kind": "introduction", "title": "Introduce JL to King Surplus", "to": king["email"], "phone": "", "source": "https://x.example", "plants": state[JL]["item"]["plants"],
            "companies": state[JL]["item"]["companies"], "payer": king["id"], "parent": JL, "body": "b", "subject": "s"}
    state[lead["id"]] = {"status": "agreed", "sent_on": str(TODAY), "item": lead}
    on = lambda n: ids(build(*leads, state, [], TODAY + dt.timedelta(days=n))[0])
    key = f"asked-1-{JL}"
    assert key not in on(27)
    ask = on(28)[key]
    assert ask["to"] == state[JL]["item"]["to"] and "introduced you to King Surplus" in ask["body"]
    me, auto = {"name": "Pat Example", "address": "1 Main St, Town, PA 10000"}, {"on": True}
    assert outbox([{**ask}], state, me, auto, [], TODAY + dt.timedelta(days=28))[0] == []  # the person sends it
    then = TODAY + dt.timedelta(days=28)
    state[key] = {"status": "sent", "sent_on": str(then), "thread": "t9", "item": ask}
    mail = [{"id": "t9", "messages": [{"id": "m9", "sender": ask["to"], "date": "2027-01-27", "subject": "Re: x", "plaintextBody": "King bought the two presses last week. Thanks!"}]}]
    got, _ = changes(mail, state, then + dt.timedelta(days=2))
    assert got[key]["sold_to"] == king["id"] and "comes with the next daily run" in got[key]["note"]
    state[key].update(got[key])
    claim = on(31)[f"claim-{lead['id']}"]
    assert claim["to"] == king["email"] and "bought equipment" in claim["body"] and f"asked-2-{JL}" not in on(85)
    assert any("says it sold to them" in w for _, ws in warnings(state, leads[0], then) for w in ws)
    assert "King bought the two presses" in proof.build(state, lead["id"], leads[1])
    state[lead["id"]]["sold_on"] = str(then)
    assert f"claim-{lead['id']}" not in on(31)
    named = {"king": "King Surplus", "mfo": "Machine Factory Outlet Inc. (MFO)"}
    assert report("We haven't sold anything. Did King buy?", named) == {} and report("Sold it all to a local shop.", named)["sold_to"] == ""
    assert report("They bought the lathe", {"king": "King Surplus"})["sold_to"] == "king" and report("They bought the lathe", named)["sold_to"] == ""
    assert not draft_answer("Nobody has called us yet.", ask)["answer"]


def test_a_no_to_the_check_in_is_the_sellers_no():
    from dealflow.queue import Blocklist
    row = lambda key: {key: {"status": "opted_out", "item": {"id": key, "kind": "introduction", "to": "a@x.example", "companies": ["Acme Foods"], "plants": ["acme"]}}}
    assert Blocklist([], row("asked-1-plant-a")).hits(companies=["Acme Foods"]) and not Blocklist([], row("lead-king-plant-a")).hits(companies=["Acme Foods"])


SELLER_REPLIES = {  # what a seller might write: (topics that must be there, words the answer must or must not have)
    "We already have two offers but would like to compare.": ({"yes"}, "rough list"),
    "We're keeping the first shift running until March and selling the rest.": ({"yes"}, "rough list"),
    "Some of it is moving to our Ohio plant, the rest will be sold.": ({"yes"}, "rough list"),
    "Our corporate office in Chicago makes these decisions.": ({"hq"}, "!rough list"),
    "We have a bankruptcy trustee handling the assets.": ({"in charge"}, "!rough list"),
    "We only sell to employees first, then outside.": ({"first pick"}, "!rough list"),
    "Not sure what we're doing yet with the equipment.": ({"undecided"}, "!rough list"),
    "Not sure on the years, but there are 3 Haas mills and a lathe.": ({"yes"}, "Thank you for the list"),
    "Sure. Attached is our asset list.": ({"yes"}, "Thank you for the list"),
    "How do the buyers pay? Wire?": ({"payment"}, "never hold money"),
    "Who pays for the rigging?": ({"removal"}, "agreed between you and the buyer"),
    "The equipment is under a lien, can it still be sold?": ({"liens"}, "can't give legal advice"),
    "What happens after I send you the list?": ({"next step"}, "say yes or no to each"),
    "Everything is being shipped to Mexico.": ({"handled"}, "leave it there"),
    "We've got a guy for that.": ({"handled"}, "leave it there"),
    "Can you make an offer?": ({"offer"}, "not the buyer"),
    "Please send your request to procurement@acme.example": ({"referral"}, "write to them directly"),
}
BUYER_REPLIES = {
    "Our terms are on the website.": ({"site terms"}, "How long a lead stays credited"),
    "We'd need to know who the seller is first.": ({"seller first"}, "fee terms in writing"),
    "We only pay for leads we don't already know about.": ({"only new"}, "drop my claim"),
    "We already get all WARN notices ourselves.": ({"public"}, "Would a lead like that count"),
    "We'd split the profit 50/50 on a brokered deal.": ({"fee terms"}, "When you pay it"),
    "Yes, we pay a finders fee. Depends on the size.": ({"pays"}, "usual rate"),
    "Sounds good.": ({"leads"}, "numbered questions"),
    "We don't work with third parties.": ({"no fee"}, "leave it there"),
    "We are slow right now, not buying until spring.": ({"later"}, "around April 1"),
}


@pytest.mark.parametrize("said,want,kind", [(k, v, kind) for rows, kind in ((SELLER_REPLIES, "plant_email"), (BUYER_REPLIES, "buyer_terms")) for k, v in rows.items()])
def test_everyday_replies_get_a_fitting_answer(said, want, kind):
    from dealflow.answers import draft_answer
    from dealflow.replies import sort_reply
    assert sort_reply("Jo <jo@acme.example>", "Re: x", said) == "person"
    got = draft_answer(said, {"kind": kind, "to": "jo@acme.example", "source": "https://x.example"}, "jo@acme.example", TODAY)
    topics, words = want
    assert topics <= set(got["topics"]), got
    assert (words[1:] not in got["answer"]) if words[0] == "!" else (words in got["answer"]), got["answer"]


@pytest.mark.parametrize("said", ["Is this AI?", "Are you a real person?", "Do you have references?", "Are you insured?", "I'll need to run this by our CFO, will be in touch."])
def test_some_questions_are_left_to_the_person(said):
    from dealflow.answers import draft_answer
    got = draft_answer(said, {"kind": "plant_email", "to": "jo@acme.example", "source": "https://x.example"}, "jo@acme.example", TODAY)
    assert not got["answer"] and got["note"] != "Nothing prepared fits what they wrote."


def test_asking_to_send_the_email_elsewhere_is_no_opt_out():
    from dealflow.replies import sort_reply
    for said in ("Please send your email to purchasing@king.example", "Please resend your email to our plant manager"):
        assert sort_reply("a@king.example", "Re: x", said) == "person"
    assert sort_reply("a@king.example", "Re: x", "Please end your emails") == "no"


INTRO = {"id": "lead-k-plant-x", "kind": "introduction", "to": "jo@king.example", "title": "Introduce Acme to King", "companies": ["Acme"], "payer": "k"}
OTHER = {"id": "b2b-x", "kind": "lane_email", "lane": "B2B sales", "to": "jo@king.example", "title": "P", "companies": ["P"], "source": "https://x.example"}


@pytest.mark.parametrize("item,said,topic,words", [
    (INTRO, "Confirmed, this lead is new to us and credited to you.", "credited", "Thank you for confirming"),
    (INTRO, "Got it, thanks. We'll reach out to them today.", "received", "confirm in one line"),
    (INTRO, "We were already in talks with Acme since November.", "known", "the date you first had contact"),
    (INTRO, "We don't owe a fee on this one, we found it ourselves.", "disputed", ""),
    (INTRO, "Can you send serial numbers and photos?", "ask the seller", "ask them directly"),
    (INTRO, "They aren't answering our emails.", "no contact", "write to the seller"),
    (INTRO, "We made them an offer of $80,000.", "in talks", "When it closes"),
    (INTRO, "The deal fell through.", "passed", "better leads"),
    ({**OTHER, "role": "payer"}, "Do you have an audience or website?", "audience", "one at a time"),
    ({**OTHER, "role": "payer"}, "Our program is closed at the moment.", "closed", "leave it there"),
    ({**OTHER, "role": "payer"}, "We pay 10% of the first year contract.", "fee terms", "When you pay it"),
    ({**OTHER, "role": "source"}, "Yes, we'd be open to an introduction.", "yes", "name and work email"),
    ({**OTHER, "role": "source"}, "How much does it cost?", "cost", "You pay me nothing"),
    ({**OTHER, "role": "source"}, "We already have someone for that.", "handled", "leave it there"),
])
def test_introductions_and_other_lanes_get_answers(item, said, topic, words):
    from dealflow.answers import draft_answer
    got = draft_answer(said, item, "jo@king.example", TODAY)
    assert topic in got["topics"] and (words in got["answer"] if words else not got["answer"]), got


def test_a_buyer_asked_to_register_a_lead_is_not_sent_to_an_unnamed_seller():
    from dealflow.answers import draft_answer, nudges
    assert "contact in my introduction" not in draft_answer("Can you send photos?", {**INTRO, "id": "register-k-plant-x"}, "jo@king.example", TODAY)["answer"]
    quiet = nudges({"lead-k-plant-x": {"status": "replied", "answered_on": "2026-12-20", "topics": ["received"], "item": INTRO}}, dt.date(2026, 12, 31))
    assert "credited to me" in quiet["lead-k-plant-x"]["answer"]


def test_the_report_tells_first_emails_from_follow_ups():
    from dealflow.replies import report, steps
    row = lambda key, status, kind="plant_email", **more: {key: {"status": status, "sent_on": "2026-12-01", "item": {"kind": kind, "to": f"a@{key}.example", "title": key, "companies": [key]}, **more}}
    state = {**row("plant-a", "replied", replied_on="2026-12-03"), **row("plant-b", "agreed", replied_on="2026-12-10"), **row("plant-c", "sent"), **row("plant-d", "bounced"),
             **row("names-1-plant-b", "agreed", replied_on="2026-12-12"), **row("lead-x-plant-b", "agreed", "introduction"),
             "followup-plant-b": {"status": "sent", "sent_on": "2026-12-08", "item": {"kind": "follow_up", "to": "a@plant-b.example", "title": "f"}}}
    assert steps(state) == {"Closing plants": {"sent": 3, "bounced": 1, "first": 1, "followed up": 1, "after": 1}}
    assert "Closing plants: 2 of 3 answered, 1 of them after the follow-up (1 sent), 1 bounced" in report(state, dt.date(2026, 12, 14))


def test_a_lead_is_registered_before_the_seller_is_named():
    from dealflow.answers import draft_answer
    item = {**INTRO, "id": "register-k-plant-x"}
    say = lambda text: draft_answer(text, item, "jo@king.example", TODAY)
    assert say("Your lead is registered. Please send the company info.")["topics"] == ["registered"]
    assert say("We can't get it approved without more details.")["topics"] == ["details"]
    assert say("Which company is it?")["topics"] == ["seller first"] and "Acme" not in say("Which company is it?")["answer"]
    assert "a signed agreement" in say("Please sign the attached agreement first.")["note"]


def test_a_written_answer_is_checked_against_the_file(leads):
    from dealflow.answers import draft_answer
    from dealflow.compose import check, sheet
    state = act(leads, JL, "replied")
    state[JL].update(said="How is this different from an auction? One quoted us 15%.", note="Nothing prepared fits what they wrote.")
    text = sheet(JL, state)
    assert "different from an auction" in text and "hold no license" in text and "A rough list" in text
    end = "\n\n{{NAME}}\n{{ADDRESS}}"
    ok = "Hello,\n\nAn auction sells on a set day to the highest bidder, and the 15% you were quoted is its fee. I only introduce you to buyers. You pay me nothing, and you can turn down any offer." + end
    look = lambda words: check(words, JL, state, *leads)
    assert look(ok) == []
    for words, why in (("I've helped dozens of plants.", "past"), ("You would get $40,000.", "amount not on file"), ("King Surplus would take it.", "names King Surplus"), ("I'm a real person.", "who or what wrote it"),
                       ("My team will call.", "team"), ("Write to bob@other.example.", "address not on file"), ("See https://other.example/x", "link not on file"), ("We agree to that.", "accepts"), ("I guarantee it.", "promises"), ("word " * 180, "words, and")):
        assert any(why in x for x in look(words + end)), words
    assert any("must end with" in x for x in look("Hello, all fine."))
    state[JL]["said"] = "Please sign the attached NDA."
    assert any("person answers this one" in x for x in look(ok))
    state[JL].update(said="Are you a real person?", note="They ask whether a person or a program wrote this. Answer it yourself, truthfully.")
    assert any("this one is for the person" in x for x in look(ok))
    assert "inside the company" in draft_answer("We might have a few items. Let me talk with Bill.", {"kind": "plant_email", "to": "a@b.example"}, "a@b.example", TODAY)["note"]
    buyer = {"kind": "buyer_terms", "to": "bo@king.example", "title": "King", "companies": ["King Surplus"], "id": "terms-king", "body": "x"}
    assert any("J.L. Clark" in x for x in check("J.L. Clark has presses." + end, "terms-king", {"terms-king": {"status": "replied", "said": "Which plants?", "item": buyer}}, *leads))


def test_polite_no_in_other_words_ends_it(leads):
    from dealflow.answers import draft_answer
    item = {"kind": "plant_email", "to": "a@b.example"}
    for said in ("Thanks but we'll handle it internally.", "We appreciate the outreach but are going a different direction.", "Everything stays with the building, new tenant is taking it."):
        assert draft_answer(said, item, "a@b.example", TODAY)["topics"] == ["handled"], said
    for said in ("The cranes stay with the building. The presses are for sale.", "Some machines will be handled internally, the rest will be sold."):
        assert draft_answer(said, item, "a@b.example", TODAY)["topics"] != ["handled"], said
    buyer = {"kind": "buyer_terms", "to": "bo@king.example"}
    assert draft_answer("We buy in the southeast only.", buyer, "bo@king.example", TODAY)["topics"] == ["wants"]


def test_scout_lists_new_buyers_that_publish_a_fee():
    from dealflow import scout
    page = ("Title: Rack Co\nURL: https://www.rackco.example/\nPublished: N/A\nHighlights:\nWe buy used racking. Know of a closing? We'll pay you a finder\u2019s fee.\n\n"
            "Title: On file\nURL: https://known.example/x\nHighlights:\nWe buy presses and pay a finder's fee.\n\n"
            "Title: Broker\nURL: https://broker.example/\nHighlights:\nWe charge a finder's fee for a loan.\n\n"
            "Title: Post\nURL: https://www.linkedin.com/posts/1\nHighlights:\nWe buy used mills and pay a finder's fee.")
    payers = [{"contact_url": "https://www.known.example/contact", "source_url": "", "email": "a@known.example"}]
    found, failed = scout.find(payers, {}, 0, search=lambda q: page)
    assert [f[0] for f in found] == ["rackco.example"] and "finder's fee" in found[0][2] and not failed
    assert scout.find(payers, {"rackco.example": {}}, 0, search=lambda q: page)[0] == []
    every = len(scout.ASKS) * len(scout.KINDS)
    assert len({q for n in range(every // 6) for q in scout.queries(n)}) == every  # every search gets its turn

    def broken(q):
        raise ValueError("rate limit")
    assert len(scout.find(payers, {}, 0, search=broken)[1]) == 6


def test_racking_on_a_sellers_list_reaches_a_racking_buyer():
    from dealflow.wants import kinds_listed
    assert kinds_listed("- 40 sections of pallet racking") == {"warehouse"}
    assert kinds_listed("- Haas VF-2 mill") == {"machine_tools"}


def test_a_seller_hears_of_the_four_best_paying_buyers_first(leads):
    from dealflow import value
    assert value.stated_fee("We pay 10% of the purchase price.", 110_000) == 8000
    assert value.stated_fee("We pay 10% of our gross profit within 30 days.", 110_000) == 3000
    assert value.stated_fee("Generally 5-10% of the purchase price.", 110_000) == 4000
    assert value.stated_fee("Flat fee of $1,000 per machine.", 110_000) == 1000
    assert value.stated_fee("Up to 50% of net profits. Paid net 30.", 110_000) is None and value.stated_fee("", 110_000) is None
    plants, payers = leads
    base = next(p for p in payers if p["tier"] == "fee_published" and not p["rules"])
    buyers = [{**base, "id": f"b{n}", "name": f"Buyer {n}", "email": f"b@buyer{n}.example", "contact_url": f"https://buyer{n}.example", "source_url": f"https://buyer{n}.example", "buys": {"general"}, "rules": {}} for n in range(6)]
    state = act(leads, JL, "agreed")
    state[JL].update(equipment="- press", contact="Al, al@jlclark.example", said="Yes")
    for n, b in enumerate(buyers):
        state["terms-" + b["id"]] = {"status": "agreed", "terms": f"We pay {n + 1}% of the purchase price.", "item": {"id": "terms-" + b["id"], "kind": "buyer_terms", "to": b["email"], "title": b["name"], "companies": [b["name"]]}}
    rows, held = build(plants, buyers, state, set(), TODAY)
    ask = next(i for i in rows if i["id"].startswith("names-1-"))
    assert ask["buyers"] == ["b5", "b4", "b3", "b2"]
    assert {h["id"] for h in held if "go first" in h["reason"]} == {f"lead-b1-{JL}", f"lead-b0-{JL}"}
    state[ask["id"]] = {"status": "agreed", "sent_on": "2026-01-01", "answered_on": "2026-01-02", "buyer_choices": {"b5": "no"}, "item": ask}
    rows, _ = build(plants, buyers, state, set(), TODAY)
    assert next(i for i in rows if i["id"].startswith("names-2-"))["buyers"] == ["b1"]  # one said no, so one takes its place


def test_a_buyer_gets_two_new_leads_a_day_and_a_silent_one_gives_up_its_place(leads):
    import datetime as dt
    plants, payers = leads
    base = next(p for p in payers if p["tier"] == "fee_published" and not p["rules"])
    buyers = [{**base, "id": f"b{n}", "name": f"Buyer {n}", "email": f"b@buyer{n}.example", "contact_url": f"https://buyer{n}.example", "source_url": f"https://buyer{n}.example", "buys": {"general"}, "rules": {}} for n in range(5)]
    terms = {"terms-" + b["id"]: {"status": "agreed", "terms": f"We pay {9 - n}% of the purchase price.", "item": {"id": "terms-" + b["id"], "kind": "buyer_terms", "to": b["email"], "title": b["name"], "companies": [b["name"]]}} for n, b in enumerate(buyers)}
    rows, _ = build(plants, buyers, {}, set(), TODAY)
    sellers = [i for i in rows if i["kind"] == "plant_email"][:3]
    assert len(sellers) == 3
    state = dict(terms)
    for i in sellers:
        state[i["id"]] = {"status": "agreed", "sent_on": "2026-01-01", "equipment": "- press", "contact": "Al, al@x.example", "said": "Yes", "item": i}
        state[f"names-1-{i['id']}"] = {"status": "agreed", "sent_on": "2026-01-02", "answered_on": "2026-01-03", "item": {"id": f"names-1-{i['id']}", "kind": "plant_email", "to": i["to"], "parent": i["id"], "buyers": ["b0"], "companies": i["companies"], "plants": i["plants"]}}
    rows, held = build(plants, buyers[:1], state, set(), TODAY)
    assert sum(i["id"].startswith("lead-b0-") for i in rows) == 2
    assert sum("follows tomorrow" in h["reason"] for h in held) == 1

    key = sellers[0]["id"]
    state = {**terms, key: state[key], f"names-1-{key}": state[f"names-1-{key}"]}
    state[f"names-1-{key}"]["item"]["buyers"] = ["b0", "b1", "b2", "b3"]
    for b in ("b0", "b1", "b2", "b3"):
        state[f"lead-{b}-{key}"] = {"status": "sent", "sent_on": str(TODAY - dt.timedelta(days=5)), "item": {"id": f"lead-{b}-{key}", "title": "x", "source": "", "phone": "", "kind": "introduction", "to": f"b@buyer{b[1]}.example", "payer": b, "parent": key, "companies": sellers[0]["companies"], "plants": sellers[0]["plants"]}}
    assert not [i for i in build(plants, buyers, state, set(), TODAY)[0] if i["id"].startswith("names-")]
    state[f"lead-b2-{key}"]["sent_on"] = str(TODAY - dt.timedelta(days=15))
    assert [i["buyers"] for i in build(plants, buyers, state, set(), TODAY)[0] if i["id"].startswith("names-2-")] == [["b4"]]


def test_a_search_result_with_an_odd_line_separator_is_read_whole():
    import json
    from dealflow.reader import parse_search
    raw = "event: message\r\ndata: " + json.dumps({"result": {"content": [{"type": "text", "text": "one\u2028two\x85three"}]}}, ensure_ascii=False) + "\r\n\r\n"
    assert parse_search(raw) == "one\u2028two\x85three"


def test_reactions_to_an_introduction_in_other_words():
    from dealflow.answers import buyer_choices, draft_answer
    lead = {"id": "lead-k-plant-x", "kind": "introduction", "to": "bo@king.example", "companies": ["Acme"]}
    read = lambda said: draft_answer(said, lead, "bo@king.example", TODAY)
    for said in ("They went with someone else.", "This is outside our territory.", "Not interested, too much junk."):
        assert read(said).get("outcome") == "passed", said
    for said in ("We are still interested.", "They haven't gone with someone else yet.", "Has it gone with someone else?"):
        assert not read(said).get("outcome"), said
    assert read("We looked at it and will bid next week.")["topics"] == ["in talks"]
    cheaper = read("Our fee on this would be 3% not 5% because it was public.")
    assert cheaper["topics"] == ["disputed"] and not cheaper["answer"]
    named = {"a": "King Surplus", "b": "EquipNet, Inc."}
    assert buyer_choices("No to both.", named) == {"a": "no", "b": "no"}
    assert buyer_choices("No to both for now, but EquipNet is fine in March.", named) != {"a": "no", "b": "no"}


def test_a_lead_lost_to_another_buyer_is_not_held_against_the_buyer():
    from dealflow.money import passes
    row = lambda words: {"outcome": "passed", "outcome_words": words, "item": {"payer": "k", "machinery": ["plastics"]}}
    assert passes({"a": row("They went with someone else.")}, "k") == [] and len(passes({"a": row("Too old for us.")}, "k")) == 1


def test_plants_about_to_lose_their_best_moment_are_named_and_go_first(leads):
    import datetime as dt
    from dealflow.match import score
    from dealflow.plan import slipping, slipping_text
    p = next(x for x in leads[0] if x["company"].startswith("J.L. Clark"))
    at = lambda days: {**p, "hold": "", "closing_date": TODAY + dt.timedelta(days=days)}
    points = lambda days: (lambda r: r[0] if isinstance(r, tuple) else r["score"] if isinstance(r, dict) else r)(score(at(days), TODAY))
    assert points(40) > points(60) > points(20)
    assert [x[1] for x in slipping([at(40)], {}, TODAY)] == [p["company"]] and "best written to by" in slipping_text(slipping([at(40)], {}, TODAY))
    assert slipping([at(60)], {}, TODAY) == slipping([at(20)], {}, TODAY) == []
    assert slipping([at(40)], {JL: {"status": "sent", "item": {"plants": [p["id"]]}}}, TODAY) == []
    assert slipping_text([]) == ""


def test_sensitive_and_second_hand_replies_are_read_right():
    from dealflow.answers import CLOSED, draft_answer, fee_gaps
    seller, buyer = {"kind": "plant_email", "to": "a@b.example"}, {"kind": "buyer_terms", "to": "bo@king.example"}
    read = lambda said, item=seller: draft_answer(said, item, item["to"], TODAY)
    quiet = read("We're not ready to talk about this, employees haven't been told yet.")
    assert quiet["topics"] == ["staff not told"] and "staff not told" in CLOSED and "list" not in quiet["answer"]
    assert read("We have two lathes for sale, but staff haven't been told, so keep it quiet.")["topics"] != ["staff not told"]
    assert read("We filed chapter 7, talk to the trustee.")["topics"] == ["in charge"]
    assert "asking someone inside" in read("I need to talk to our owner.")["note"]
    assert read("I can send a list but I need to know who you represent.")["topics"][0] == "who"
    assert read("Maybe in the spring.").get("later_until", "").endswith("04-01")
    assert read("No fee but we'd give you a gift card.", buyer)["topics"] == ["no fee"]
    assert read("No fee limit. We pay 5%.", buyer)["topics"] != ["no fee"]
    gaps = fee_gaps("We pay $500 per lead at closing, and leads are good for 90 days.")
    assert gaps == ["that a publicly announced closing counts"]


def test_next_quarter_said_on_its_eve_is_not_tomorrow():
    import datetime as dt
    from dealflow.replies import later_on
    assert later_on("Check back next quarter.", dt.date(2026, 12, 31)) == dt.date(2027, 2, 1)
    assert later_on("Check back next quarter.", dt.date(2026, 11, 2)) == dt.date(2027, 1, 1)
