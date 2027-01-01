"""Machines that buyers publicly ask for, matched with what sellers have. Marketplaces call these wanted ads or wish lists.

`data/wanted_pages.csv` lists the pages: name, url, and the buyer's id in payers.csv if it is one. `data/wanted.json` keeps the lines read.
A match is a hint for the person: two lines share a model number, or a maker and a kind of machine.
"""
import csv
import datetime as dt
import json
import re

from . import reader
from .answers import MACHINE

DAYS = 7      # a page is read again after this long
KEEP = 400    # lines kept for one page
CONTACT = re.compile(r"@|https?:|\(?\d{3}\)?[ .-]\d{3}[ .-]\d{4}|^(?:phone|fax|category|manufacturer|oem|year|url|date|copyright|call us)\b", re.I)
CHAT = re.compile(r"\bwanteds?\b|\bfill out\b|\b[A-Z]{2},? \d{5}\b|\b(?:we|us|our|you|your|please|click|contact)\b", re.I)
KIND = re.compile(MACHINE.pattern + r"|centrifuge|sifter|screener|kettle|blender|former|cooker|cooler|scale|analyzer|spectromet|microscope|reactor|roller|header|forge|crusher|conveyor|depositor|stuffer|bagger|cartoner|feeder|baler|vaporizer|evaporator|homogenizer|switchgear|transformer|breaker|motor|chiller", re.I)
MODEL = re.compile(r"\b(?=[A-Za-z0-9/-]*\d)(?=[A-Za-z0-9/-]*[A-Za-z])[A-Za-z0-9][A-Za-z0-9/-]{2,}\b")
SIZE = re.compile(r"^\d+(?:st|nd|rd|th|x|v|kw|hp|hz|mm|cm|in|ft|lb|lbs|ton|tons|t|kg|gal|oz|m|s|k|ph|phase|amp|axis)?$", re.I)
COMMON = set("""with and for the new used machine machines equipment line lines system unit units model type automatic stainless steel large small late good complete needed plant wanted type year or from head heads single double triple
    front back side high speed capacity table size sizes other also any older newer runs running working condition vertical horizontal hydraulic electric pneumatic rotary cnc axis tool tools serial number made built industrial heavy duty light bench pilot scale""".split())


def lines(text):
    """The lines of a wanted page that name a machine, without contact details and sales talk."""
    out = []
    for x in text.splitlines():
        x = re.sub(r"\s+", " ", re.sub(r"^[\s#*\-|]+|\([^()]*@[^()]*\)|[*|]", " ", x)).strip(" -:")
        if 4 < len(x) <= 160 and not CONTACT.search(x) and not CHAT.search(x) and (KIND.search(x) or MODEL.search(x)) and re.search(r"[A-Za-z]{3}", x):
            out.append(x)
    return list(dict.fromkeys(out))[:KEEP]


def _parts(line):
    models = {re.sub(r"[^a-z0-9]", "", m.lower()) for m in MODEL.findall(line) if not SIZE.match(m)}
    kinds = {m.group(0).lower().rstrip("s") for m in KIND.finditer(line)}
    makers = {w.lower() for w in re.findall(r"\b[A-Z][A-Za-z]{3,}\b", line) if w.lower() not in COMMON and not KIND.search(w)}
    return {m for m in models if len(m) > 3 or len(m) == 3 and not m.isalpha()}, kinds, makers


def matches(equipment, wanted):
    """[(what the seller has, what is wanted)] for lines that seem to be about the same machine."""
    ads = [(w, *_parts(w)) for w in wanted]
    out = []
    for have in (x.strip(" -*\u2022\t") for x in (equipment or "").splitlines()):
        if not have:
            continue
        models, kinds, makers = _parts(have)
        for ad, m, k, who in ads:
            if models & m and (makers & who or kinds & k or not who) or makers & who and kinds & k:
                out.append((have, ad))
    return out


def pages(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def refresh(rows, saved, today, read=reader.read):
    """(saved lines with pages older than a week read again, [failures]). A page that can't be read keeps its old lines."""
    out, failed = dict(saved), []
    for r in rows:
        if out.get(r["url"], {}).get("read", "") > str(today - dt.timedelta(days=DAYS)):
            continue
        try:
            found = lines(read(r["url"]))
        except (OSError, ValueError) as e:
            failed.append(f"{r['name']}: {str(e).splitlines()[0][:100]}")
            continue
        if not found:
            failed.append(f"{r['name']}: no machines found on the page any more")
            continue
        out[r["url"]] = {"read": str(today), "lines": found}
    return out, failed


def by_buyer(data_dir):
    """{buyer id: lines it wants} for buyers in payers.csv."""
    try:
        saved = json.loads((data_dir / "wanted.json").read_text())
        return {r["payer"]: saved[r["url"]]["lines"] for r in pages(data_dir / "wanted_pages.csv") if r["payer"] and r["url"] in saved}
    except FileNotFoundError:
        return {}
