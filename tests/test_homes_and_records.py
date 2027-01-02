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


INVESTOR = {**CASH, "lane": "Companies for investors"}
MEDICAL = {**CASH, "lane": "Medical equipment"}


@pytest.mark.parametrize("said,item,topic,words", [
    ("Are you a registered broker-dealer?", INVESTOR, "license", "not a licensed broker or a registered broker-dealer"),
    ("Do you have any companies in mind?", INVESTOR, "leads", "don't have anyone ready"),
    ("Who are you?", INVESTOR, "who", "don't represent any owner"),
    ("How do you find companies?", INVESTOR, "method", "agrees to be named"),
    ("Are you licensed?", MEDICAL, "license", "don't sell medical devices"),
    ("Which facilities do you have?", MEDICAL, "leads", "haven't contacted any of them"),
    ("Do you work for the hospital?", MEDICAL, "who", "no tie to any of these facilities"),
    ("What states do you cover?", MEDICAL, "region", "anywhere in the US"),
])
def test_investors_and_medical_buyers(said, item, topic, words):
    d = draft_answer(said, item)
    assert topic in d["topics"] and words in d["answer"]


def test_a_medical_buyer_is_never_told_the_facility_said_yes():
    assert "after they say yes" not in draft_answer("Do you have any leads?", MEDICAL)["answer"]
    assert not draft_answer("We pay 10% of what we pay the facility.", MEDICAL)["answer"]


def test_lead_search_marks_office_companies_that_wind_down():
    import datetime as dt

    from dealflow import leads
    titles = ["Clemens Construction Company winding down after 47 years", "Engineering firm closes its doors after 60 years", "Road construction to close Main Street lane",
              "Contractor files for Chapter 11, to close", "Software company shuts down, laying off 80"]
    page = "\n".join(f"Title: {t}\nURL: https://news.example/{n}" for n, t in enumerate(titles))
    found, failed = leads.find(dt.date(2027, 1, 5), [], [], search=lambda q, n: page)
    assert [t for t, _ in found] == ["Records: " + titles[n] for n in (0, 1, 4)] and not failed
    asked = {q for d in range(1, 15) for q in leads.queries(dt.date(2027, 1, d))}
    assert sum(t.split(" {")[0] in q for t in leads.OFFICES for q in asked) >= len(leads.OFFICES)
    assert all(len(leads.queries(dt.date(2027, 1, d))) == 9 for d in range(1, 8))
