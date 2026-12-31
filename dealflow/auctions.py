"""Look for an announced auction or liquidation of each queued plant, so no email goes to a seller who has already hired someone."""
import datetime as dt
import re
from concurrent.futures import ThreadPoolExecutor

from . import reader

SALE = re.compile(r"auction|liquidat|private sale|bid now|surplus assets|timed online", re.I)
SKIP = re.compile(r"plant|company|inc\.?$|llc\.?$|corp\.?$|the$|group|products|manufacturing|foods?$|usa$", re.I)


COMMON = set("new ice mad our one big west east north south twin best first american america international national general global united central modern quality superior precision advanced pacific "
             "atlantic midwest southern northern eastern western city state valley fluid mountain golden silver blue green red black white star eagle family custom classic premier standard".split())


def _plain(text):
    """Lower case, one sentence a line, with J.L., J. L. and JL written the same."""
    text = re.sub(r"['\u2019`]", "", text.lower())
    text = re.sub(r"\b([a-z])\.\s?(?=[a-z]\b)", r"\1", text)
    text = re.sub(r"\b([a-z]{1,4})\.(?=\s)", r"\1", text)  # "Co. ", "Inc. " and "J. " don't end a sentence
    text = re.sub(r"\.\s|\n", "\n", text)
    return re.sub(r"[^a-z0-9\n]+", " ", text)


def names(company, city):
    """Patterns for the company and for each other name in brackets: "Powered by FTGU, LLC (Our Home)" sells as Our Home."""
    out = []
    for n, part in enumerate([re.sub(r"\(.*?\)", " ", company), *re.findall(r"\((.*?)\)", company)]):
        part = re.sub(r"\bformer(?:ly)?\b", "", part)
        if n and re.search(r"\b(?:plant|site|division)\b", part, re.I):
            continue
        words = [w for w in _plain(part).split() if not SKIP.match(w)] or _plain(part).split()[:1]
        if words and " ".join(words) != _plain(city).strip():
            # A name that starts with a common word or two letters needs more of it, or "MW" and "our" would be everywhere.
            alone = len(words[0]) > 2 and words[0] not in COMMON
            out.append(" ".join(words if n else words[:1 if alone else 2]))
    return out


def hits(company, city, text):
    """Search results that look like a sale and name both the company and the city. The city keeps old sales elsewhere out."""
    wanted = names(company, city)
    first = _plain(re.sub(r"\(.*?\)", " ", company)).split()
    longer = " ".join([w for w in first if not SKIP.match(w)][:2] or first[:1])
    # A dealer's list often leaves the city out: "Gunlocke is closing one of its facilities" on a page of liquidations.
    named = re.compile(rf"\b(?:{'|'.join([longer, *wanted[1:]])})\b[^\n]{{0,80}}\b(?:clos(?:es|ed|ing|ure)|ceas\w+|liquidat\w+|shut\w*)")
    town = _plain(city.split(" and ")[0]).strip()
    out = []
    for block in re.split(r"\n(?=Title: )", text):
        title = re.search(r"^Title: (.*)$", block, re.M)
        url = re.search(r"^URL: (.*)$", block, re.M)
        if not title or not url:
            continue
        head = title[1] + " " + url[1]
        plain = _plain(block)
        here = any(re.search(rf"\b{w}\b", plain) for w in wanted) and town in plain
        if SALE.search(head) and (here or named.search(plain)):
            out.append((title[1].strip(), url[1].strip()))
    return out


def check(plants, search=reader.search):
    """Return ({plant id: hits}, {plant id: error}). A failed search is reported, never treated as clean."""
    def one(p):
        for left in (1, 0):
            try:
                return p["id"], hits(p["company"], p["city"], search(f"{p['company']} {p['city']} {p['state']} equipment auction liquidation", 8)), None
            except (OSError, ValueError) as e:
                if not left:
                    return p["id"], [], str(e)[:120]
    found, failed = {}, {}
    with ThreadPoolExecutor(3) as pool:
        for pid, h, err in pool.map(one, plants):
            if err:
                failed[pid] = err
            elif h:
                found[pid] = h
    return found, failed


def unchecked(items, log, today, days=14):
    """First emails and follow-ups to plants whose machinery nobody has checked for an auction lately. They wait: Trystar's was sold weeks before its closing date."""
    oldest = str(today - dt.timedelta(days=days))
    return {i["id"] for i in items if i["kind"] in ("plant_email", "follow_up") and any(log.get(p, "") < oldest for p in i["plants"])}
