"""More leads from the ones already on file, like the lookalike search in Clay, Apollo and Ocean.io.

Two ways: other sites of the same owner (a company closing one plant often closes another), and other makers of the same product.
A few companies are searched each day in turn. Sellers who answered or agreed come first, because more like them are worth most.
"""
import datetime as dt
import re
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlsplit

from . import reader
from .contacts import words
from .data import day as to_day
from .leads import ABROAD, MAKES, OLD, SIGNAL, SOLD, is_known

STATE = dict(zip("AL AK AZ AR CA CO CT DE FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM NY NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY".split(),
                 "alabama alaska arizona arkansas california colorado connecticut delaware florida georgia hawaii idaho illinois indiana iowa kansas kentucky louisiana maine maryland massachusetts michigan minnesota mississippi missouri montana nebraska nevada new_hampshire new_jersey new_mexico new_york north_carolina north_dakota ohio oklahoma oregon pennsylvania rhode_island south_carolina south_dakota tennessee texas utah vermont virginia washington west_virginia wisconsin wyoming".replace("_", "-").split()))
OUTSIDE = re.compile(r"\b(?:canad\w+|ontario|quebec|alberta|mexico|uk|england|scotland|ireland|australia\w*|india|germany|france|china)\b", re.I)
FLAT = {"the", "a", "an", "is", "us", "new", "report", "major", "local", "plant", "factory", "manufacturer", "company"}
RECENT = 270  # days since an article was published
VAGUE = re.compile(r"\(.*?\)|\bproducts?\b|\bfrom company name\b", re.I)


def owner(company):
    """The parent named in brackets if there is one, else the company without its legal form."""
    parent = re.search(r"\(([^)]{3,40})\)", company)
    name = parent[1] if parent and not re.search(r"formerly|dba|aka|\bplant\b|division|facility|\d", parent[1], re.I) else re.sub(r"\(.*?\)", "", company)
    return re.sub(r",?\s*\b(?:llc|inc|corp|corporation|co|ltd|lp|company)\b\.?", "", name, flags=re.I).strip(" ,.")


def ranked(plants, state):
    """Plants whose owners answered or agreed first, then the biggest."""
    good = {p: 2 if s["status"] in ("agreed", "won") else 1 for s in state.values() if s.get("status") in ("replied", "agreed", "won") for p in (s.get("item") or {}).get("plants", [])}
    return sorted(plants, key=lambda p: (-good.get(p["id"], 0), -(p["employees"] or 0), p["id"]))


def queries(plants, state, day, each=4):
    """[(kind, who, words to search)]. Up to two whose owners answered are always searched, the rest take turns."""
    sure = min(2, len({p for s in state.values() if s.get("status") in ("replied", "agreed", "won") for p in (s.get("item") or {}).get("plants", [])}))
    owners, products = {}, {}
    for p in ranked(plants, state):
        owners.setdefault(owner(p["company"]).lower(), owner(p["company"]))
        if product := " ".join(VAGUE.sub("", p["product"]).split()).strip(" ,"):
            products.setdefault(product.lower(), product)
    year, n = day.year + (day.month > 9), day.toordinal()

    def turn(pool):
        pool = list(pool.values())
        rest = pool[sure:]
        return pool[:sure] + [rest[(n * (each - sure) + i) % len(rest)] for i in range(min(each - sure, len(rest)))]
    return ([("owner", o, f"{o} closing another plant OR facility {year}") for o in turn(owners)]
            + [("product", p, f"{p} manufacturer closing plant {year} layoffs") for p in turn(products)])


def event(title):
    """A rough name for the story, so ten articles about one closing give one link."""
    found = [w for w in re.findall(r"[a-z0-9]+", title.lower()) if w not in FLAT]
    return found[0] if found else title


def on_file(text, plants):
    """Is the article about a plant we have, whatever its headline says? Its city and its owner are both in it."""
    text = text.lower()
    return any(p["city"].lower() in text and (w := words(p["company"])[:2]) and all(x in text for x in w) for p in plants)


def same_town(title, plants):
    """Plants on file in the town the headline names. The article may be about one of them under another name, so the reader is told."""
    return sorted({p["company"] for p in plants if p["city"] and re.search(rf"\b{re.escape(p['city'])}\b", title)})


def blocks(text):
    for block in re.split(r"\n(?=Title: )", text):
        title, url = re.search(r"^Title: (.+)$", block, re.M), re.search(r"^URL: (\S+)", block, re.M)
        if title and url and title[1].strip() != "N/A":
            yield title[1].strip(), url[1], (re.search(r"^Published: (\d{4}-\d\d-\d\d)", block, re.M) or [None, ""])[1], block


def find(plants, state, day, companies, seen, search=reader.search):
    """([(why, title, url)], [failed searches]) with nothing about a site already on file."""
    todo = queries(plants, state, day)

    def ask(q):
        try:
            return q, search(q[2], 10), ""
        except (OSError, ValueError) as e:
            return q, "", f"{q[2]}: {str(e)[:80]}"
    with ThreadPoolExecutor(2) as pool:
        answers = list(pool.map(ask, todo))
    new, had, told = [], set(seen), set()
    ours = {w for p in plants for w in words(owner(p["company"]))[:1] if len(w) > 5}
    for (kind, who, _), text, _ in answers:
        sites = [p for p in plants if owner(p["company"]).lower() == who.lower()] if kind == "owner" else []
        cities, states = {p["city"].lower() for p in sites}, {STATE.get(p["state"], "-").replace("-", " ") for p in sites}
        for title, url, published, block in blocks(text):
            date = to_day(published)
            if url in had or not SIGNAL.search(title) or SOLD.search(title) or OLD.search(title) or OUTSIDE.search(title) or ABROAD.search(urlsplit(url).hostname or "") or (date and (day - date) > dt.timedelta(days=RECENT)):
                continue
            if kind == "owner":
                if not all(w in title.lower() for w in words(who)[:2]) or any(c in block.lower() for c in cities) or any(x in title.lower() for x in states) or words(who)[0] in (urlsplit(url).hostname or ""):
                    continue  # another company, or the site we already have
            elif not MAKES.search(title) or is_known(title, companies) or ours & set(re.findall(r"[a-z0-9]+", title.lower())) or on_file(block, plants):
                continue
            had.add(url)
            if (kind == "product" or who, event(title)) in told:
                continue
            told.add((kind == "product" or who, event(title)))
            near = same_town(title, plants)
            new.append(((f"Same owner as {who}" if kind == "owner" else f"Also makes {who}") + (f"; check it is not {' or '.join(near[:3])}, on file in the same town" if near else ""), title, url))
    return new, [bad for _, _, bad in answers if bad]
