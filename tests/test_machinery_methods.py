"""Methods taken from used-machinery dealers and auctioneers (docs/VIDEO_METHODS_MACHINERY.md)."""
import pytest

from dealflow.answers import LIST, draft_answer, missing
from dealflow.drafts import buyer_lead
from dealflow.queue import build
from dealflow.seller import story
from test_dealflow import JL, TODAY, act, leads  # noqa: F401  (leads is a fixture)

PLANT = {"kind": "plant_email", "to": "info@plant.example", "source": "https://x.example"}


@pytest.mark.parametrize("text", [
    "Should we auction it or sell to a dealer?",
    "Would an auction be better?",
    "What do you think, sell outright or go to auction?",
])
def test_auction_or_sell_gets_an_even_answer(text):
    a = draft_answer(text, PLANT)
    assert "auction or sell" in a["topics"] and "handled" not in a["topics"] and "I'm not an auctioneer" in a["answer"]


@pytest.mark.parametrize("text", ["It's all going to auction in March.", "We hired an auctioneer.", "Everything is sold."])
def test_handled_stays_closed_and_asks_for_a_pointer_once(text):
    a = draft_answer(text, PLANT)
    assert a["topics"] == ["handled"] and a["answer"].count("pointer") == 1 and "rough list" not in a["answer"]


def test_sellers_are_asked_for_the_story_of_the_machines():
    assert "faults" in LIST and "video" in LIST and "hooked up" in LIST
    short = "what the machines made and known faults"
    assert short in missing("- 2015 Haas VF-2", "Jo", "It runs.")
    assert short not in missing("- 2015 Haas VF-2", "Jo", "It made brackets, and the spindle was rebuilt in 2022.")


def test_story_reaches_the_buyer_without_private_matters():
    s = {"said": "The VF-2 made brackets until last month. The press needs a new pump.\nThe owner is not wormfo because he is ill.\nDoes it matter that it leaks?\n"
                 "Our machines ran for one customer, and it's confidential.\nWe have been in Troy since 1980.", "equipment": "- 2015 Haas VF-2"}
    assert story(s) == ["The VF-2 made brackets until last month.", "The press needs a new pump."]
    plant = {"company": "Acme", "city": "Troy", "state": "OH", "product": "parts", "source_url": "https://x.example"}
    assert "in the seller's words: The VF-2 made brackets until last month. The press needs a new pump." in buyer_lead({}, [plant], "a@b.example", "- VF-2", story=story(s))[1]
    assert "Use and condition" not in buyer_lead({}, [plant], "a@b.example", "- VF-2")[1]


def test_story_is_in_the_real_introduction(leads):
    mfo = next(p for p in leads[1] if p["name"].startswith("Machine Factory Outlet"))
    state = {**act(leads, JL, "agreed"), "terms-" + mfo["id"]: {"status": "agreed", "item": {"kind": "buyer_terms", "to": mfo["email"], "companies": [mfo["name"]], "title": mfo["name"]}}}
    state[JL].update(equipment="- 2015 Haas VF-2", said="The spindle was rebuilt in 2022, it runs well.")
    naming = next((i for i in build(*leads, state, [], TODAY)[0] if i["id"].startswith("names-")), None)
    assert naming
    state[naming["id"]] = {"status": "agreed", "sent_on": str(TODAY), "item": naming, "buyer_choices": {mfo["id"]: "yes"}}
    lead = next(i for i in build(*leads, state, [], TODAY)[0] if i["id"].startswith("lead-" + mfo["id"]))
    assert "The spindle was rebuilt in 2022" in lead["body"] and any("faults and use" in w for w in lead["why"])


def test_a_buyer_that_passes_is_asked_for_another_dealer():
    a = draft_answer("We'll pass, too old for us.", {"id": "lead-x-y", "kind": "introduction", "to": "a@b.example", "body": ""})
    assert a["topics"] == ["passed"] and "another dealer" in a["answer"] and "ask the seller before" in a["answer"]
