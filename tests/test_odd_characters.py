"""A no is a no whatever characters the mail program used. Outlook and web mail put non-breaking spaces between words."""
import datetime as dt

import pytest

from dealflow import inbox, replies

NOES = ["Please don't contact us again.", "Do not write again.", "No thanks.", "Take us off your list, please.", "We'll pass."]
WAYS = {
    "non-breaking spaces": lambda s: s.replace(" ", "\u00a0"),
    "one non-breaking space": lambda s: s.replace(" ", "\u00a0", 1),
    "narrow spaces": lambda s: s.replace(" ", "\u202f"),
    "invisible spaces": lambda s: s.replace(" ", " \u200b"),
    "soft hyphens": lambda s: "\u00ad".join(s),
    "curly apostrophes": lambda s: s.replace("'", "\u2019"),
    "garbled apostrophes": lambda s: s.replace("'", "\u00e2\u20ac\u2122"),
    "lost apostrophes": lambda s: s.replace("'", "?"),
    "garbled spaces": lambda s: s.replace(" ", "\u00c2\u00a0"),
    "web codes": lambda s: s.replace("'", "&#39;").replace(" ", "&nbsp;"),
}


@pytest.mark.parametrize("repair", ["with ftfy", "without ftfy"])
@pytest.mark.parametrize("way", WAYS)
@pytest.mark.parametrize("words", NOES)
def test_every_no_is_seen(words, way, repair, monkeypatch):
    if repair == "without ftfy":
        monkeypatch.setattr(replies, "fix_text", replies.html.unescape)
    assert replies.sort_reply("Ann <ann@acme.example>", "Re: hello", WAYS[way](words)) == "no"


def test_our_own_quoted_opt_out_line_is_not_their_no():
    body = "Yes, we have three presses to sell.\n\nThis is a business solicitation. Reply \"no thanks\" and I won't write again."
    assert replies.sort_reply("ann@acme.example", "Re: hello", body.replace(" ", "\u00a0").replace("'", "\u2019")) == "person"


def test_the_inbox_closes_the_company():
    state = {"plant-acme": {"status": "sent", "sent_on": "2026-12-30", "thread": "t1",
                            "item": {"id": "plant-acme", "kind": "plant_email", "to": "ann@acme.example", "title": "Acme", "subject": "Hello", "body": "Hi"}}}
    mail = [{"id": "t1", "messages": [{"id": "m1", "sender": "ann@acme.example", "subject": "Re: Hello", "date": "2026-12-31", "plaintextBody": "Do\u00a0not\u00a0write\u00a0again."}]}]
    assert inbox.changes(mail, state, dt.date(2026, 12, 31))[0]["plant-acme"]["status"] == "opted_out"


def test_links_and_questions_are_left_alone():
    for text in ("See https://acme.example/list?s=1&page=2", "Is it for sale? Do you buy lathes?", "2015 Haas VF-2, 1½ hp, 30\" × 16\""):
        assert replies.tidy(text) == text
