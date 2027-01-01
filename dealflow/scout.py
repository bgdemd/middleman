"""New buyers that publish a finder's fee. Lead searches find sellers; this finds who pays for them.

A few searches run at a time, in turn. A site is listed once, with the sentence about its fee, and never again after `--done`.
"""
import re
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlsplit

from . import reader
from .similar import blocks

KINDS = ["machine tools", "metal stamping presses", "sheet metal fabrication equipment", "plastic injection molding machines", "food processing equipment", "packaging machinery", "printing presses",
         "woodworking machinery", "textile machinery", "switchgear and transformers", "industrial generators", "robots and automation", "warehouse racking and conveyors", "laboratory and pharmaceutical equipment",
         "bakery equipment", "bottling lines", "complete manufacturing plants", "surplus industrial inventory"]
ASKS = ["used {} buyer pays finder's fee for leads", "we buy used {} referral fee for telling us about a closing plant"]
FEE = re.compile(r"\bfinder'?s'?[- ]fees?\b|\breferral (?:fees?|commissions?|bonus|program)\b|\bpay (?:you )?(?:cash |a commission )?for (?:\w+ ){0,2}(?:leads|referrals|information)\b|\bcommissions? (?:for|to) (?:\w+ ){0,3}(?:leads|referr\w+|introduc\w+)", re.I)
BUYS = re.compile(r"\b(?:we|will|who|to) (?:\w+ )?(?:buy|purchase)\b|\bwe(?:'re| are) buying\b|\b(?:outright|our|closed|successful) (?:\w+ )?purchases?\b|\bbuy(?:s|ing)? (?:used|surplus|your)\b", re.I)
NOT_BUYERS = re.compile(r"(?:^|\.)(?:linkedin|facebook|youtube|reddit|instagram|x|wikipedia|surplusrecord|machinio|ebay|indeed|yelp|craigslist|woodweb)\.(?:com|org)$|\.(?:gov|edu)$", re.I)


def host(url):
    return re.sub(r"^www\.", "", (urlsplit(url).hostname or "").lower())


def on_file(payers):
    return {host(u) for p in payers for u in (p["contact_url"], p["source_url"]) if u} | {p["email"].split("@")[1].lower() for p in payers if p.get("email")}


def queries(n, each=6):
    """The searches of turn number n."""
    every = [ask.format(kind) for ask in ASKS for kind in KINDS]
    return [every[(n * each + i) % len(every)] for i in range(each)]


def quote(text):
    """The sentence that mentions a fee, or ""."""
    for line in re.split(r"(?<=[.!?])\s+|\n+", text.replace("\u2019", "'")):
        if FEE.search(line):
            return " ".join(line.split()).strip(" #*-")[:220]
    return ""


def find(payers, seen, n, search=reader.search):
    """([(site, url, fee sentence)], [failed searches]). Only sites that speak of both a fee and buying."""
    skip, out, failed = on_file(payers) | set(seen), {}, []

    def one(q):
        try:
            return q, search(q)
        except (RuntimeError, OSError, ValueError) as e:
            return q, e
    with ThreadPoolExecutor(3) as pool:
        for q, got in pool.map(one, queries(n)):
            if isinstance(got, Exception):
                failed.append(f"{q}: " + str(got).splitlines()[0][:120])
                continue
            for title, url, _, block in blocks(got):
                site, words = host(url), re.sub(r"^(?:Title|URL|Published|Author): .*$", "", block, flags=re.M)
                if site and site not in skip and site not in out and not NOT_BUYERS.search(site) and BUYS.search(words) and (said := quote(title + "\n" + words)):
                    out[site] = (site, url, said)
    return list(out.values()), failed
