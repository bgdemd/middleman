import argparse
import datetime as dt
import contextlib
import io
import json
import re
import sys
from pathlib import Path
from zoneinfo import ZoneInfo

from . import answers, attachments, auctions, contacts, fees, gdelt, inbox, leads, listings, names, notices, paperwork, pdf, reader, spam, statepages, terms, warnlists
from .data import load
from .lanes import load_lanes
from .match import usable
from .outbox import outbox
from .queue import LISTING_DAYS, build
from .replies import back_on, report, results, sort_reply

ROOT = Path(__file__).resolve().parent.parent


def saved_state(path):
    if not Path(path).exists():
        sys.exit(f"{path} is missing. Export the page's state and run import-state first.")
    return json.loads(Path(path).read_text())


CLEARED_DAYS = 45
GONE_DAYS = 120  # a first email about machinery that left long ago only wastes everyone's time


def run(a):
    plants, payers, problems = load(a.data)
    for x in plants:
        if x["closing_date"] and (a.today - x["closing_date"]).days > GONE_DAYS and not x.get("hold"):
            x["hold"] = "closed over four months ago, so the machinery has probably gone"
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
             "held": held, "problems": problems, "results": results(state)}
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
    for n, line in enumerate(Path(path).read_text().split("\n"), 1):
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


def worth_writing(old, new):
    """Has anything changed besides the "Fits N of M plants" count (and the points it gives) that moves with every added plant?"""
    count = re.compile(r"^Fits \d+ of \d+ plants$")
    same = lambda d: {**d, "why": [w for w in d.get("why", []) if not count.match(str(w))]}
    a, b = same(old), same(new)
    if new.get("kind") == "buyer_terms" and abs((old.get("score") or 0) - (new.get("score") or 0)) <= 25:
        a.pop("score", None), b.pop("score", None)
    return a != b


def sync(a):
    """Compare the page's exported queue with out/docs and print the exact database writes needed."""
    live = {} if a.empty else exported(a.export)
    if not live and not a.empty:
        sys.exit("The export is empty. If the page's queue really is empty, use --empty.")
    docs = (Path(a.out) / "docs").resolve()
    want = {f.stem: json.loads(f.read_text()) for f in docs.glob("*.json")}
    files = [{"op": "set", "path": f"queue/{k}", "file_path": str(docs / f"{k}.json"), **({"ifVersion": live[k][0]} if k in live else {})}
             for k in sorted(want) if k not in live or worth_writing(live[k][1], want[k])]
    deletes = [{"op": "delete", "path": f"queue/{k}", "ifVersion": live[k][0]} for k in sorted(live) if k not in want]
    print(json.dumps({"files": files, "deletes": deletes}))
    return 0


def send_list(a):
    """Write today's automatic emails to out/outbox: one claim file each, plus outbox.json with the exact messages."""
    settings = exported(a.settings) if a.settings else {}
    doc = lambda k: settings.get(k, (0, {}))[1]
    out = Path(a.out)
    items = [json.loads(f.read_text()) for f in (out / "docs").glob("*.json")]
    if not a.whole_day and not inbox.fresh(Path(a.state), dt.datetime.now()):
        # A company that answered an hour ago must not get "I wrote last week and heard nothing".
        items = [i for i in items if i["kind"] != "follow_up"]
        print("Follow-ups are left out: replies haven't been read in the last 2 hours. Run inbox first")
    log = ROOT / "data" / "auction_checks.json"
    wait = auctions.unchecked(items, json.loads(log.read_text()) if log.exists() else {}, a.today)
    if wait:
        items = [i for i in items if i["id"] not in wait]
        print(f"{len(wait)} factory emails wait for an auction check. Run auctions, and look at what it finds")
    board = json.loads((out / "board.json").read_text())
    if board["built_on"] != str(a.today):
        sys.exit("The queue wasn't built today. Run import-state and run first.")
    sup = ROOT / "data" / "suppressed.txt"
    messages, reason = outbox(items, saved_state(a.state), doc("me"), doc("auto"), sup.read_text().splitlines() if sup.exists() else [], a.today,
                              None if a.whole_day else dt.datetime.now(ZoneInfo("America/New_York")))
    box = out / "outbox"
    box.mkdir(parents=True, exist_ok=True)
    for old in box.glob("*.json"):
        old.unlink()
    for m in messages:
        (box / f"{m['id']}.json").write_text(json.dumps(m.pop("claim"), indent=1))
    (out / "outbox.json").write_text(json.dumps(messages, indent=1))
    print(f"{len(messages)} to send" + (f": {reason}" if reason else ""))
    for m in messages:
        print(f"{m['id']}  {m['to']}")
    return 0


def turn(a):
    """The hourly sending steps in order. Prints the one thing to do next, or the messages to send. Never skips a step."""
    auto, me = (exported(a.settings).get(k, (0, {}))[1] for k in ("auto", "me"))
    state, now = Path(a.state), dt.datetime.now()
    if auto.get("on") is not True or not me.get("name"):
        print("OFF: automatic sending is off or the name is missing. Send nothing")
        return 0
    if not state.exists() or now - dt.datetime.fromtimestamp(state.stat().st_mtime) > dt.timedelta(minutes=30):
        print("NEXT: export the page's state and run import-state, then run this again")
        return 1
    if not inbox.fresh(state, now):
        print("\n".join(["NEXT: run these Gmail searches (pageSize 50, and every further page), then inbox FILES (or inbox --none), then this again", *inbox.queries(json.loads(state.read_text()), inbox.since(state, now))]))
        return 1
    if inbox.unsaved(state):
        print("NEXT: apply the changes inbox printed, export the page's state and run import-state, then run this again")
        return 1
    a.whole_day, a.data, a.first_run = False, ROOT / "data", False
    with contextlib.redirect_stdout(io.StringIO()) as quiet:
        bad = run(a)
    if bad:
        print("STOP: the queue has data problems. Fix them first\n" + "\n".join(x for x in quiet.getvalue().splitlines() if x.startswith("PROBLEM")))
        return 1
    return send_list(a)


def auction_check(a):
    """Every plant that could be emailed. Exit code 1 means something needs a look before sending."""
    plants = [p for p in load(ROOT / "data")[0] if not p.get("hold") and (p["email"] or p.get("form_url"))]
    plants.sort(key=lambda p: (not p["email"], -(p["employees"] or 0)))
    log = ROOT / "data" / "auction_checks.json"  # last clean check of each plant, so the free search limit goes to the rest
    seen = json.loads(log.read_text()) if log.exists() else {}
    recent = str(a.today - dt.timedelta(days=7))
    plants = [p for p in plants if seen.get(p["id"], "") <= recent][:a.limit]
    found, failed = auctions.check(plants)
    cleared_log = ROOT / "data" / "auction_cleared.json"  # pages opened and found harmless, asked about again after CLEARED_DAYS because lists change
    cleared = json.loads(cleared_log.read_text()) if cleared_log.exists() else {}
    for k in a.looked:
        cleared.setdefault(k, {}).update({url: str(a.today) for _, url in found.get(k, [])})
    if a.looked:
        cleared_log.write_text(json.dumps(cleared, indent=1, sort_keys=True) + "\n")
    still = str(a.today - dt.timedelta(days=CLEARED_DAYS))
    found = {k: new for k, v in found.items() if (new := [x for x in v if cleared.get(k, {}).get(x[1], "") <= still])}
    seen.update({p["id"]: str(a.today) for p in plants if p["id"] not in found and p["id"] not in failed})
    log.write_text(json.dumps(seen, indent=1, sort_keys=True) + "\n")
    print(f"{len(plants)} plants checked, {len(found)} with a possible sale, {len(failed)} not checked")
    for pid, h in found.items():
        print(f"LOOK {pid}")
        for title, url in h:
            print(f"     {title[:110]} | {url}")
    for pid, e in failed.items():
        print(f"NOT CHECKED {pid}: {e}")
    return 1 if found or failed else 0


def spam_check(a):
    items = [json.loads(f.read_text()) for f in sorted((ROOT / "out" / "docs").glob("*.json"))]
    bad = n = 0
    for pid, score, rules in spam.check(i for i in items if i["to"]):
        n += 1
        if score >= spam.LIMIT:
            bad += 1
            print(f"FIX {pid}: {score} {', '.join(rules)}")
        elif a.all:
            print(f"ok  {pid}: {score} {', '.join(rules)}")
    print(f"{n} emails scored, {bad} at {spam.LIMIT} or more")
    return 1 if bad else 0


def find_leads(a):
    """News links about companies not in the system. They're a start: read the page before adding a row.

    A link stays on the list until it is marked done, so nothing found is lost when a run ends early.
    """
    log = ROOT / "data" / "lead_links.json"
    seen = json.loads(log.read_text()) if log.exists() else {}
    failed = []
    for url in a.done:
        if url not in seen:
            print(f"NOT ON THE LIST {url}")
            failed.append(url)
            continue
        seen[url]["done"] = True
    if not a.done:
        items = load_lanes(ROOT / "data" / "lanes")[0]
        plants = load(ROOT / "data")[0]
        companies = {p["company"] for p in plants} | {c for i in items for c in i["companies"]}
        if not a.list:
            new, failed = leads.find(a.today, companies, seen, plants=plants)
            more, bad = statepages.find(a.today, companies, seen, plants)
            new, failed = new + more, failed + bad
            read, until = ROOT / "data" / "news_read.json", dt.datetime.now(dt.timezone.utc).replace(tzinfo=None) - dt.timedelta(minutes=30)
            since = dt.datetime.fromisoformat(json.loads(read.read_text())["until"]) if read.exists() else until - gdelt.LONGEST
            more, bad = gdelt.find(since, until, companies, {**seen, **{url: {"title": title} for title, url in new}}, plants)
            new, failed = new + more, failed + bad
            if not bad:  # after a failure the same hours are read again next time
                read.write_text(json.dumps({"until": until.isoformat(timespec="minutes")}) + "\n")
            seen |= {url: {"title": title[:130], "found": str(a.today)} for title, url in new}
        todo = [(u, r) for u, r in seen.items() if not r.get("done") and (r["title"].startswith((statepages.AGAIN, gdelt.NEWS)) or not leads.is_known(r["title"], companies, plants))]
        for url, r in todo:
            print(f"{r['found']}  {r['title']}\n     {url}")
        print(f"{len(todo)} links to read")
        for f in failed:
            print(f"NOT SEARCHED {f}")
    old = str(a.today - dt.timedelta(days=180))
    log.write_text(json.dumps({k: r for k, r in seen.items() if r["found"] > old}, indent=1, sort_keys=True) + "\n")
    return 1 if failed else 0


def check_listings(a):
    """Open every property listing in the lane files again. Still for sale: the date is updated. Anything else is printed."""
    look = 0
    for path in sorted((ROOT / "data" / "lanes").glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        changed = False
        for i in data["items"]:
            if not i.get("seen_on") or i.get("hold") or i["seen_on"] >= str(a.today):
                continue
            # A news page has no sale status to read, so it needs opening only when its date is about to run out.
            if data["lane"] != "wholesaling" and (a.today - dt.date.fromisoformat(i["seen_on"])).days < LISTING_DAYS:
                continue
            try:
                found = listings.status(reader.read(i["source"]))
            except (OSError, ValueError) as e:
                found = f"not read: {str(e)[:80]}"
            if found == "live":
                i["seen_on"], changed = str(a.today), True
            elif found == "gone":
                i["hold"], changed = f"no longer for sale when checked on {a.today}", True
            if found not in ("live", "gone"):
                look += 1
            print(f"{found:<8} {i['title']}" + ("" if found in ("live", "gone") else f"\n     LOOK {i['source']}"))
        if changed:
            path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return 1 if look else 0


def find_contacts(a):
    """Published inboxes for plants that have no email yet. Remembers what was searched for 14 days."""
    log = ROOT / "data" / "contact_checks.json"
    seen = json.loads(log.read_text()) if log.exists() else {}
    recent = str(a.today - dt.timedelta(days=14))
    plants = [p for p in load(ROOT / "data")[0] if not p.get("hold") and not p["email"] and seen.get(p["id"], "") <= recent]
    # A plant with only a web form needs the person's hands, so an address for it saves them work too. Those come second.
    plants.sort(key=lambda p: (bool(p.get("form_url")), -(p["employees"] or 0)))
    failed = 0
    for p in plants[:a.limit]:
        try:
            emails, hints, pages = contacts.find(p)
        except ValueError as e:
            failed += 1
            print(f"NOT CHECKED {p['id']}: {e}")
            continue
        seen[p["id"]] = str(a.today)
        print(f"{'FOUND' if emails else 'PAGE ' if pages else 'none '} {p['id']}")
        for e, url in list(emails.items())[:5]:
            print(f"     {e}  on {url}")
        for url in pages[:3]:
            print(f"     form? {url}")
        for e, url in list(hints.items())[:3] if not emails else ():
            print(f"     hint, not proof: {e}  on {url}")
    log.write_text(json.dumps(seen, indent=1, sort_keys=True) + "\n")
    return 1 if failed else 0


def check_inboxes(a):
    """Is each address we would write to still on the page it came from? A dead address bounces and hurts the sending account."""
    plants, payers, _ = load(ROOT / "data")
    rows = [(p["company"], p["email"], p["contact_url"]) for p in plants if p["email"] and not p.get("hold")] + [(p["name"], p["email"], p["contact_url"]) for p in payers if p["email"] and usable(p)]
    rows += [(i["title"], i["to"], i["source"]) for i in load_lanes(ROOT / "data" / "lanes")[0] if i["to"] and not i.get("hold")]
    rows = list({r[1].lower(): r for r in rows}.values())
    log = ROOT / "data" / "inbox_checks.json"
    seen = json.loads(log.read_text()) if log.exists() else {}
    old = str(a.today - dt.timedelta(days=30))
    look = 0
    for name, email, url in [r for r in rows if seen.get(r[1].lower(), "") <= old][:a.limit]:
        try:
            try:
                found = bool(url) and email.lower() in reader.read(url).lower()
            except (OSError, ValueError):
                found = False
            # Some addresses came from another page of the same company, so look for it by name before giving up.
            if found or email.lower() in reader.search(f'"{email}" {name}', 8).lower():
                seen[email.lower()] = str(a.today)
                continue
            why = "address not found on its page or anywhere else"
        except (OSError, ValueError) as e:
            why = f"not checked: {str(e)[:90]}"
        look += 1
        print(f"LOOK {name}  {email}: {why}\n     {url}")
        if "rate limit" in why:
            break
    log.write_text(json.dumps(seen, indent=1, sort_keys=True) + "\n")
    print(f"{sum(seen.get(r[1].lower(), '') > old for r in rows)} of {len(rows)} addresses confirmed in the last 30 days")
    return 1 if look else 0


def coverage(a):
    """Which buyers could pay for each queued kind of machinery. One buyer's no must never end a deal."""
    plants, payers, _ = load(ROOT / "data")
    thin = 0
    for tag in sorted({t for p in plants for t in p["machinery"]}):
        special = [p["name"] for p in payers if usable(p) and tag in p["buys"]]
        wide = [p["name"] for p in payers if usable(p) and tag not in p["buys"] and p["buys"] & {"general", "whole_plant"}]
        asks = sum(p["tier"] == "ask" and bool(p["buys"] & {tag, "general", "whole_plant"}) for p in payers)
        thin += len(special) + len(wide) < 3
        print(f"{tag:<14}{sum(tag in p['machinery'] for p in plants):>3} plants  {len(special) + len(wide):>2} pay a fee, {asks} more to ask"
              + (f"  | buys this kind: {', '.join(special)}" if special else "  | general buyers only"))
    return 1 if thin else 0


def watch_terms(a):
    log = ROOT / "data" / "fee_pages.json"
    payers = [p for p in load(ROOT / "data")[1] if p["tier"] == "fee_published"]
    # The other kinds of deal rest on published terms too: a referral page that changed makes our email wrong.
    payers += [{"id": i["id"], "name": f"{i['title']} ({i['lane']})", "source_url": i["source"]} for i in load_lanes(ROOT / "data" / "lanes")[0] if i["role"] == "payer" and not i.get("hold")]
    changes, failed, now = terms.watch(payers, json.loads(log.read_text()) if log.exists() else {})
    log.write_text(json.dumps(now, indent=1, sort_keys=True, ensure_ascii=False) + "\n")
    print(f"{len(payers)} fee pages, {len(changes)} changed, {len(failed)} not read")
    for name, lines in changes.items():
        print(f"CHANGED {name}")
        print("\n".join("  " + x[:300] for x in lines[:20]))
    for name, why in failed.items():
        print(f"NOT READ {name}: {why}")
    return 1 if changes or failed else 0


def warn_lists(a):
    failed = 0
    for code in a.states:
        try:
            rows, seen_file, keys = warnlists.new_rows(code.lower(), ROOT / "out" / "warn")
        except Exception as e:  # each state site breaks in its own way; the others must still run
            failed += 1
            print(f"=== {code}: NOT READ: {str(e)[:200]}")
            continue
        print(f"=== {code}: {len(rows)} new")
        for r in rows[:a.limit]:
            print(json.dumps({k: v for k, v in r.items() if v}))
        if len(rows) > a.limit:
            print(f"... {len(rows) - a.limit} more not shown, nothing marked as seen. Raise --limit.")
        else:
            warnlists.remember(seen_file, keys)
    return 1 if failed else 0


def notice_list(a):
    today = dt.datetime.now(ZoneInfo("America/New_York")).date()
    least = a.jobs if a.jobs is not None else 10 if a.medical else 40
    try:
        rows, skipped, newest = notices.new(notices.download(), today - dt.timedelta(days=a.days), today, least, a.medical)
    except (OSError, ValueError) as e:
        sys.exit(f"NOT READ: {e}")
    try:
        rows = notices.best_first(rows + notices.michigan(notices.download(notices.MICHIGAN), today, least, a.medical))
    except (OSError, ValueError, KeyError) as e:
        print(f"MICHIGAN NOT READ: {str(e)[:150]}")
    have, plants = companies(), load(ROOT / "data")[0]
    fresh = []
    for r in rows:
        on_file = {k for n in notices.also_called(r["company"]) for k in names.known(n, have)}
        other = notices.another_plant(r, on_file, plants)
        if not on_file or other:
            fresh.append({**r, **({"on_file_elsewhere": other} if other else {})})
    print(f"{len(fresh)} to look up, {len(rows) - len(fresh)} already in the system, {skipped} clearly not {'medical sites' if a.medical else 'factories'}. Newest notice loaded {newest}.")
    if today - newest > dt.timedelta(days=14):
        print("STALE: nothing new in this file for two weeks. Use `warn` and the states' own pages.")
    for r in fresh[:a.limit]:
        near = sorted({m for n in notices.also_called(r["company"]) for m in names.maybe(n, have) + names.inside(n, have)})
        town = [c for c in notices.same_town(r, plants) if c not in near]
        print(json.dumps({**r, **({"may_be": near} if near else {}), **({"on_file_in_that_town": town} if town else {})}))
    if len(fresh) > a.limit:
        print(f"... {len(fresh) - a.limit} more not shown. Raise --limit.")
    return 0


def companies():
    """Every company already in the system, in any role, held plants included, so nobody looks at one twice."""
    plants, payers, _ = load(ROOT / "data")
    return {p["company"] for p in plants} | {p["name"] for p in payers} | {c for i in load_lanes(ROOT / "data" / "lanes")[0] for c in i["companies"]}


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
    o = sub.add_parser("outbox", help="list today's automatic emails, if the person has turned them on")
    o.add_argument("settings", nargs="?", help="the page's exported settings collection")
    o.add_argument("--state", default=ROOT / "data" / "state.json")
    o.add_argument("--out", default=ROOT / "out")
    o.add_argument("--today", type=dt.date.fromisoformat, default=dt.datetime.now(ZoneInfo("America/New_York")).date())
    o.add_argument("--whole-day", action="store_true", help="preview all of today's emails, ignoring the hour. Never send from this")
    w = sub.add_parser("read", help="print whole web pages")
    w.add_argument("urls", nargs="+")
    q = sub.add_parser("search", help="search the web")
    q.add_argument("query")
    au = sub.add_parser("auctions", help="look for announced auctions of queued plants not checked in the last 7 days")
    au.add_argument("--limit", type=int, default=25)
    au.add_argument("--looked", nargs="*", default=[], help="plant ids whose links you opened and found harmless")
    au.add_argument("--today", type=dt.date.fromisoformat, default=dt.datetime.now(ZoneInfo("America/New_York")).date())
    ld = sub.add_parser("leads", help="today's lead searches, without anything known or seen before")
    ld.add_argument("--list", action="store_true", help="only show what is still to read, without searching")
    ld.add_argument("--done", nargs="+", default=[], metavar="URL", help="links dealt with")
    ld.add_argument("--today", type=dt.date.fromisoformat, default=dt.datetime.now(ZoneInfo("America/New_York")).date())
    ic = sub.add_parser("inboxes", help="is every address we'd write to still on the page it came from?")
    ic.add_argument("--limit", type=int, default=40)
    ic.add_argument("--today", type=dt.date.fromisoformat, default=dt.datetime.now(ZoneInfo("America/New_York")).date())
    li = sub.add_parser("listings", help="are the property listings we'd write about still for sale?")
    li.add_argument("--today", type=dt.date.fromisoformat, default=dt.datetime.now(ZoneInfo("America/New_York")).date())
    fc = sub.add_parser("contacts", help="look for a published inbox or contact page for plants that have none")
    fc.add_argument("--limit", type=int, default=15)
    fc.add_argument("--today", type=dt.date.fromisoformat, default=dt.datetime.now(ZoneInfo("America/New_York")).date())
    wl = sub.add_parser("warn", help="new rows on state closing-notice lists (needs warn-scraper)")
    wl.add_argument("states", nargs="+")
    wl.add_argument("--limit", type=int, default=200)
    nl = sub.add_parser("notices", help="new closing notices from about 40 states in one go, factories first")
    nl.add_argument("--days", type=int, default=14, help="published in the last this many days. The file can run a week behind")
    nl.add_argument("--medical", action="store_true", help="hospitals, surgery and imaging centers instead of factories")
    nl.add_argument("--jobs", type=int, help="leave out smaller layoffs (default 40, or 10 with --medical); unknown sizes stay in")
    nl.add_argument("--limit", type=int, default=100)
    kn = sub.add_parser("known", help="is this company already in the system under another spelling?")
    kn.add_argument("names", nargs="+")
    kn.add_argument("--city", action="append", default=[], help="also list every plant already in this town")
    tu = sub.add_parser("turn", help="the hourly sending steps in order: says what to do next, or what to send")
    tu.add_argument("settings")
    tu.add_argument("--state", default=ROOT / "data" / "state.json")
    tu.add_argument("--out", default=ROOT / "out")
    tu.add_argument("--today", type=dt.date.fromisoformat, default=dt.datetime.now(ZoneInfo("America/New_York")).date())
    ib = sub.add_parser("inbox", help="the Gmail searches to run; with the threads they found, the changes to save")
    ib.add_argument("files", nargs="*", help="Gmail threads as JSON, as get_thread returns them")
    ib.add_argument("--none", action="store_true", help="every search was run and found nothing")
    ib.add_argument("--state", default=ROOT / "data" / "state.json")
    sub.add_parser("sort-reply", help="sort one reply: JSON on stdin with sender, subject and body")
    wr = sub.add_parser("report", help="the last 7 days in a few lines")
    wr.add_argument("--state", default=ROOT / "data" / "state.json")
    sc = sub.add_parser("spam", help="score every queued email with SpamAssassin")
    sc.add_argument("--all", action="store_true", help="show the clean ones too")
    sub.add_parser("coverage", help="how many buyers could pay for each kind of machinery")
    sub.add_parser("terms", help="check buyers' fee pages for changes")
    rl = sub.add_parser("read-list", help="equipment lines from a seller's attached xlsx, xls, csv, pdf or docx file, a scan or a photo")
    rl.add_argument("file")
    ng = sub.add_parser("nudge", help="prepare one reminder for each conversation gone quiet: prints the state rows to merge")
    ng.add_argument("--state", default=ROOT / "data" / "state.json")
    sub.add_parser("draft-answer", help="prepare an answer: JSON on stdin with sender, body and item (the state row's item). Prints the fields to merge into the row")
    f = sub.add_parser("fee", help="King Surplus fee for a purchase amount")
    f.add_argument("paid", type=float)
    g = sub.add_parser("agreement")
    g.add_argument("finder")
    g.add_argument("buyer")
    g.add_argument("--rate", default="", help="the fee this buyer agreed to in writing, such as '5%% of the price it pays the owner'")
    v = sub.add_parser("invoice")
    for name in ("number", "finder", "buyer", "lead"):
        v.add_argument(name)
    v.add_argument("amount", type=float)
    v.add_argument("basis")
    for paper in (g, v):
        paper.add_argument("--pdf", metavar="FILE", help="also save it as a PDF")
    a = ap.parse_args()
    if a.cmd == "run":
        return run(a)
    if a.cmd == "import-state":
        return import_state(a)
    if a.cmd == "sync":
        return sync(a)
    if a.cmd == "turn":
        return turn(a)
    if a.cmd == "outbox":
        return send_list(a)
    if a.cmd == "auctions":
        return auction_check(a)
    if a.cmd == "known":
        have, plants = companies(), load(ROOT / "data")[0]
        towns = lambda c: c + (f" (on file: {t}; another town is a new plant)" if (t := "; ".join(f"{p['city']}, {p['state']}" for p in plants if p["company"] == c)) else "")
        for n in a.names:
            near = [towns(c) for c in names.maybe(n, have)]
            print(f"{n}: {'; '.join(towns(c) for c in names.known(n, have)) or ('check, it may be ' + '; '.join(near) if near else 'new')}")
        for c in a.city:
            print(f"{c}: {'; '.join(p['company'] for p in plants if p['city'].lower() == c.lower()) or 'no plant here yet'}")
        return 0
    if a.cmd == "warn":
        return warn_lists(a)
    if a.cmd == "notices":
        return notice_list(a)
    if a.cmd == "sort-reply":
        m = json.load(sys.stdin)
        kind = sort_reply(m["sender"], m["subject"], m["body"])
        back = back_on(m["body"], dt.datetime.now(ZoneInfo("America/New_York")).date()) if kind == "away" else None
        print(kind + (f" {back}" if back else ""))
        return 0
    if a.cmd == "spam":
        return spam_check(a)
    if a.cmd == "leads":
        return find_leads(a)
    if a.cmd == "inboxes":
        return check_inboxes(a)
    if a.cmd == "listings":
        return check_listings(a)
    if a.cmd == "contacts":
        return find_contacts(a)
    if a.cmd == "coverage":
        return coverage(a)
    if a.cmd == "terms":
        return watch_terms(a)
    if a.cmd == "read-list":
        try:
            text = attachments.to_text(a.file)
            kept, skipped = attachments.read_rows(text)
            print("\n".join("- " + x for x in kept))
            if skipped:
                print(f"LEFT OUT, {len(skipped)} lines. Add any that is a machine:\n" + "\n".join("  " + x for x in skipped[:40]) + ("\n  ..." if len(skipped) > 40 else ""), file=sys.stderr)
            if attachments.is_picture(a.file, text):
                print("READ FROM A PICTURE: letters and digits can be wrong. Open the file and check every line.", file=sys.stderr)
        except (OSError, ValueError) as e:
            sys.exit(f"NOT READ: {e}")
        return 0
    if a.cmd == "nudge":
        due = answers.nudges(saved_state(a.state), dt.datetime.now(ZoneInfo("America/New_York")).date())
        print(json.dumps([{"op": "merge", "path": f"state/{k}", "data": v} for k, v in due.items()]))
        return 0
    if a.cmd == "report":
        print(report(saved_state(a.state), dt.datetime.now(ZoneInfo("America/New_York")).date()))
        return 0
    if a.cmd == "draft-answer":
        m = json.load(sys.stdin)
        print(json.dumps(inbox.reply_row(m.get("sender", ""), m["body"], m["item"], dt.datetime.now(ZoneInfo("America/New_York")).date())))
        return 0
    if a.cmd == "inbox":
        state = saved_state(a.state)
        if a.none:
            inbox.mark(Path(a.state), dt.datetime.now())
            return 0
        if not a.files:
            print("\n".join(inbox.queries(state, inbox.since(Path(a.state), dt.datetime.now()))) or "Nothing has been sent, so there is nothing to read.")
            return 0
        threads = []
        for f in a.files:
            d = json.loads(Path(f).read_text())
            threads += d if isinstance(d, list) else d.get("threads", [d])
        found, look = inbox.changes(threads, state, dt.datetime.now(ZoneInfo("America/New_York")).date())
        print(json.dumps([{"op": "merge", "path": f"state/{k}", "data": v} for k, v in found.items()], indent=1))
        for x in look:
            print("LOOK " + x)
        inbox.mark(Path(a.state), dt.datetime.now(), bool(found))
        return 0
    if a.cmd == "search":
        try:
            print(reader.search(a.query))
        except (OSError, ValueError) as e:
            sys.exit(f"NOT SEARCHED: {e}")
        return 0
    if a.cmd == "read":
        failed = 0
        for u in a.urls:
            try:
                print(f"=== {u}\n{reader.read(u)}\n")
            except (OSError, ValueError) as e:
                failed += 1
                print(f"=== {u}\nNOT READ: {e}\n")
        return 1 if failed else 0
    if a.cmd == "fee":
        print(f"${fees.king(a.paid):,.2f}")
    else:
        if a.cmd == "agreement":
            rate = a.rate
            if not rate:
                payer = next((p for p in load(ROOT / "data")[1] if names.same(p["name"], a.buyer)), None)
                if not payer or not payer["rules"].get("schedule"):
                    sys.exit(f"{a.buyer} publishes no fee schedule, so add the fee it agreed to: --rate \"5% of the price it pays the owner\"")
                rate = "the rate in Buyer's published finder's fee program"
            text = paperwork.agreement(a.finder, a.buyer, rate)
        else:
            text = paperwork.invoice(a.number, a.finder, a.buyer, a.lead, a.amount, a.basis, dt.datetime.now(ZoneInfo("America/New_York")).date())
        print(text)
        if a.pdf:
            try:
                pdf.save(text, a.pdf)
            except (OSError, ValueError) as e:
                sys.exit(f"NO PDF: {e}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
