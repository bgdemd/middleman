"""New rows from the official state closing-notice lists, through warn-scraper (Big Local News, Apache-2.0).

Optional: pip install warn-scraper. Each state's own columns are kept. A row is new if it wasn't there last time.
"""
import csv
import json
from pathlib import Path


def fetch(state_code, folder):
    from warn.runner import Runner
    return Runner(folder / "exports", folder / "cache").scrape(state_code)


def new_rows(state_code, folder, fetch=fetch):
    """Return (new rows, seen file, all row keys). Save the keys with remember() once the rows are dealt with."""
    folder = Path(folder)
    with open(fetch(state_code, folder), newline="", encoding="utf-8") as f:
        rows = [{k: v for k, v in r.items() if k} for r in csv.DictReader(f)]
    if not rows:
        raise ValueError("the list came back empty")
    key = lambda r: json.dumps(r, sort_keys=True)
    seen_file = folder / f"seen-{state_code}.json"
    seen = set(json.loads(seen_file.read_text())) if seen_file.exists() else set()
    rows = {key(r): r for r in rows}  # some states repeat every row
    return [r for k, r in rows.items() if k not in seen], seen_file, sorted(seen | set(rows))


def remember(seen_file, keys):
    seen_file.write_text(json.dumps(keys))
