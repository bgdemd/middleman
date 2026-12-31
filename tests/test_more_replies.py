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


def test_a_second_round_of_short_replies():
    for text, topic in {"The equipment belongs to the landlord, not us.": "handled", "We've got it covered.": "handled", "We are not closing. That report is wrong.": "not closing",
                        "What's in it for you?": "cost", "Contact our plant manager Joe Reed at 717-555-0101": "phone only", "Please provide proof of funds": "funds",
                        "How fast can your buyers move?": "speed", "How do I know my information stays private?": "private"}.items():
        assert topics(text, PLANT) == [topic], text
    assert topics("We are not closing until June. We'd consider an offer.", PLANT) == ["yes"]
    for text, topic in {"What region are you in?": "region", "What kind of equipment do you usually see?": "kinds", "How do you find your leads?": "method", "Sounds good, send them over when you have something.": "leads"}.items():
        assert topics(text, BUYER)[0] == topic, text


def test_a_machine_list_alone_is_a_yes():
    from dealflow.answers import facts
    text = "Haas VF-2 2015, Mazak QT250 2012, 3 Amada press brakes. All running. Must be out by April 30."
    assert facts(text)["equipment"] == "- Haas VF-2 2015, Mazak QT250 2012, 3 Amada press brakes." and topics(text, PLANT) == ["yes"]


def test_partners_keep_their_own_patterns():
    partner = {"kind": "lane_email", "lane": "Medical equipment", "role": "payer", "to": "a@b.com"}
    assert topics("What leads do you have?", partner) == ["leads"] and not topics("We do not pay a referral fee", partner)


def test_please_stop_is_an_opt_out():
    assert sort_reply("a@b.com", "x", "Is this legit? Please stop.") == "no" and sort_reply("a@b.com", "x", "The line will stop in May. We have presses.") == "person"


def test_machine_lists_without_machine_words_and_sentences_that_are_not_lists():
    from dealflow.answers import facts
    assert facts("Engel Victory 330/90, 2008\nHaas | VF4 | 2016\nMake | Model | Year")["equipment"] == "- Engel Victory 330/90, 2008\n- Haas | VF4 | 2016"
    for text in ("Our plant has been in business since 1964 and we pack food for retailers.", "The packaging line was moved in 2019. Nothing else.", "We are out by April 30, 2027", "Jan 15, 2027 works", "Suite 200, Dayton 2027"):
        assert not facts(text), text


def test_terms_stated_in_words():
    from dealflow.answers import stated_terms
    for text in ("We'd do 5 points on anything that closes.", "Fee is a third of what we clear.", "We pay once we've been paid by the end customer."):
        assert stated_terms(text) == text
    assert not stated_terms("That is a good point. Thanks for the half day.")
