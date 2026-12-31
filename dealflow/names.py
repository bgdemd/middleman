"""Is this company already in the system under another spelling? One company gets one first email."""
import re

try:
    from rapidfuzz.fuzz import token_sort_ratio as ratio
except ImportError:
    from difflib import SequenceMatcher

    def ratio(a, b):
        a, b = (" ".join(sorted(x.split())) for x in (a, b))
        return 100 * SequenceMatcher(None, a, b).ratio()

FILLER = re.compile(r"\b(the|inc|llc|llp|lp|ltd|co|corp|corporation|company|companies|incorporated|limited|plc|gmbh|group|holdings?|usa?|america|americas|north)\b")


def plain(name):
    text = re.sub(r"\bd/b/a\b", "dba", re.sub(r"\(.*?\)", " ", name.lower().replace("&", " and ")))
    text = re.sub(r"[^a-z0-9 ]", "", re.sub(r"[-/\u2013\u2014]", " ", text))
    return re.sub(r" and$", "", " ".join(FILLER.sub(" ", text).split())) or text.strip()  # "Smith & Co." is "Smith"


OTHER_NAME = re.compile(r"[\s,;]+(?:d/?b/?a|a/?k/?a|f/?k/?a|doing business as|also known as|formerly(?: known as)?)[:\s]+([^()]+)$", re.I)


def bracketed(name):
    """Puts a second name in brackets, as the lists here do: "Compass Group, Inc. d/b/a Chartwells" becomes "Compass Group, Inc. (Chartwells)"."""
    name = name + ")" * (name.count("(") - name.count(")"))
    return OTHER_NAME.sub(r" (\1)", name.strip())


def same(a, b, limit=90):
    a, b = plain(a), plain(b)
    return bool(a and b) and (a == b or (min(len(a), len(b)) > 4 and ratio(a, b) >= limit))


def known(name, others):
    """Companies with the same name, or whose former, parent or brand name in brackets is this name, or the other way round.

    Two brackets are never compared with each other: they often hold a town, and "Ford (Lansing)" isn't "GM (Lansing)".
    """
    first, mine = parts(name)[0], parts(name)[1:]
    return sorted({o for o in others if same(first, parts(o)[0]) or any(same(first, p) for p in parts(o)[1:]) or any(same(p, parts(o)[0]) for p in mine)})


ROLE = re.compile(r"^\s*(?:formerly|former|previously|now|part of|owned by|(?:a )?(?:division|subsidiary|unit|brand) of|dba|d/b/a|aka)\s+", re.I)


def parts(name):
    """The name without its brackets, then each name in brackets: "Rec Boat (Four Winns, Glastron)" gives three."""
    name = bracketed(name)
    inner = [ROLE.sub("", x) for b in re.findall(r"\((.*?)\)", name) for x in re.split(r"[,;]", b)]
    return [plain(name)] + [plain(x) for x in inner if FILLER.sub("", re.sub(r"[^a-z0-9 ]", "", x.lower())).strip()]


TRADE = {"foods", "food", "brands", "products", "industries", "manufacturing", "mfg", "international", "enterprises"}
COMMON = {"american", "pacific", "atlantic", "national", "united", "general", "global", "superior", "premier", "quality", "advanced", "precision", "universal", "midwest", "western", "eastern", "southern", "northern"}


def core(words):
    while len(words) > 1 and words[-1] in TRADE:
        words = words[:-1]
    return words


def alike(a, b):
    if a and a.replace(" ", "") == b.replace(" ", ""):
        return True
    a, b = a.split(), b.split()
    n = min(len(a), len(b))
    if n and a[:n] == b[:n] and (len(" ".join(a[:n])) > 3 or n == 1 and len(a[0]) > 1):  # "ZF" and "ZF Active Safety"
        return True
    return core(a) == core(b) and len(" ".join(core(a))) > 4 and core(a)[0] not in COMMON  # "Conagra Foods" and "Conagra Brands"


def maybe(name, others):
    """Companies whose name, or a name in brackets, starts the same way or differs only in spaces. For a person to check, never automatic."""
    return sorted(o for o in set(others) if not same(name, o) and any(alike(x, y) for x in parts(name) for y in parts(o)))


def inside(name, others):
    """Companies whose whole name of two or more words sits inside this one: "HV Randall Foods" holds "Randall Foods". For a person to check."""
    a = f" {plain(name)} "
    return sorted({o for o in others if len(plain(o).split()) > 1 and len(plain(o)) > 7 and f" {plain(o)} " in a and not same(name, o)})
