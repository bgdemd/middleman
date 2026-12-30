"""Rough resale value of an equipment list, from KD Machinery's published medians of its own completed sales.

Source: https://www.kdmachinery.com/price-guide/ (sales since 2020, read 2026-12-30). It covers 30 common CNC and waterjet
models only. It ignores age and condition, it is what a dealer sold for and not what a seller gets, and it is never
quoted to a seller or buyer. Its one use is choosing which buyer to ask first.
"""
import csv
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


def estimate(equipment, prices=None):
    """Return {"resale", "known", "lines"}: total for the lines whose exact model is in the price list."""
    prices = load_prices() if prices is None else prices
    lines = [re.sub(r"^\s*[-*\u2022]\s*", "", x) for x in equipment.splitlines() if x.strip()]
    total = known = 0
    for line in lines:
        hit = next((r for r in prices if re.search(rf"\b{re.escape(r['make'])}\b", line, re.I) and _pattern(r["model"]).search(line)), None)
        if hit:
            known += 1
            total += quantity(line) * hit["median_usd"]
    return {"resale": total, "known": known, "lines": len(lines)}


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
    text = f"{e['known']} of {e['lines']} listed lines match models that KD Machinery typically sells for ${e['resale']:,} in total"
    if fee is None:
        return 0, text + ". This buyer publishes no rate"
    return fee, text + f". Rough guess at your fee: ${fee:,}, before age and condition"
