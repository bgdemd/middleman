"""Watch the pages where buyers publish their finder's fee, and show what changed.

The idea is changedetection.io's: keep the last text, compare, report the lines that differ.
"""
import difflib
import re

from . import reader

ABOUT = re.compile(r"finder|referr|commission|\bfee\b|\bfees\b|\blead|\d\s?%|\$\s?\d|qualif|eligib|exclu", re.I)


def fee_lines(text):
    """Only the lines about fees, so new stock or a changed banner isn't reported."""
    lines = (re.sub(r"[\s*#|_]+", " ", x).strip() for x in text.splitlines())
    return list(dict.fromkeys(x for x in lines if len(x) > 8 and ABOUT.search(x)))


def compare(old, new):
    return [x for x in difflib.unified_diff(old, new, lineterm="", n=0) if x[0] in "+-" and x[:3] not in ("+++", "---")]


def watch(payers, seen, read=reader.read):
    """Return (changes, failed, new seen). A page that can't be read keeps its old text."""
    changes, failed, now = {}, {}, dict(seen)
    for p in payers:
        try:
            lines = fee_lines(read(p["source_url"]))
        except (OSError, ValueError) as e:
            failed[p["name"]] = str(e)[:150]
            continue
        if not lines:
            failed[p["name"]] = "no fee wording found on the page any more" if seen.get(p["id"]) else "no fee wording found"
            continue
        if p["id"] in seen and seen[p["id"]] != lines:
            changes[p["name"]] = compare(seen[p["id"]], lines)
        now[p["id"]] = lines
    return changes, failed, now
