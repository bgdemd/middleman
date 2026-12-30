"""Is this company already in the system under another spelling? One company gets one first email."""
import re

try:
    from rapidfuzz.fuzz import token_sort_ratio as ratio
except ImportError:
    from difflib import SequenceMatcher

    def ratio(a, b):
        a, b = (" ".join(sorted(x.split())) for x in (a, b))
        return 100 * SequenceMatcher(None, a, b).ratio()

FILLER = re.compile(r"\b(the|inc|llc|llp|lp|ltd|co|corp|corporation|company|companies|incorporated|limited|group|holdings?|usa?|america|americas|north)\b")


def plain(name):
    text = re.sub(r"\(.*?\)", " ", name.lower().replace("&", " and "))
    text = re.sub(r"[^a-z0-9 ]", "", text.replace("-", " "))
    return " ".join(FILLER.sub(" ", text).split()) or text.strip()


def same(a, b, limit=90):
    a, b = plain(a), plain(b)
    return bool(a and b) and (a == b or (min(len(a), len(b)) > 4 and ratio(a, b) >= limit))


def known(name, others):
    return sorted({o for o in others if same(name, o)})
