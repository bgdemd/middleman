"""Find news of plants whose equipment is likely to be sold, and drop everything already known or seen.

Four kinds, as in the README: closings, moves, line shutdowns and new machinery replacing old. Closing hospitals, surgery
and imaging centers come marked "Medical" and go into data/lanes/medical.json, not plants.csv. A few states and topics are
searched each day in turn, so the free search limit covers the whole country every week or so.
"""
import re
from urllib.parse import urlsplit

from . import reader
from .contacts import words

STATES = ("Ohio", "Indiana", "Michigan", "Illinois", "Pennsylvania", "Wisconsin", "North Carolina", "Texas", "California", "Tennessee", "Georgia", "Kentucky", "South Carolina",
          "New York", "Alabama", "Missouri", "Minnesota", "Iowa", "Virginia", "Massachusetts", "New Jersey", "Connecticut", "Washington", "Arkansas", "Mississippi", "Kansas", "Oregon", "Florida")
ABBR = dict(zip(STATES, "OH IN MI IL PA WI NC TX CA TN GA KY SC NY AL MO MN IA VA MA NJ CT WA AR MS KS OR FL".split()))
TOPICS = ("manufacturer closing plant {year} food processing packaging", "plastics injection molding plant closing {year}", "machine shop owner retiring closing after decades {year}",
          "manufacturer moving production consolidating plants {year}", "plant replaces packaging line with new line {year} investment", "stamping OR fabrication plant to close {year}",
          "printing plant closing {year}", "company to install new press line replacing old equipment {year}")
CARE = ("hospital closing permanently {year} last day", "ambulatory surgery center closing permanently {year}", "imaging center MRI CT closing permanently {year}")
MEDICAL = re.compile(r"hospital|surg(?:ery|ical)|imaging|radiology|medical center|\bASC\b", re.I)
PARTIAL = re.compile(r"labor and delivery|maternity|birth|pediatric|emergency (?:room|department)|unit\b|inpatient|psychiatric|temporar", re.I)
SIGNAL = re.compile(r"clos(?:e|es|ed|ing|ure)|shut(?:s|ting)?(?: ?down)?|shutter|wind(?:ing)? down|cease|consolidat|relocat|mov(?:e|es|ing) production|retir|replac|new (?:\w+ ){0,3}(?:line|press|equipment)|layoff|lay off|warn", re.I)
MAKES = re.compile(r"plant|factory|manufactur|mill\b|foundry|bakery|brewery|facility|production|fabricat|machine shop|press|packag", re.I)
SOLD = re.compile(r"auction|liquidation sale|bid\b|for sale", re.I)
ABROAD = re.compile(r"\.(?:ca|nz|uk|au|in|de|eu|ie|cn|jp|fr|za)$|(?:^|\.)(?:canadian|ctvnews|cbc|printcan|tctranscontinental)\b")
OLD = re.compile(r"\b(?:19\d\d|20[01]\d|202[0-4])\b")


def queries(day, states=4, topics=3):
    """Today's searches: the next few states and topics in turn."""
    n, year = day.toordinal(), day.year + (day.month > 9)
    pick = lambda pool, k: [pool[(n * k + i) % len(pool)] for i in range(k)]
    return ([f"{s} plant closing {year} manufacturing employees WARN notice" for s in pick(STATES, states)] + [t.format(year=year) for t in pick(TOPICS, topics)]
            + [CARE[n % len(CARE)].format(year=year)])


def results(text):
    for block in re.split(r"\n(?=Title: )", text):
        title, url = re.search(r"^Title: (.+)$", block, re.M), re.search(r"^URL: (\S+)", block, re.M)
        if title and url and title[1].strip() != "N/A":
            yield title[1].strip(), url[1]


def is_known(title, companies, plants=()):
    """Does the headline name a company we already have? Its first two distinctive words must both appear.

    Not when it names a state where none of that company's plants on file are: that is another plant.
    """
    text = set(re.findall(r"[a-z0-9]+", title.lower()))
    hits = {c for c in companies if (w := words(c)) and all(x in text for x in w[:2])}
    if not hits:
        return False
    named = {ABBR[s] for s in STATES if re.search(rf"\b{s}\b", title)}
    filed = [p for p in plants if p["company"] in hits]
    return not named or {p["company"] for p in filed} != hits or bool(named & {p["state"] for p in filed})


def find(day, companies, seen, search=reader.search, limit=None, plants=()):
    """Return ([(title, url)], [failed searches]). `seen` is a set of links already shown."""
    new, failed, had = [], [], set(seen)
    for q in queries(day)[:limit]:
        try:
            text = search(q, 10)
        except (OSError, ValueError) as e:
            failed.append(f"{q}: {str(e)[:80]}")
            continue
        for title, url in results(text):
            medical = bool(MEDICAL.search(title)) and not PARTIAL.search(title)
            if url in had or not SIGNAL.search(title) or not (medical or MAKES.search(title)) or SOLD.search(title) or OLD.search(title) or ABROAD.search(urlsplit(url).hostname or "") or is_known(title, companies, plants):
                continue
            had.add(url)
            new.append(("Medical: " * medical + title, url))
    return new, failed
