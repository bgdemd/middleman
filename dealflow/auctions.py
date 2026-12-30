"""Look for an announced auction or liquidation of each queued plant, so no email goes to a seller who has already hired someone."""
import re
from concurrent.futures import ThreadPoolExecutor

from . import reader

SALE = re.compile(r"auction|liquidat|private sale|bid now|surplus assets|timed online", re.I)
SKIP = re.compile(r"plant|company|inc\.?$|llc\.?$|corp\.?$|the$|group|products|manufacturing|foods?$|usa$", re.I)


def hits(company, city, text):
    """Search results that look like a sale and name both the company and the city. The city keeps old sales elsewhere out."""
    words = [w for w in re.findall(r"[A-Za-z0-9&'.-]+", company.split("(")[0]) if len(w) > 2 and not SKIP.match(w)]
    if not words:
        words = company.split()[:1]
    out = []
    for block in re.split(r"\n(?=Title: )", text):
        title = re.search(r"^Title: (.*)$", block, re.M)
        url = re.search(r"^URL: (.*)$", block, re.M)
        if not title or not url:
            continue
        head = title[1] + " " + url[1]
        if SALE.search(head) and words[0].lower() in block.lower() and city.split(" and ")[0].lower() in block.lower():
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
