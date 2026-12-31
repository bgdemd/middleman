"""Has the story changed since a plant went on file? Like the news alerts in Owler and Crunchbase.

A closing can be called off, put off, brought forward, or end with someone buying the whole business. An email about "the closing"
is then wrong or too late. Only headlines that say so are listed, and a person or the daily run opens each one.
"""
import datetime as dt
from concurrent.futures import ThreadPoolExecutor
import re

from . import reader
from .auctions import SKIP
from .data import day as to_day

CHANGES = [  # (what it may mean, what a headline says)
    ("the closing may be called off", r"\b(?:to|will|may|could|might) (?:stay|remain|keep\w*) (?:open|operating|running)|\b(?:stays?|remains?|staying|remaining) open|\breopen\w*|\brevers\w+|\b(?:called|calls|calling) off|\bcancel\w*|\brescind\w*|"
                                      r"\b(?:not|won't|no longer) clos(?:e|ing)|\bsav(?:es?|ed|ing) (?:the |its |local )?(?:plant|factory|mill|jobs|\d+)|\brescu\w+|\bback from the brink|\brestart\w*"),
    ("the closing date may have moved", r"\b(?:delay|postpon|push(?:ed|es)? back|extend)\w*|\b(?:sooner|earlier|early|ahead of schedule|tomorrow|immediately|abruptly|suddenly)\b|\bnew (?:closing|closure) date|\bclos(?:ure|ing) update|\bupdate on clos"),
    ("the plant or business may have a new owner", r"\bnew owners?\b|\b(?:buyer|suitor)s?\b|\bbuys\b|\bbought\b|\bacquir\w+|\bpurchas(?:e|es|ed)\b|\bsold to\b|\btak(?:es?|ing) over\b|\btakeover\b|\bemployee[- ]owned\b|\bto sell (?:the )?(?:plant|factory|business)"),
]
CHANGES = [(why, re.compile(p, re.I)) for why, p in CHANGES]
RECENT = 120  # days since the story ran


def changed(company, city, text, today, recent=RECENT):
    """[(what it may mean, title, url, published)] for recent stories that name the company in the headline and the city anywhere."""
    names = [w.lower() for w in re.findall(r"[A-Za-z0-9&'-]+", re.sub(r"\(.*?\)", "", company)) if len(w) > 2 and not SKIP.match(w)][:1] or [company.split()[0].lower()]
    parent = re.search(r"\(([A-Za-z][\w&'-]{3,})", company)
    if parent and not SKIP.match(parent[1]):
        names.append(parent[1].lower())
    out = []
    for block in re.split(r"\n(?=Title: )", text):
        title, url = re.search(r"^Title: (.+)$", block, re.M), re.search(r"^URL: (\S+)", block, re.M)
        if not title or not url or not any(n in title[1].lower() for n in names) or city.split(" and ")[0].lower() not in block.lower():
            continue
        published = to_day((re.search(r"^Published: (\d{4}-\d\d-\d\d)", block, re.M) or [None, ""])[1])
        if published and (today - published).days > recent:
            continue
        if why := next((why for why, p in CHANGES if p.search(title[1].replace("\u2019", "'"))), None):
            out.append((why, title[1].strip(), url[1], str(published or "no date")))
    return out


def check(plants, today, search=reader.search):
    """({plant id: stories}, {plant id: error}). A failed search is reported, never treated as no news."""
    def one(p):
        try:
            return p["id"], changed(p["company"], p["city"], search(f"{p['company']} {p['city']} {p['state']} plant closing update stay open OR new owner OR delayed", 8), today), ""
        except (OSError, ValueError) as e:
            return p["id"], [], str(e).splitlines()[0][:120]
    with ThreadPoolExecutor(2) as pool:
        done = list(pool.map(one, plants))
    return {i: s for i, s, _ in done if s}, {i: e for i, _, e in done if e}
