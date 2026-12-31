"""Pretend months: the real queue, outbox and inbox with random answers. Nothing is sent. It looks for crashes and for writing to someone too often."""
import copy
import datetime as dt
import random
from collections import defaultdict

import pytest

from dealflow import agenda, answers, health, inbox, money, proof, quality
from dealflow.outbox import outbox
from dealflow.queue import CHECK_IN_DAYS, NAMES_ROUNDS, build
from test_dealflow import leads  # noqa: F401  (a fixture)
from test_workflows import BUYER_REPLIES, SELLER_REPLIES

LIST = "Yes. Here is the list:\n- 2015 Haas VF-2 mill\n- Square D 480V switchgear\nEverything runs. Contact me, Ann Lee, ann.lee@seller.example."
TERMS = "We pay 5% of the purchase price within 30 days of closing, credited for 12 months. Public closings count."
LEAD = ["Confirmed, credited to you.", "Got it, thanks.", "We already know them.", "Not a fit for us.", "We made them an offer.", "We bought two presses.", "We don't owe a fee on this one."]
CHECKS = ("credit-", "status-", "overdue-", "claim-", "asked-")


def answer(rnd, key):
    if "names-" in key:
        return rnd.choice(["Yes, that's fine.", "OK with all of them.", "Who are these companies?", "Not King Surplus, the others are fine."])
    if key.startswith("asked-"):
        return rnd.choice(["They bought the mills.", "Nobody called us.", "We sold it to a local shop."])
    if key.startswith(("lead-", "register-", *CHECKS)):
        return rnd.choice(LEAD)
    if "terms-" in key:
        return rnd.choice([TERMS] * 20 + list(BUYER_REPLIES) + ["Please remove me from your list."])
    return rnd.choice([LIST] * 20 + list(SELLER_REPLIES) + ["Unsubscribe"])


@pytest.mark.parametrize("seed", [1, 2])
def test_pretend_months(leads, seed):
    rnd, state, sent, closed = random.Random(seed), {}, [], {}
    plants, payers = leads
    payers = [{**p, "email": p["email"] or f"info@{p['id']}.example"} for p in payers]
    start = dt.date(2027, 1, 4)
    for n in range(70):
        day = start + dt.timedelta(days=n)
        today = [{**copy.deepcopy(p), "checked_at": str(day)} for p in plants]
        items, _ = build(today, payers, state, [], day)
        assert len({i["id"] for i in items}) == len(items)
        for m in outbox(items, state, {"name": "Pat Example", "address": "1 Main St, Town, PA 10000"}, {"on": True}, [], day)[0]:
            state[m["id"]] = {**m["claim"], "status": "sent", "thread": "t-" + m["id"]}
            sent.append((day, m["id"], m["to"]))
        for i in items:  # what the person sends
            by_person = i["kind"].startswith("introduction") or i["id"].startswith(("names-", "ref-", "followup-names-"))
            if by_person and i["id"] not in state and i["to"] and "[ADD" not in i["body"]:
                state[i["id"]] = {"status": "sent", "sent_on": str(day), "thread": "t-" + i["id"], "item": i}
                sent.append((day, i["id"], i["to"]))
        threads = [{"id": s["thread"], "messages": [{"id": f"{day}-{k}", "sender": s["item"]["to"], "date": str(day), "subject": "Re: x", "plaintextBody": answer(rnd, k)}]}
                   for k, s in state.items() if s["status"] == "sent" and rnd.random() < .08]
        for k, row in inbox.changes(threads, state, day)[0].items():
            state[k] = {**state[k], **row}
            if row.get("status") == "opted_out":
                closed[state[k]["item"]["to"].lower()] = day
        for k, s in state.items():  # the person presses the buttons
            topics = set(s.get("topics") or [])
            if s["status"] == "replied" and s.get("answer") and not s.get("answered_on"):
                s["answered_on"] = str(day)
                if "approved" in topics or "fee terms" in topics or "credited" in topics or s.get("equipment"):
                    s["status"] = "agreed"
        for k, row in answers.nudges(state, day).items():
            state[k].update(row)
        if n % 14 == 0:
            health.warnings(state, today, day), money.summary(state, day), agenda.coming(state, today, day), quality.funnel_text(state), quality.losses(state)
            [proof.build(state, k, payers) for k in state if k.startswith("lead-")]
    assert any(k.startswith("lead-") for k in state)  # the pretend months got as far as introductions
    assert not [x for x in sent if x[2].lower() in closed and x[0] > closed[x[2].lower()]]  # never after an opt-out
    names, checks = defaultdict(list), defaultdict(list)
    for day, key, to in sent:
        if key.startswith("names-"):
            names[key.split("-", 2)[2]].append(day)
        if key.startswith(CHECKS):
            checks[to].append((day, key))
    assert names and all(len(d) <= NAMES_ROUNDS and all((b - a).days >= 7 for a, b in zip(d, d[1:])) for d in names.values())
    for rows in checks.values():
        assert all((b[0] - a[0]).days >= (1 if b[1].startswith(("overdue-", "claim-")) else CHECK_IN_DAYS) for a, b in zip(rows, rows[1:]))


def test_a_buyer_that_stays_silent_gets_no_more_leads(leads):
    from test_dealflow import JL, TODAY, act, approve
    king = next(p for p in leads[1] if p["name"].startswith("King"))
    state = {**act(leads, JL, "agreed"), "terms-" + king["id"]: {"status": "agreed", "item": {"kind": "buyer_terms", "to": king["email"], "companies": [king["name"]], "title": king["name"]}}}
    approve(build(*leads, state, [], TODAY)[0], state)
    offered = lambda: [i["id"] for i in build(*leads, state, [], TODAY)[0] if i["id"].endswith(f"-{king['id']}-{JL}")]
    assert offered()
    old = {"kind": "introduction", "to": king["email"], "phone": "", "title": "x", "companies": ["X"], "plants": [], "payer": king["id"], "parent": "gone", "source": "https://x.example"}
    for n in range(3):
        state[f"lead-{king['id']}-old{n}"] = {"status": "sent", "sent_on": "2026-12-01", "item": {**old, "id": f"lead-{king['id']}-old{n}"}}
    assert not offered() and any("hasn't answered about the last 3 leads" in h["reason"] for h in build(*leads, state, [], TODAY)[1])
