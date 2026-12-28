import argparse
import datetime as dt
import json
import sys
from pathlib import Path
from zoneinfo import ZoneInfo

from . import fees, paperwork
from .data import load
from .match import usable
from .queue import build

ROOT = Path(__file__).resolve().parent.parent


def run(a):
    plants, payers, problems = load(a.data)
    state = json.loads(Path(a.state).read_text()) if Path(a.state).exists() else {}
    sup = Path(a.data) / "suppressed.txt"
    live, held = build(plants, payers, state, sup.read_text().splitlines() if sup.exists() else [], a.today)
    out = Path(a.out)
    (out / "docs").mkdir(parents=True, exist_ok=True)
    for old in (out / "docs").glob("*.json"):
        old.unlink()
    for i in live:
        (out / "docs" / f"{i['id']}.json").write_text(json.dumps(i, indent=1))
    board = {"built_on": str(a.today), "plants": len(plants), "buyers": sum(map(usable, payers)),
             "held": held, "problems": problems}
    (out / "board.json").write_text(json.dumps(board, indent=1))
    print(f"{len(live)} queued, {len(held)} held, {len(problems)} data problems")
    for i in live:
        print(f"{i['score']:>4} {i['kind']:<12} {i['title']}")
    for p in problems:
        print("PROBLEM", p)
    return 1 if problems else 0


def main():
    ap = argparse.ArgumentParser(prog="dealflow")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="rebuild the approval queue")
    r.add_argument("--data", default=ROOT / "data")
    r.add_argument("--state", default=ROOT / "data" / "state.json")
    r.add_argument("--out", default=ROOT / "out")
    r.add_argument("--today", type=dt.date.fromisoformat, default=dt.datetime.now(ZoneInfo("America/New_York")).date())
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
    if a.cmd == "fee":
        print(f"${fees.king(a.paid):,.2f}")
    elif a.cmd == "agreement":
        print(paperwork.agreement(a.finder, a.buyer))
    else:
        print(paperwork.invoice(a.number, a.finder, a.buyer, a.lead, a.amount, a.basis, dt.date.today()))
    return 0


sys.exit(main())
