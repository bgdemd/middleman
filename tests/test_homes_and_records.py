"""Prepared answers for cash buyers of houses and for closing companies asked about their records."""
import pytest

from dealflow.answers import draft_answer

CASH = {"kind": "lane_email", "lane": "Real estate wholesaling", "role": "payer", "to": "a@buyer.example", "source": "https://buyer.example"}
RECORDS = {"kind": "lane_email", "lane": "Company records", "role": "source", "to": "a@closing.example", "source": "https://news.example/closing"}


@pytest.mark.parametrize("said,topic,words", [
    ("Do you have any deals right now?", "leads", "don't have a property under contract today"),
    ("Is it under contract yet? Send me the address.", "leads", "won't send you an address"),
    ("Sure, send us what you've got.", "leads", "how you work out your top price"),
    ("Are you a licensed agent?", "license", "sign as the buyer and assign"),
    ("Can we hop on a call tomorrow?", "call", "in email"),
    ("We don't take assignments.", "no fee", "leave it there"),
])
def test_cash_buyers(said, topic, words):
    d = draft_answer(said, CASH)
    assert topic in d["topics"] and words in d["answer"]


def test_a_cash_buyer_who_states_rules_is_flagged_for_the_person():
    d = draft_answer("We pay 70% of repaired value less repairs, and yes we take assignments in 77021.", CASH)
    assert "buying rules" in d["note"] and "county records" in d["answer"] and "zip codes" not in d["answer"]  # only what is still open is asked
    assert not draft_answer("Please sign the attached contract.", CASH)["answer"]


@pytest.mark.parametrize("said,topic,words", [
    ("Yes, I'd be interested. Tell me more.", "yes", "may I give them your name"),
    ("How much would they pay?", "worth", "don't know what they would offer"),
    ("What's in it for you?", "cost", "may pay me a referral reward"),
    ("We have privacy concerns about customer data.", "private", "You decide what is included"),
    ("How did you hear about us?", "source", "https://news.example/closing"),
    ("Who are you?", "who", "never see or hold your records"),
])
def test_closing_companies(said, topic, words):
    d = draft_answer(said, RECORDS)
    assert topic in d["topics"] and words in d["answer"] and "may I give them your name" in d["answer"]


def test_a_company_that_cannot_share_is_left_alone():
    d = draft_answer("We are not able to share any records.", RECORDS)
    assert d["topics"] == ["handled"] and "may I" not in d["answer"]
    assert not draft_answer("Our lawyer will need to review this.", RECORDS)["answer"]
