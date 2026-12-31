"""An opt-out that is missed means writing to someone who said no. Each of these was missed once, or must not be read as one."""
import datetime as dt

import pytest

from dealflow.replies import back_on, sort_reply

NO = ["Please take our company off of your mailing list.", "Do not solicit this address.", "I didn't ask for this. Remove.", "Please discontinue these emails", "Do not send unsolicited email to this address",
      "Please unsuscribe me", "pls remove", "Nope, not for us.", "Hard pass.", "We'd rather not hear from you", "Go away", "No gracias", "Kindly refrain from contacting us."]
OPEN = ["Please take the forklift off the list, we're keeping it. The rest is available.", "Take our 2 presses. Everything else is off limits.", "No, the equipment has not been sold yet.",
        "Please remove the forklift from your list, we're keeping it. The rest is available.", "We stop production March 1. Equipment list attached.", "Don't contact the plant directly, contact me. We have 6 machines.",
        "We'd rather sell it as one lot.", "We need someone to remove the machines by May.", "The plant is closed for good. We have presses left."]


@pytest.mark.parametrize("text", NO)
def test_opt_out(text):
    assert sort_reply("a@b.com", "Re: x", text) == "no"


@pytest.mark.parametrize("text", OPEN)
def test_not_an_opt_out(text):
    assert sort_reply("a@b.com", "Re: x", text) == "person"


def test_closed_for_the_holidays_is_away():
    text = "Our offices are closed for the holidays and will reopen January 4."
    assert sort_reply("a@b.com", "Re: x", text) == "away" and back_on(text, dt.date(2026, 12, 31)) == dt.date(2027, 1, 4)


QUOTE = "> Hello,\n> Could you pass this on?\n> This is a business solicitation. If you would rather not hear from me, reply \"no thanks\" and I won't write again."


def test_words_under_or_between_the_quote_are_read():
    from dealflow.replies import own_words
    top = "On Tue, Jan 5, 2027 at 9:12 AM Sam Doe <s@x.com> wrote:\n"
    assert own_words(top + QUOTE + "\n\nPlease take me off your list.") == "Please take me off your list." and sort_reply("a@b.com", "Re: x", top + QUOTE + "\n\nPlease take me off your list.") == "no"
    assert own_words(QUOTE + "\n\nYes, 4 presses.\n\n> more") == "Yes, 4 presses." and own_words(top + QUOTE) == ""
    assert own_words("Yes.\n\nAm Di., 5. Jan. 2027 um 09:12 Uhr schrieb Sam Doe <s@x.com>:\n" + QUOTE) == "Yes."
    assert own_words("CAUTION: This email originated from outside the organization.\n\nYes, 4 presses.") == "Yes, 4 presses."
    assert own_words(QUOTE.replace("won't write", "won't\n> write") + "\n\nStop.") == "Stop."


def test_an_answer_under_our_quoted_email_reaches_the_page():
    from dealflow import inbox
    ours = "Could you pass this to whoever is handling equipment at your plant?\n\nThis is a business solicitation. If you would rather not hear from me, reply \"no thanks\" and I won't write again."
    body = "On Tue, Jan 5, 2027 at 9:12 AM Sam Doe <s@x.com> wrote:\n" + "\n".join("> " + x for x in ours.splitlines()) + "\n\nYes, we have 4 presses."
    state = {"x": {"status": "sent", "sent_on": "2027-01-05", "thread": "T", "item": {"kind": "plant_email", "to": "info@acme.com", "subject": "Plant", "body": ours}}}
    found, _ = inbox.changes([{"id": "T", "messages": [{"id": "m1", "sender": "Jo <jo@acme.com>", "subject": "Re: Plant", "date": "2027-01-06T14:12:00Z", "plaintextBody": body}]}], state, dt.date(2027, 1, 6))
    assert found["x"]["said"] == "Yes, we have 4 presses." and found["x"]["topics"] == ["yes"]


def test_bounces_from_exchange_people_who_left_and_spam_filters():
    from dealflow import inbox
    run = lambda sender, subject, body: inbox.changes([{"id": "T", "messages": [{"id": "m1", "sender": sender, "subject": subject, "date": "2027-01-06T14:12:00Z", "plaintextBody": body}]}],
                                                      {"x": {"status": "sent", "sent_on": "2027-01-05", "thread": "T", "item": {"kind": "plant_email", "to": "info@acme.com", "subject": "Plant", "body": "x"}}}, dt.date(2027, 1, 6))
    found, _ = run("Microsoft Outlook <MicrosoftExchange329e71ec88ae4615bbc36ab6ce41109e@acme.com>", "Undeliverable: Plant", "Your message to info@acme.com couldn't be delivered.")
    assert found["x"]["status"] == "bounced"
    found, look = run("info@acme.com", "Automatic reply: Plant", "Jane is no longer with Acme. Please contact dana@acme.com.")
    assert "status" not in found["x"] and "dana@acme.com" in look[0]
    found, look = run("info@acme.com", "Please verify", "To deliver your message please click the link to verify you are a human sender.")
    assert "status" not in found["x"] and "spam filter" in look[0]
    assert sort_reply("jo@acme.com", "Re: Plant", "Yes. Our delivery failed to pick up two presses.") == "person"
