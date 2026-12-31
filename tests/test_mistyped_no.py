"""A mistyped "no" is still a no, and other words, names and codes are never changed."""
import pytest

from dealflow import replies

pytest.importorskip("spellchecker")


@pytest.mark.parametrize("words", [
    "Do nto contact us again.", "Please tkae me off your list.", "Stpo.", "Pleasse remvoe us.", "Not at all itnerested.",
    "Neevr contact us agian.", "Please stop emaiilng us.", "No furhter emials please.", "We hvae no inetrest.", "Hard psas."])
def test_mistyped_no(words):
    assert replies.sort_reply("Ann <ann@acme.example>", "Re: hello", words) == "no"


@pytest.mark.parametrize("words", [
    "We have a 2015 Haas VF-2 and an OTP press at 12 Stoop Road.", "Write to Jim Sotp at stpo@acme.example or see acme.example/tkae",
    "Interested. What do you pay?", "PSAS and NTO are our plant codes.", "Is the loose tank for sale? Top price, please."])
def test_nothing_else_is_changed(words):
    assert replies.mend(words) == words


def test_a_mistyped_yes_with_a_question_is_still_for_a_person():
    assert replies.sort_reply("ann@acme.example", "Re: hello", "Yse, we are itnerested. How does tihs work?") == "person"


def test_a_no_to_one_thing_stays_a_no_to_one_thing():
    assert replies.mild("We are not itnerested in selling the forklifts.") == replies.mild("We are not interested in selling the forklifts.")
