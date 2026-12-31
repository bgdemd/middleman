"""Failures found between the first email and the fee."""
import datetime as dt
from pathlib import Path

import pytest

from dealflow import auctions, contacts, drafts, leads, paperwork
from dealflow.data import load

ROOT = Path(__file__).resolve().parent.parent


@pytest.mark.parametrize("company, city, title", [
    ("Powered by FTGU, LLC (Our Home)", "Lititz", "Our Home Snack Plant Auction - Lititz, PA"),
    ("J.L. Clark LLC", "Lancaster", "JL Clark Lancaster auction"),
    ("J.L. Clark LLC", "Lancaster", "J. L. Clark, Lancaster PA: online auction"),
    ("H.B. Fuller", "Blue Ash", "HB Fuller auction, Blue Ash"),
    ("Amy's Kitchen", "Santa Rosa", "Amy\u2019s Kitchen Santa Rosa auction"),
    ("MW Components", "Logansport", "MW Components Logansport auction"),
])
def test_auctions_are_found_under_the_name_they_use(company, city, title):
    assert auctions.hits(company, city, f"Title: {title}\nURL: https://a.com/1\n")


def test_other_companies_auctions_are_not_ours():
    page = lambda t: f"Title: {t}\nURL: https://a.com/1\n"
    assert not auctions.hits("MW Components", "Logansport", page("Machine components auction in Logansport"))
    assert not auctions.hits("Jabil (Clinton plant)", "Clinton", page("Farm auction in Clinton"))
    assert not auctions.hits("Powered by FTGU, LLC (Our Home)", "Lititz", page("Auction at our warehouse, home goods, Lititz"))


def test_a_company_named_only_with_common_words():
    pca = "Packaging Corporation of America"
    assert not leads.is_known("Sonoco to close packaging plant in Ohio, 210 jobs lost", [pca])
    assert leads.is_known("Packaging Corporation of America closes Ohio plant", [pca])
    ohio = [{"company": pca, "state": "OH"}]
    assert leads.is_known("Packaging Corporation of America closes Ohio plant", [pca], ohio) and leads.is_known("Packaging Corporation of America closes plant", [pca], ohio)
    assert not leads.is_known("Packaging Corporation of America closes Indiana plant", [pca], ohio)  # another plant
    assert contacts.own_domain("www.packagingcorp.com", pca) and not contacts.own_domain("acmepackaging.com", pca)


def plant(**more):
    return {"company": "Morgan Truck Body, LLC", "city": "Orrville", "state": "OH", "product": "printing (from company name)", "source_url": "https://a.com", "event": "closure", "sites": 1,
            "machinery": {"printing"}, "closing_date": dt.date(2027, 3, 12), **more}


def test_the_seller_is_not_named_when_registering_a_lead():
    said = "- Haas, VF-2, 2015, Morgan Truck Body, Orrville\n- Okuma LB3000, ask jo@morgancorp.com"
    body = drafts.register_lead({"source_url": "https://k.com"}, [plant()], said)[1]
    assert "Haas, VF-2, 2015" in body and "Okuma LB3000" in body
    assert not any(x in body.lower() for x in ("morgan", "orrville"))


def test_notes_to_ourselves_stay_out():
    assert "from company name" not in drafts.buyer_lead({}, [plant()], "a@b.com", "- press", "Jo")[1]


def test_two_plants_that_closed_in_different_months():
    two = [plant(), plant(city="Riverside", state="CA", closing_date=dt.date(2027, 1, 18))]
    assert "due to end by March" in drafts.plant_intro(two, dt.date(2027, 3, 30))[1]
    assert "due to end in March" in drafts.plant_intro(two[:1], dt.date(2027, 3, 30))[1]


def test_an_agreement_always_names_a_fee():
    with pytest.raises(TypeError):
        paperwork.agreement("Me", "Boggs Equipment")
    assert "pays Finder 5% of the price" in paperwork.agreement("Me", "Boggs Equipment", "5% of the price")


def test_firms_whose_fee_is_for_auctions_wait_for_the_legal_check():
    payers = {p["name"]: p for p in load(ROOT / "data")[1]}
    assert payers["Machinery Network"]["rules"]["auction"] and not payers["Machinery Network"]["rules"].get("legal_ok")
