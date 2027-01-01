"""Check first emails against what large studies of cold email found. It measures wording only and promises nothing about replies.

Sources, read on 2026-12-31 and 2027-01-01 (see docs/VIDEO_METHODS.md):
- Gong, over 28 million cold emails: most replies at 100 words or fewer, and pitching cut replies by up to 57%.
- A business searcher's 82,035 emails to small company owners: most that worked were under 70 words, and finance jargon hurt.
- The same author's subject lines to over 50,000 owners: no question marks, and naming the owner's town did best.
"""
import re

from .drafts import NAME

WORDS = 125  # the studies say 100. Ours must also say who pays whom and where the lead comes from, so a little more is allowed
ASKS = 3
JARGON = re.compile(r"\b(?:EBITDA|SDE|synerg\w+|leverage|ROI|solutions?|streamlin\w+|best[- ]in[- ]class|cutting[- ]edge|game[- ]chang\w+|value[- ]add\w*|circle back|touch base|proprietary)\b", re.I)
REQUEST = re.compile(r"\b(?:please (?:send|tell|reply|pass|point)|let me know|is enough|just (?:reply|say))\b", re.I)  # asks without a question mark
FIRST = {"plant_email", "plant_form", "buyer_terms", "buyer_form", "lane_email", "lane_form"}


def text_of(body):
    """What the reader has to get through: no greeting, signature, postal address or opt-out, which are fixed."""
    return re.sub(r"^\s*Hello,\s*", "", body.split(NAME)[0]).strip()


def asks(text):
    """How many things the reader is asked to answer. A numbered line is one, however many question marks it has."""
    lines = re.sub(r"https?://[^\s)]+", "", text).splitlines()  # a link can hold a question mark
    numbered = [x for x in lines if re.match(r"\s*\d+[.)]\s", x)]
    return len(numbered) + sum(x.count("?") for x in lines if x not in numbered)


def check(subject, body):
    """What to change, in plain words. Empty means it fits."""
    text, out = text_of(body), []
    words, n = len(re.sub(r"https?://\S+", "", text).split()), asks(text)
    if words > WORDS:
        out.append(f"{words} words; aim for 100, at most {WORDS}")
    if n > ASKS:
        out.append(f"asks {n} things; ask at most {ASKS} and leave the rest for the next email")
    if not n and not REQUEST.search(text):
        out.append("asks nothing, so there is nothing to answer")
    if "?" in subject:
        out.append("question mark in the subject")
    if found := sorted({m.lower() for m in JARGON.findall(text)}):
        out.append("jargon: " + ", ".join(found))
    return out


def review(items):
    """[(item, what to change)] for first emails only, each wording once per company."""
    return [(i, todo) for i in items if i["kind"] in FIRST and (todo := check(i["subject"], i["body"]))]
