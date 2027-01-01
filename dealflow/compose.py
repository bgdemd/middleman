"""A fact sheet for writing one answer, and a check of what was written.

The prepared answers in answers.py cover common replies only. For the rest, Claude writes the answer in the daily or hourly run, the way
Instantly's reply agent does. The sheet holds every fact it may use, and `check` refuses claims the file doesn't support. The person still sends it.
"""
import re

from .answers import EMAIL, HAND, PHONE, fee_gaps, missing
from .drafts import ADDRESS, BANNED, NAME
from .seller import _named, told

WORDS = 170
TRUE = [  # the only things to say about the person and how this works
    "You are an independent finder who works alone, by email. You are not a buyer, dealer, broker or auction company, and hold no license.",
    "You read public closing notices, ask the company who handles the equipment, and introduce it to a buyer once it says yes.",
    "Sellers pay nothing. A buyer may pay you a finder's fee if it buys. You never hold money or equipment, and don't visit plants.",
    "Nothing is shared until the seller approves each buyer by name. Buyer and seller deal directly on price, payment and removal.",
]
RULES = [
    "Answer what they asked first, in plain words, then ask for at most the open points below.",
    "Don't say anything about yourself, a buyer or a seller that isn't on this sheet. If they ask something it doesn't answer, leave it to the person.",
    "Don't promise a price, a date or a sale. Don't accept terms, sign, or give legal or tax advice.",
    "Never name a buyer to a seller or a seller to a buyer here. The separate approval and introduction emails do that.",
    f"No phone calls, no links they didn't send, no dashes for effect. At most {WORDS} words. End with {NAME} and {ADDRESS} on their own lines.",
]
RISKY = [
    (r"\b(?:i'm|i am|this is) (?:not (?:an? )?(?:ai|bot|robot|machine)|(?:a )?(?:real|human)\b)", "says who or what wrote it, which only the person can answer"),
    (r"\bi(?:'m| am) (?:fully )?(?:insured|bonded|licensed|certified)\b|\bmy (?:insurance|references|past clients|track record)\b|\b(?:years|decades) of experience\b|\bi(?:'ve| have) (?:done|closed|helped|sold|placed|worked with)\b", "claims a past or cover that isn't on file"),
    (r"\b(?:i|we) (?:agree|accept|commit)\b(?! that\b)|\bit's a deal\b|\bi'll sign\b|\bi(?:'ve| have) signed\b", "accepts something in the person's name"),
    (r"\b(?:my|our) (?:team|company|firm|office|staff|partners?|lawyer|network)\b", "speaks for a company or team that doesn't exist"),
    (r"\b(?:tax[- ]deductible|legally|you(?:'re| are) (?:not )?(?:required|entitled|liable)|the law)\b", "gives legal or tax advice"),
    (r"\b(?:call me|give me a call|phone me|i'll call|let's talk (?:on|by) (?:the )?phone|zoom)\b", "offers a phone call"),
    (r"\b(?:will|you'll|they'll) (?:definitely|certainly|surely)\b|\btop dollar\b|\bbest price\b|\b(?:sell|gone|sold|out) (?:it |them )?within \d+\b", "promises a result"),
    (r"\bexclusive(?:ly)?\b(?! with me)", "may promise exclusivity"),
    ("[\u2013\u2014]", "uses a long dash"),
]

YOURS = re.compile(r"yourself|only you|nothing needs answering|payment details|send the invoice", re.I)  # notes that leave the answer to the person


def _side(item):
    kind = item.get("kind", "")
    if (item.get("id") or "").startswith("asked-") or kind.startswith("plant") or kind == "follow_up" and "plant" in (item.get("parent") or ""):
        return "seller"
    return "buyer" if kind.startswith(("buyer", "introduction")) else item.get("role") or "other"


def _ours(state, item):
    """Everything we sent to this address, so facts already given may be repeated."""
    to = (item.get("to") or "").lower()
    return "\n".join((s.get("item") or {}).get("body") or "" for s in state.values() if to and (s.get("item") or {}).get("to", "").lower() == to and s.get("status") != "ready")


def sheet(key, state):
    """The fact sheet for one conversation, as text."""
    s = state[key]
    item, side = s["item"], _side(s["item"])
    out = [f"{item.get('title', key)} ({side}, {item.get('lane', 'Equipment')})", "", "They wrote:", *("  " + x for x in told(s).splitlines() if x.strip())]
    if s.get("note"):
        out += ["", "Why nothing was prepared: " + s["note"]]
    open_points = missing(s.get("equipment") or "", s.get("contact") or "", s.get("said") or "", questions=True) if side == "seller" and not key.startswith("asked-") else \
        fee_gaps("\n".join([s.get("terms") or "", told(s)]), questions=True) if key.startswith("terms-") else []
    out += ["", "Open points:", *("  " + x for x in open_points or ["none"]), "", "True, and safe to say:", *("  " + x for x in TRUE)]
    if item.get("source"):
        out.append(f"  You found them through {item['source']}")
    return "\n".join([*out, "", "Rules:", *("  " + x for x in RULES), "", "The email they answered:", *("  " + x for x in (item.get("body") or "").splitlines())])


def check(answer, key, state, plants=(), payers=()):
    """Reasons this answer must not be saved. Empty means nothing false or risky was found, not that it is a good answer."""
    s = state[key]
    item, side, theirs = s["item"], _side(s["item"]), told(s)
    known, text = theirs + "\n" + _ours(state, item) + "\n" + (item.get("body") or ""), answer.replace("\u2019", "'")
    plain = text.replace(NAME, "").replace(ADDRESS, "")
    out = [why for pattern, why in [*BANNED, *RISKY] if re.search(pattern, plain, re.I)]
    if YOURS.search(s.get("note") or ""):
        out.append("this one is for the person: " + s["note"])
    elif HAND.search(re.sub(r"\b(?:contract|legal)\b", " ", theirs, flags=re.I)):
        out.append("they ask for paperwork, a signature or bank details, so the person answers this one")
    if not re.search(re.escape(NAME) + r"\s*\n\s*" + re.escape(ADDRESS) + r"\s*$", text):
        out.append(f"must end with {NAME} and {ADDRESS}")
    if "{{" in plain or re.search(r"\[[A-Z ]{3,}\]", plain):
        out.append("has a blank left to fill")
    if (n := len(plain.split())) > WORDS:
        out.append(f"{n} words, and {WORDS} is the most")
    for label, found in (("amount", re.findall(r"\$\s?[\d,.]*\d|\b\d+(?:\.\d+)?\s?(?:%|percent)", plain)), ("address", EMAIL.findall(plain)), ("phone number", PHONE.findall(plain)), ("link", re.findall(r"(?:https?://|www\.)[^\s)>]+", plain))):
        squash = lambda x: re.sub(r"[\s,]", "", x.lower().replace("percent", "%")).rstrip(".")
        have = squash(known + " " + (item.get("source") or ""))
        out += [f"{label} not on file: {x}" for x in dict.fromkeys(found) if squash(x) not in have]
    if side == "seller":
        names = [p["name"] for p in payers]
    else:
        own = {c.lower() for c in item.get("companies", [])} if key.startswith(("lead-", "status-", "credit-", "claim-", "overdue-")) else set()
        names = [p["company"] for p in plants if p["company"].lower() not in own]
    for name in dict.fromkeys(names):
        pattern = _named(name)
        if pattern and pattern.search(plain) and not pattern.search(known):
            out.append(f"names {name}, which they haven't been told")
    return out

