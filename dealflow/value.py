"""Rough resale value of an equipment list, from KD Machinery's published medians of its own completed sales.

Source: https://www.kdmachinery.com/price-guide/ (sales since 2020, read 2026-12-30). It covers 30 common CNC and waterjet
models only. Age: Open Factory (https://open-factory.com/articles/used-cnc-auction-index/, CC BY 4.0) found that Haas auction
prices keep 83.6% of their value a year. KD doesn't say how old its sold machines were; treating them as 10 years old puts
five VF-2SS auction results from 2004 to 2020 models close to this estimate, so machines older than that are marked down. It ignores condition, it is what a dealer sold for and not what a seller gets, and it is never
quoted to a seller or buyer. Its one use is choosing which buyer to ask first.
"""
import csv
import datetime as dt
import re
from pathlib import Path

from .fees import king

PAID_SHARE = 40_000 / 55_000  # EZ Systems' own worked example: bought at $40,000, sold at $55,000


def load_prices(path=Path(__file__).resolve().parent.parent / "data" / "prices.csv"):
    with open(path, newline="", encoding="utf-8") as f:
        rows = [{**r, "median_usd": int(r["median_usd"])} for r in csv.DictReader(f)]
    return sorted(rows, key=lambda r: -len(r["model"]))  # longest first, so VF-2SS is never read as VF-2


def _pattern(model):
    parts = re.findall(r"[A-Za-z]+|\d+", model)
    return re.compile(r"(?<![A-Za-z0-9])" + r"[\s/-]*".join(map(re.escape, parts)) + r"(?![A-Za-z0-9]|[-/]\d)", re.I)


def quantity(line):
    m = re.match(r"\s*(?:qty:?\s*)?\(?(\d{1,2})\)?\s*(?:x\b|ea\b)?,?\s+(?=[A-Za-z(]|(?:19|20)\d\d\b)", line, re.I)
    return int(m[1]) if m and int(m[1]) else 1


RETAINED, TYPICAL_AGE = .836, 10


def aged(price, line, year):
    built = re.search(r"\b(19[6-9]\d|20[0-4]\d)\b", line)
    old = max(0, year - int(built[1]) - TYPICAL_AGE) if built else 0
    return price * RETAINED ** old


# Injection molding machines by clamp tonnage: the LOW end of Meadoworks' published ranges for working machines
# (https://www.meadoworks.com/resources/used-injection-molding-machine-value-guide, January 2026).
TONNAGE = ((200, 15_000), (500, 40_000), (1000, 75_000), (float("inf"), 150_000))
MOLDING = re.compile(r"inject|\b(?:engel|arburg|krauss|sumitomo|demag|nissei|jsw|milacron|haitian|husky|negri|toyo)\b", re.I)


def molding(line):
    tons = re.search(r"\b(\d{1,2},\d{3}|\d{2,4})\s*-?\s*(?:us\s*)?t(?:on(?:ne)?s?)?\b", line, re.I)
    if tons and MOLDING.search(line):
        size = int(tons[1].replace(",", ""))
        return next(low for top, low in TONNAGE if size < top)
    return 0


def estimate(equipment, prices=None, year=None):
    """Return {"resale", "known", "lines"}: total for the lines whose exact model is in the price list."""
    prices = load_prices() if prices is None else prices
    lines = [re.sub(r"^\s*[-*\u2022]\s*", "", x) for x in equipment.splitlines() if x.strip()]
    year = year or dt.date.today().year
    total = known = 0
    for line in lines:
        hit = next((r for r in prices if re.search(rf"\b{re.escape(r['make'])}\b", line, re.I) and _pattern(r["model"]).search(line)), None)
        if hit:
            known += 1
            total += quantity(line) * aged(hit["median_usd"], line, year)
        elif molding(line):
            known += 1
            total += quantity(line) * molding(line)
    return {"resale": round(total), "known": known, "lines": len(lines)}


def fee_guess(payer, resale):
    """What this buyer's published terms would pay at that resale value, or None if it publishes no rate."""
    paid = resale * PAID_SHARE
    if payer["rules"].get("schedule") == "king":
        return round(king(paid))
    share = payer["rules"].get("profit_share")
    return round((resale - paid) * share) if share else None


def note(payer, equipment):
    """(fee guess or 0, a sentence for the person). Empty sentence if no listed model has a price."""
    e = estimate(equipment)
    if not e["known"]:
        return 0, ""
    fee = fee_guess(payer, e["resale"])
    text = f"{e['known']} of {e['lines']} listed lines match models with a published price, worth roughly ${e['resale']:,} at a dealer"
    if fee is None:
        return 0, text + ". This buyer publishes no rate"
    return fee, text + f". Rough guess at your fee: ${fee:,}, before condition"
