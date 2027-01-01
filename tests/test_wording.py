import json
from pathlib import Path

from dealflow import wording
from dealflow.drafts import OPT_OUT, SIGN, buyer_ask, buyer_terms, problems

ROOT = Path(__file__).resolve().parent.parent
BUYER = {"name": "King", "source_url": "https://king.example/finders", "buys": {"food"}}
body = lambda text: "Hello,\n\n" + text + SIGN + OPT_OUT


def test_signature_and_opt_out_are_not_counted():
    assert wording.check("Equipment at your Troy, OH facility", body("Could you pass this on?")) == []


def test_each_fault_is_named():
    faults = wording.check("Any machines?", body("Our proprietary offer. " + "word " * 140 + "\n1. One? Or two?\n2. Two?\n3. Three?\nAnd four?"))
    assert len(faults) == 4 and "asks 4 things" in " ".join(faults) and "proprietary" in " ".join(faults)
    assert wording.check("Hello", body("I buy machines.")) == ["asks nothing, so there is nothing to answer"]


def test_a_link_is_not_a_word_and_a_passing_request_counts():
    assert not wording.check("Machines", body("word " * 124 + "https://a.example/?p=1 c?"))
    assert not wording.check("Machines", body("If you have any, please send me the name of the right person."))


def test_first_emails_to_buyers_stay_short_and_honest():
    for subject, text in (buyer_terms(BUYER), buyer_ask(BUYER)):
        assert not wording.check(subject, text) and not problems("buyer_terms", subject, text)
        assert "public closing notices" in text and "finder" in text and "regions" in text


def test_the_best_paying_referral_kinds_fit():
    for name in ("company-finder", "big-referrals"):
        for i in json.loads((ROOT / "data" / "lanes" / f"{name}.json").read_text(encoding="utf-8"))["items"]:
            assert not wording.check(i["subject"], i["body"]), i["key"]


def test_a_question_mark_in_a_link_is_not_a_question():
    assert wording.asks("See https://a.example/?p=1). One?\n1. Two?") == 2


def test_only_first_emails_are_reviewed():
    long = {"subject": "x", "body": body("word " * 200 + "?")}
    assert len(wording.review([dict(long, kind="plant_email"), dict(long, kind="follow_up"), dict(long, kind="introduction")])) == 1
