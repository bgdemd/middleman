"""Company records: buyers' fee rules, who fits whom, and answers to owners."""
from pathlib import Path

import pytest

from dealflow import records
from dealflow.answers import draft_answer
from dealflow.drafts import problems

ROOT = Path(__file__).resolve().parent.parent
BUYERS = {b["name"]: b for b in records.load_buyers(ROOT / "data")["buyers"]}
ITEM = {"kind": "lane_email", "lane": "Company records", "role": "source", "to": "info@acme.com", "source": "https://example.com"}


@pytest.mark.parametrize("name, licence, fee", [
    ("SourceX", 99999, 0), ("SourceX", 100000, 55000), ("SourceX", 1000000, 150000),  # its own examples
    ("micro1", 100000, 7500), ("micro1", 199999, 15000), ("micro1", 200000, 50000), ("micro1", 699000, 50000), ("micro1", 700000, 52500),
    ("Mode", 100000, 50000), ("Mode", 1000000, 60000)])
def test_fees_follow_the_published_rules(name, licence, fee):
    assert records.reward(BUYERS[name], licence) == fee


def test_no_minimum_reward_from_mode_outside_the_us():
    assert records.reward(BUYERS["Mode"], 100000, "UK") == 6000


@pytest.mark.parametrize("name, args, verdict", [
    ("micro1", dict(staff=30, closed=True), "yes"), ("micro1", dict(staff=29), "no"), ("micro1", dict(staff=None), "maybe"),
    ("SourceX", dict(staff=32), "maybe"), ("SourceX", dict(staff=19), "no"), ("SourceX", dict(staff=50, country="FR"), "no"),
    ("Mode", dict(staff=12, industry="legal"), "yes"), ("Mode", dict(staff=49), "no"), ("Mode", dict(staff=80, closed=True), "maybe")])
def test_fit(name, args, verdict):
    assert records.fit(BUYERS[name], **args)[0] == verdict


def test_clear_fits_come_first():
    good, bad = records.rank(list(BUYERS.values()), 92, closed=True)
    assert [r[0]["name"] for r in good] == ["SourceX", "micro1", "Mode"] and not bad


@pytest.mark.parametrize("reply, topics", [
    ("Yes, please send the details.", ["yes"]),
    ("What kind of records do you need?", ["what"]),
    ("How would the data be used?", ["use"]),
    ("We're interested, but what about customer information?", ["privacy", "yes"]),
    ("How much would they pay?", ["worth"]),
    ("Sorry, all the files were deleted last month.", ["handled"]),
    ("Our servers have been wiped.", ["handled"])])
def test_owner_questions_get_an_answer(reply, topics):
    out = draft_answer(reply, ITEM)
    assert out["topics"] == topics and not [p for p in problems("", "", out["answer"]) if "missing" not in p]
    assert ("don't send me any files" in out["answer"]) == ("yes" in topics)


@pytest.mark.parametrize("reply", ["No, we are not interested.", "Our attorney will review the contract.", "Yes, but please stop emailing me.", "Thanks."])
def test_these_are_left_to_the_person(reply):
    assert not draft_answer(reply, ITEM)["answer"]


def test_other_lanes_are_untouched():
    assert "records" not in draft_answer("Yes, please send the details.", {**ITEM, "lane": "Energy"})["answer"]


def test_the_command_lists_buyers(capsys):
    assert records.show(ROOT / "data", 29, "US", "", True, 300000) == 0
    out = capsys.readouterr().out
    assert "MAYBE SourceX: $65,000" in out and "NO    micro1" in out
