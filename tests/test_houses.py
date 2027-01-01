"""Real estate wholesaling: reading a buyer's answer, the price limit, and what must be on file first."""
import datetime as dt
import json
import re
from argparse import Namespace
from pathlib import Path

import pytest

from dealflow import drafts, houses
from dealflow.answers import draft_answer
from dealflow.lanes import load_lanes
from dealflow.queue import build

BUYER = {"kind": "lane_email", "lane": houses.LANE, "role": "payer", "to": "info@buyer.com"}
DAY = dt.date(2027, 2, 1)
DEAL = {"address": "1 Test Street, Houston", "state": "TX", "asking": 220_000, "repaired_value": 300_000, "repairs": 45_000, "buyer_percent": 70, "fee": 10_000,
        "comps": ["3 Test Street, 2027-01-04, $301,000", "5 Test Street, 2026-12-10, $305,000", "9 Test Street, 2026-11-20, $299,000"],
        "contract_price": 155_000, "signed_on": "2027-01-28", "assignment_allowed": True, "marketing_allowed": True, "owner_told_on": "2027-01-27",
        "cancel_by": "2027-02-12", "deposit": 1000, "loss_capped": True, "title_company": "Test Title"}


def test_a_buyers_answer_is_read_and_only_the_rest_is_asked():
    full = draft_answer("Yes, we take assignments with a signed contract. Harris County, 3 beds. We pay 70% of ARV less repairs.", BUYER)
    assert full["topics"] == ["assignment", "area", "price"] and "70%" in full["note"] and "Terms confirmed" in full["note"]
    assert "county records" in full["answer"] and "deposit" in full["answer"] and "zip codes" not in full["answer"]
    part = draft_answer("Assignments are fine. $5k EMD.", BUYER)
    assert "zip codes" in part["answer"] and "Wait for the rest" in part["note"]
    assert draft_answer("10% deposit please, greater than 1,000 sq ft", BUYER)["topics"] == ["deposit"]


def test_buyers_who_cannot_work_with_us_are_told_apart():
    for no in ("We don't take assignments.", "Sorry, no assignments."):
        assert draft_answer(no, BUYER)["topics"] == ["no fee"], no
    for yes in ("We don't mind assignments.", "No problem with assignments", "Assignments are not a problem"):
        assert draft_answer(yes, BUYER)["topics"] == ["assignment"], yes
    assert "don't want houses listed" in draft_answer("We assign all the time, but off-market only. Houston, 70% of ARV.", BUYER)["note"]


def test_paperwork_and_unclear_answers_stay_with_the_person():
    for text in ("Please send your W-9 and bank details", "Sign the attached NDA first. We take assignments.", "Interesting."):
        r = draft_answer(text, BUYER)
        assert not r["answer"] and r["note"], text
    both = draft_answer("We take assignments in Houston at 70% of ARV. Do you have any deals? Are you licensed?", BUYER)
    assert {"price", "leads", "license"} <= set(both["topics"]) and "under contract today" in both["answer"] and "recent" not in both["answer"] and "county records" in both["answer"]


def test_price_limit():
    assert houses.top_offer(300_000, 70, 45_000, 10_000) == {"buyer_pays": 165_000, "offer": 155_000, "capped": False}
    assert houses.top_offer(300_000, 70, 45_000, 10_000, asking=180_000)["offer"] == 135_000
    assert houses.top_offer(300_000, 70, 205_000, 10_000)["offer"] == 0


def test_no_buyer_hears_of_a_house_until_everything_is_on_file():
    subject, body = houses.deal_email(DEAL, DAY)
    assert "$165,000" in body and "do not hold legal title" in body and "may not be able to convey title" in body and not drafts.problems("lane_email", subject, body)
    for key in [*houses.NEED, *houses.PAPERS, "comps", "contract_price"]:
        with pytest.raises(ValueError):
            houses.deal_email({**DEAL, key: None}, DAY)
    for change in ({"state": "PA"}, {"owner_told_on": "2027-01-29"}, {"contract_price": 160_000}, {"cancel_by": "2027-01-31"}, {"repairs": 250_000}):
        with pytest.raises(ValueError):
            houses.deal_email({**DEAL, **change}, DAY)
    assert houses.deal_email({**DEAL, "deposit": 0}, DAY)


def test_the_cancel_by_date_is_never_missed():
    alerts = lambda day, **kw: houses.review({**DEAL, **kw}, day)["alerts"]
    assert not alerts(dt.date(2027, 2, 8)) and "3 days left" in alerts(dt.date(2027, 2, 9))[0] and "Ask the lawyer" in alerts(dt.date(2027, 2, 13))[0]
    assert not alerts(dt.date(2027, 2, 13), buyer_deposit_on="2027-02-10")


def test_command(tmp_path, capsys):
    from dealflow.__main__ import house_check
    f = tmp_path / "deal.json"
    f.write_text(json.dumps({"address": "1 Test Street", "state": "AZ"}))
    assert house_check(Namespace(file=f)) == 1
    out = capsys.readouterr().out
    assert "Before making an offer" in out and houses.OWNER in out


def test_the_first_emails_are_honest_short_and_wait_for_older_listings():
    items, problems = load_lanes(Path(__file__).resolve().parent.parent / "data" / "lanes")
    mine = [i for i in items if i["lane"] == houses.LANE]
    assert mine and not [p for p in problems if "wholesaling" in p]
    for i in mine:
        text = i["body"].split("{{NAME}}")[0]
        assert len(text.split()) <= 130 and text.count("?") <= 3 and "?" not in i["subject"], i["id"]
    new = {**mine[0], "id": "x", "listed_on": "2027-01-20", "seen_on": "2027-02-01"}
    for day, held in ((9, True), (10, False)):
        reasons = [h["reason"] for h in build([], [], {}, [], dt.date(2027, 2, day), [new])[1]]
        assert any("waits until 2027-02-10" in r for r in reasons) is held
    bad = re.sub("not a licensed agent", "an investor", mine[0]["body"]) + " I'm a cash buyer"
    assert len(houses.wording("payer", bad)) == 2
