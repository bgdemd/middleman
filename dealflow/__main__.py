import argparse
import datetime as dt
import json
import sys
from pathlib import Path
from zoneinfo import ZoneInfo

from . import fees, paperwork
from .data import load
from .lanes import load_lanes
from .match import usable
from .queue import build, start_here

ROOT = Path(__file__).resolve().parent.parent


def run(a):
    plants, payers, problems = load(a.data)
    lane_items, lane_problems = load_lanes(Path(a.data) / "lanes")
    problems += lane_problems
    if Path(a.state).exists():
        state = json.loads(Path(a.state).read_text())
        if not isinstance(state, dict) or not all(isinstance(v, dict) and v.get("status") for v in state.values()):
            sys.exit(f"{a.state} is not in the expected shape. Rebuild it with import-state.")
    elif a.first_run:
        state = {}
    else:
        sys.exit(f"{a.state} is missing, so opt-outs and sent mail are unknown. Run import-state, or add --first-run if nothing was ever sent.")
    sup = Path(a.data) / "suppressed.txt"
    live, held = build(plants, payers, state, sup.read_text().splitlines() if sup.exists() else [], a.today, lane_items)
    out = Path(a.out)
    (out / "docs").mkdir(parents=True, exist_ok=True)
    for old in (out / "docs").glob("*.json"):
        old.unlink()
    for i in live:
        (out / "docs" / f"{i['id']}.json").write_text(json.dumps(i, indent=1))
    board = {"built_on": str(a.today), "lanes": sorted({i["lane"] for i in live}), "plants": len(plants), "buyers": sum(map(usable, payers)),
             "start": start_here(live, plants, state, a.today), "held": held, "problems": problems}
    (out / "board.json").write_text(json.dumps(board, indent=1))
    print(f"{len(live)} queued, {len(held)} held, {len(problems)} data problems")
    for i in live:
        print(f"{i['score']:>4} {i['kind']:<12} {i['title']}")
    for p in problems:
        print("PROBLEM", p)
    return 1 if problems else 0


def exported(path):
    """Rows of a database export: one JSON object a line. Any unreadable line is an error, never skipped."""
    rows = {}
    for n, line in enumerate(Path(path).read_text().splitlines(), 1):
        if not line.strip():
            continue
        try:
            d = json.loads(line)
            rows[d["id"]] = d["version"], d["data"]
        except (ValueError, KeyError, TypeError):
            sys.exit(f"{path} line {n} is not an exported row. Nothing was done.")
    return rows


def import_state(a):
    rows = {} if a.empty else exported(a.export)
    if not rows and not a.empty:
        sys.exit("The export is empty. If the page's state collection really is empty, use --empty.")
    Path(a.state).write_text(json.dumps({k: v[1] for k, v in rows.items()}, indent=1))
    print(f"{len(rows)} saved to {a.state}")
    return 0


def sync(a):
    """Compare the page's exported queue with out/docs and print the exact database writes needed."""
    live = {} if a.empty else exported(a.export)
    if not live and not a.empty:
        sys.exit("The export is empty. If the page's queue really is empty, use --empty.")
    docs = (Path(a.out) / "docs").resolve()
    want = {f.stem: json.loads(f.read_text()) for f in docs.glob("*.json")}
    files = [{"op": "set", "path": f"queue/{k}", "file_path": str(docs / f"{k}.json"), **({"ifVersion": live[k][0]} if k in live else {})}
             for k in sorted(want) if k not in live or live[k][1] != want[k]]
    deletes = [{"op": "delete", "path": f"queue/{k}", "ifVersion": live[k][0]} for k in sorted(live) if k not in want]
    print(json.dumps({"files": files, "deletes": deletes}))
    return 0


def main():
    ap = argparse.ArgumentParser(prog="dealflow")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="rebuild the approval queue")
    r.add_argument("--data", default=ROOT / "data")
    r.add_argument("--state", default=ROOT / "data" / "state.json")
    r.add_argument("--out", default=ROOT / "out")
    r.add_argument("--today", type=dt.date.fromisoformat, default=dt.datetime.now(ZoneInfo("America/New_York")).date())
    r.add_argument("--first-run", action="store_true")
    m = sub.add_parser("import-state", help="save the page's exported state collection")
    m.add_argument("export", nargs="?", default="/dev/null")
    m.add_argument("--state", default=ROOT / "data" / "state.json")
    m.add_argument("--empty", action="store_true")
    y = sub.add_parser("sync", help="list the page writes needed after a run")
    y.add_argument("export", nargs="?", default="/dev/null")
    y.add_argument("--empty", action="store_true")
    y.add_argument("--out", default=ROOT / "out")
    f = sub.add_parser("fee", help="King Surplus fee for a purchase amount")
    f.add_argument("paid", type=float)
    g = sub.add_parser("agreement")
    g.add_argument("finder")
    g.add_argument("buyer")
    v = sub.add_parser("invoice")
    for name in ("number", "finder", "buyer", "lead"):
        v.add_argument(name)
    v.add_argument("amount", type=float)
    v.add_argument("basis")
    a = ap.parse_args()
    if a.cmd == "run":
        return run(a)
    if a.cmd == "import-state":
        return import_state(a)
    if a.cmd == "sync":
        return sync(a)
    if a.cmd == "fee":
        print(f"${fees.king(a.paid):,.2f}")
    elif a.cmd == "agreement":
        print(paperwork.agreement(a.finder, a.buyer))
    else:
        print(paperwork.invoice(a.number, a.finder, a.buyer, a.lead, a.amount, a.basis, dt.datetime.now(ZoneInfo("America/New_York")).date()))
    return 0


sys.exit(main())
