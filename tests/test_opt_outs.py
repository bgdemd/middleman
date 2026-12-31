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
