"""Short, realistic replies that used to be left for the person to answer, or were read the wrong way."""
from dealflow.answers import draft_answer
from dealflow.replies import sort_reply

PLANT = {"kind": "plant_email", "to": "info@acme.com", "source": "https://x.com/a"}
BUYER = {"kind": "buyer_terms", "to": "info@dealer.com"}
HOME = {"kind": "lane_email", "lane": "Real estate wholesaling", "role": "source", "to": "a@b.com"}
topics = lambda text, item: draft_answer(text, item)["topics"]


def test_sellers():
    for no in ("Everything goes to auction in March with Hilco.", "Corporate is moving everything to our Rockford site, nothing available.", "Not at this time.", "Thanks, not right now"):
        assert topics(no, PLANT) == ["handled"], no
    assert topics("Is there a minimum size? We only have a few older lathes left", PLANT)[0] == "size"
    assert "license" in topics("Are you a licensed broker?", PLANT)
    assert "handled" not in topics("Not at this time of year, but we could sell two presses in May", PLANT)
    assert "license" not in topics("The machines are licensed software free", PLANT)


def test_buyers():
    assert topics("Thanks. Forwarded to Mike in purchasing, he'll be in touch.", BUYER) == ["forwarded"]
    assert topics("Not at this time.", BUYER) == ["no fee"]
    for text in ("We only pay if you're the first to tell us and the lead isn't public.", "We don't do public closings, everybody sees those."):
        assert topics(text, BUYER) == ["public"], text
    for text in ("It does not matter if the closing is public.", "Yes, public closings qualify."):
        assert "public" not in topics(text, BUYER), text
    assert "form" in draft_answer("Fill out the vendor form here: https://x.com/f", BUYER)["note"]


def test_listing_agents():
    for text in ("It went under contract yesterday.", "Seller won't do assignments.", "Sorry, no longer available"):
        assert topics(text, HOME) == ["handled"], text
    for text in ("It's under contract but the buyer may drop out", "Call the office"):
        assert not topics(text, HOME), text
    for text in ("Yes available, seller open to assignment, needs roof. POF required and $5k EMD.", "What's your best number?", "Assignment is not a problem.", "Send an offer."):
        r = draft_answer(text, HOME)
        assert r["topics"] == ["available"] and "not ready to name a price" in r["answer"], text
    assert topics("Are you working with an agent? Send an offer.", HOME) == ["agent", "available"]
    assert not topics("Send your offer with a signed contract", HOME)


def test_lose_this_address_is_an_opt_out():
    assert sort_reply("a@b.com", "Re: x", "Lose this address.") == "no"
