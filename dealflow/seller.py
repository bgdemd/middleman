"""What a seller said beyond the equipment list: dealers it already talks to, leases and loans, and links to photos.

The first answer to every seller asks for these three. Read from its saved words when an introduction is prepared, so nothing new is stored.
"""
import re

from .answers import HISTORY, called

PLAIN = {"first", "world", "liberty", "machine", "machinery", "manufacturing", "integrated", "proven", "national", "general", "sterling", "federal", "perfection", "superior", "universal", "master", "republic", "revelation"}
NOT_TALKING = re.compile(r"\b(?:not|never|no|none|nobody)\b|n't\b", re.I)
WISH = re.compile(r"\b(?:like|love|want|happy|prefer|willing|open|please|could you|can you)\b", re.I)
SHARE = re.compile(r"https://(?:[\w-]+\.)*(?:dropbox\.com|drive\.google\.com|photos\.google\.com|photos\.app\.goo\.gl|icloud\.com|onedrive\.live\.com|1drv\.ms|sharepoint\.com|box\.com|wetransfer\.com|we\.tl|flickr\.com|imgur\.com)/[^\s<>\"')\]]+", re.I)
CLAIM = re.compile(r"\b(?:leased|leases?|loans?|liens?|lender|financed|financing|owe|collateral|owned? (?:it |them |everything |all of it )?outright|free and clear|paid off)\b", re.I)
BUILDING = re.compile(r"\b(?:building|space|property|warehouse|landlord|facility|premises|lease (?:ends|is up|expires|runs out))\b", re.I)


def told(s):
    """Everything this seller wrote that is on file, each message once."""
    out = []
    for text in [*(x.get("said") or "" for x in s.get("log") or []), s.get("said") or ""]:
        out = [x for x in out if x not in text]
        if not any(text in x for x in out):
            out.append(text)
    return "\n".join(out).replace("\u2019", "'")


def sentences(text):
    return [x.strip(" \t-*") for x in re.split(r"(?<=[.!?;])\s+|\n+", text) if x.strip(" \t-*")]


def _named(name):
    """Patterns for a buyer's name in running text. "First" alone is a word, so only an unusual first word counts, spelled with its capitals."""
    plain = re.sub(r"\(.*?\)|,.*", "", name).strip()
    words = plain.split()
    ways = [rf"(?i:\b{re.escape(w)}\b)" for w in {plain, " ".join(words[:2])} if len(w) > 3 and w.lower() not in PLAIN]
    ways += [rf"\b{re.escape(x)}\b" for x in re.findall(r"\(([A-Z]{3,6})\)", name)]
    if words and len(words[0]) > 3 and words[0].lower() not in PLAIN and (len(words) == 1 or words[0] != words[0].capitalize() or len(words[0]) > 5):
        ways.append(rf"\b{re.escape(words[0])}\b")
    return re.compile("|".join(ways)) if ways else None


def talking_to(s, payers):
    """{buyer id: the seller's sentence} for buyers it already deals with. A buyer pays nothing for a seller it knows.

    We name no buyer in that first conversation, so a name that comes up there is the seller's own contact, unless it says otherwise.
    """
    out = {}
    for line in sentences(told(s)):
        if line.endswith("?") or NOT_TALKING.search(line) or WISH.search(line):
            continue
        for p in payers:
            pattern = _named(p["name"])
            if pattern and pattern.search(line):
                out.setdefault(p["id"], line[:200])
    return out


SOLD = re.compile(r"\b(?:sold|bought|purchased|took (?:it|them|everything|all of it))\b", re.I)
STILL = re.compile(r"\b(?:not|never|nothing|none|unsold|until|if|when|once|hope|before)\b|n't\b", re.I)


def report(said, named):
    """What a seller answered about its introductions: {} or {"sold_to": buyer id, or "" when it's another firm or unclear, "sold_words": its sentence}."""
    lines = [x for x in sentences(said.replace("\u2019", "'")) if SOLD.search(x) and not x.endswith("?") and not STILL.search(x[:SOLD.search(x).start()]) and not re.search(r"\bunsold|sold (?:nothing|none)", x, re.I)]
    for line in lines:
        for buyer, name in named.items():
            if re.search(called(name), line, re.I):
                return {"sold_to": buyer, "sold_words": line[:300]}
    if lines and len(named) == 1 and re.search(r"\bthey\b[^.]{0,30}\b(?:bought|purchased|took)\b|\bsold\b[^.]{0,40}\bto them\b", lines[0], re.I):
        return {"sold_to": next(iter(named)), "sold_words": lines[0][:300]}
    return {"sold_to": "", "sold_words": lines[0][:300]} if lines else {}


def claims(s):
    """The seller's own sentences about leases, loans and ownership of the machines."""
    return list(dict.fromkeys(x[:200] for x in sentences(told(s)) if CLAIM.search(x) and not BUILDING.search(x) and not x.endswith("?")))[:4]


MACHINES = re.compile(r"\b(?:machin\w+|equipment|line|press(?:es)?|lathes?|mills?|lasers?|brakes?|robots?|ovens?|mixers?|fillers?|extruders?|conveyors?|compressors?|spindle|motor|control\w*|it|they|everything|unit|one|[a-z]+-?\d\w*)\b", re.I)
PRIVATE = re.compile(r"\b(?:owner|employees?|staff|workers?|lawsuit|bankrupt\w*|customers?|don't (?:tell|share|mention)|confidential|between us|off the record|keep (?:this|that|it) (?:private|quiet|to yourself))\b", re.I)


def story(s):
    """What the seller said the machines did and what is wrong with them, in its words. A fault told early costs less than one found at inspection."""
    listed = {x.strip(" \t-*\u2022").lower() for x in (s.get("equipment") or "").splitlines()}
    return list(dict.fromkeys(x[:200] for x in sentences(told(s)) if re.search(HISTORY, x, re.I) and MACHINES.search(x) and not x.endswith("?") and x.lower().rstrip(".") not in {y.rstrip(".") for y in listed}
                              and not CLAIM.search(x) and not PRIVATE.search(x) and not re.search(r"https?:|@", x)))[:5]


def photos(s):
    """Links to shared folders the seller sent. Only well-known file sharing sites, so no other link reaches a buyer."""
    return list(dict.fromkeys(x.rstrip(".,;") for x in SHARE.findall(told(s))))[:5]
