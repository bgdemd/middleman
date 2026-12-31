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


def parts(name):
    """The name without its brackets, then each name in brackets: "Tinnerman (ARaymond)" gives both."""
    return [t for t in (plain(x) for x in [name, *re.findall(r"\((.*?)\)", name)]) if t]


def alike(a, b):
    if a.replace(" ", "") == b.replace(" ", ""):
        return True
    a, b = a.split(), b.split()
    n = min(len(a), len(b))
    return a[:n] == b[:n] and len(" ".join(a[:n])) > 3


def maybe(name, others):
    """Companies whose name, or a name in brackets, starts the same way or differs only in spaces. For a person to check, never automatic."""
    return sorted(o for o in set(others) if not same(name, o) and any(alike(x, y) for x in parts(name) for y in parts(o)))


def inside(name, others):
    """Companies whose whole name of two or more words sits inside this one: "HV Randall Foods" holds "Randall Foods". For a person to check."""
    a = f" {plain(name)} "
    return sorted({o for o in others if len(plain(o).split()) > 1 and len(plain(o)) > 7 and f" {plain(o)} " in a and not same(name, o)})
