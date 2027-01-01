import argparse
import datetime as dt
import contextlib
import io
import json
import re
import sys
from email.utils import parseaddr
from pathlib import Path
from zoneinfo import ZoneInfo

from . import agenda, answers, attachments, auctions, compose, contacts, export, fees, health, inbox, leads, listings, money, names, news, paperwork, plan, proof, quality, reader, scout, similar, spam, statepages, terms, wanted, wants, warnlists, wording
from . import drafts
from .data import load
from .history import history
from .lanes import load_lanes
from .match import buyers_for, usable, why_not
from .outbox import outbox
from .queue import LISTING_DAYS, SHARED_MAIL, build, dead_addresses, host
from .replies import back_on, paused, report, results, sort_reply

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
             "held": held, "problems": problems, "results": results(state),
             "warnings": health.warnings(state, plants, a.today), "paused": paused(state, a.today, lane_restarts()),
             "coming": [[str(d), what] for d, what in agenda.coming(state, plants, a.today)]}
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


RESTARTS = ROOT / "data" / "lane_restarts.json"


def lane_restarts():
    """The day each paused kind of deal was fixed and started again."""
    return json.loads(RESTARTS.read_text()) if RESTARTS.exists() else {}


def coming_days(state, today, days=14):
    plants, payers, _ = load(ROOT / "data")
    sup = ROOT / "data" / "suppressed.txt"
    return plan.plan(plants, payers, load_lanes(ROOT / "data" / "lanes")[0], state, {}, {}, sup.read_text().splitlines() if sup.exists() else [], today, days, lane_restarts())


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
                              None if a.whole_day else dt.datetime.now(ZoneInfo("America/New_York")), lane_restarts())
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


def news_check(a):
    """Has the closing been called off, moved, or the plant sold as a business? Oldest checks first. Exit code 1 means something needs a look."""
    log = ROOT / "data" / "news_checks.json"  # {plant id: {"checked": date, "read": [links opened]}}
    seen = json.loads(log.read_text()) if log.exists() else {}
    plants = [p for p in load(ROOT / "data")[0] if not p.get("hold") and (p["email"] or p.get("form_url"))]
    if unknown := set(a.looked) - {p["id"] for p in plants}:
        sys.exit(f"No such plant to write to: {', '.join(sorted(unknown))}")
    for i in a.looked:  # what was listed last time has been opened
        old = seen.get(i, {})
        seen[i] = {"checked": str(a.today), "read": sorted({*old.get("read", []), *(url for _, _, url, _ in old.get("found", []))})}
    found = {}
    failed = {}
    if not a.looked:
        last = lambda p: seen.get(p["id"], {}).get("checked", "")
        due = [p for p in plants if last(p) <= str(a.today - dt.timedelta(days=7))]
        due = sorted(due, key=lambda p: (last(p), not p["email"], -(p["employees"] or 0), p["id"]))[:a.limit]
        found, failed = news.check(due, a.today)
        for p in due:
            if p["id"] not in failed:
                read = seen.get(p["id"], {}).get("read", [])
                new = [x for x in found.pop(p["id"], []) if x[2] not in read]
                seen[p["id"]] = {"checked": str(a.today), **({"read": read} if read else {}), **({"found": new} if new else {})}
        print(f"{len(due) - len(failed)} plants checked for news, {len(failed)} not checked")
    log.write_text(json.dumps(seen, indent=1, sort_keys=True) + "\n")
    live = {p["id"] for p in plants}
    todo = {i: r["found"] for i, r in seen.items() if r.get("found") and i in live}
    for i, stories in sorted(todo.items()):
        print(f"LOOK {i}")
        for why, title, url, published in stories:
            print(f"     {why} ({published}): {title[:110]} | {url}")
    again = quality.holds_to_review(load(ROOT / "data")[0], a.today)
    for p, why in again:
        print(f"LOOK AGAIN {p['id']}: {why}. Clear the hold or keep it, and update checked_at")
    for i, e in failed.items():
        print(f"NOT CHECKED {i}: {e}")
    return 1 if todo or failed or again else 0


def wanted_ads(a):
    """Read the wanted pages that are a week old, then list each seller's machines that someone asks for."""
    file, rows = ROOT / "data" / "wanted.json", wanted.pages(ROOT / "data" / "wanted_pages.csv")
    saved = json.loads(file.read_text()) if file.exists() else {}
    if a.find:
        for r in rows:
            for x in saved.get(r["url"], {}).get("lines", []):
                if all(w.lower() in x.lower() for w in a.find.split()):
                    print(f"{r['name']}: {x}")
        return 0
    saved, failed = wanted.refresh(rows, saved, a.today)
    file.write_text(json.dumps(saved, indent=1, sort_keys=True) + "\n")
    print(f"{sum(len(v['lines']) for v in saved.values())} machines wanted on {len(saved)} pages")
    state = json.loads(Path(a.state).read_text()) if Path(a.state).exists() else {}
    for s in state.values():
        if not s.get("equipment") or s.get("status") not in ("replied", "agreed"):
            continue
        for r in rows:
            for have, ad in wanted.matches(s["equipment"], saved.get(r["url"], {}).get("lines", [])):
                print(f"MATCH {s['item'].get('title')}: has \"{have}\". {r['name']} asks for \"{ad}\"" + ("" if r["payer"] else ". Not a buyer on file yet, so first ask whether it pays a finder's fee"))
    for x in failed:
        print(f"NOT READ {x}")
    return 1 if failed else 0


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


def wording_check(a):
    """Length, number of questions and jargon of every first email, in every kind of deal. Reads the sources, so it needs no run."""
    items, problems = load_lanes(a.lanes)
    plants, payers, _ = load(ROOT / "data")
    today = dt.date.today()
    for p in payers:
        if p["tier"] != "buyer_only":
            subject, body = drafts.buyer_ask(p) if p["tier"] == "ask" else drafts.buyer_terms(p)
            items.append({"id": "terms-" + p["id"], "kind": "buyer_terms", "lane": "", "subject": subject, "body": body})
    for p in plants:
        subject, body = drafts.plant_intro([p], today)
        items.append({"id": "plant-" + p["id"], "kind": "plant_email", "lane": "", "subject": subject, "body": body})
    todo = wording.review(items)
    for i, why in todo:
        print(f"{i['lane'] or 'Equipment'}: {i['id']}: {'; '.join(why)}")
    print(f"{len(items)} first emails read, {len(todo)} to shorten or fix")
    return 1 if todo else 0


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
            seen |= {url: {"title": title[:130], "found": str(a.today)} for title, url in new}
            if getattr(a, "similar", False):
                state = ROOT / "data" / "state.json"
                more, bad = similar.find(plants, json.loads(state.read_text()) if state.exists() else {}, a.today, companies, seen)
                seen |= {url: {"title": title[:130], "found": str(a.today), "why": why} for why, title, url in more}
                failed = [*failed, *bad]
        todo = [(u, r) for u, r in seen.items() if not r.get("done") and (r.get("why", "").startswith("Same owner") or r["title"].startswith(statepages.AGAIN) or not leads.is_known(r["title"], companies, plants))]
        for url, r in todo:
            print(f"{r['found']}  {r['title']}" + (f"  [{r['why']}]" if r.get("why") else "") + f"\n     {url}")
        print(f"{len(todo)} links to read")
        for f in failed:
            print(f"NOT SEARCHED {f}")
    old = str(a.today - dt.timedelta(days=180))
    log.write_text(json.dumps({k: r for k, r in seen.items() if r["found"] > old}, indent=1, sort_keys=True) + "\n")
    return 1 if failed else 0


def scout_buyers(a):
    """Sites that speak of paying a finder's fee and buying equipment, and aren't buyers on file. Read each one before adding it."""
    log = ROOT / "data" / "buyer_sites.json"
    data = json.loads(log.read_text()) if log.exists() else {"turn": 0, "sites": {}}
    sites, failed = data["sites"], []
    for name in a.done:
        site = scout.host(name if "//" in name else "https://" + name)
        if site in sites:
            sites[site]["done"] = True
        else:
            print(f"NOT ON THE LIST {name}")
            failed.append(name)
    if not a.done:
        payers = load(ROOT / "data")[1]
        if not a.list:
            new, failed = scout.find(payers, sites, data["turn"])
            sites |= {site: {"url": url, "said": said, "found": str(a.today)} for site, url, said in new}
            data["turn"] += len(failed) < 4  # a turn that mostly failed is searched again
        todo = {s: r for s, r in sites.items() if not r.get("done") and s not in scout.on_file(payers)}
        for r in todo.values():
            print(f"{r['found']}  {r['url']}\n     \"{r['said']}\"")
        print(f"{len(todo)} sites to read")
        for f in failed:
            print(f"NOT SEARCHED {f}")
    log.write_text(json.dumps(data, indent=1, sort_keys=True) + "\n")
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
    file = ROOT / "data" / "state.json"
    state = json.loads(file.read_text()) if file.exists() else {}
    dead = dead_addresses(state)
    for k, s in state.items():  # buyers and partners keep their id, so their row is opened again by hand
        if s.get("status") == "bounced" and s["item"].get("kind") in ("buyer_terms", "lane_email"):
            print(f"DEAD {k}: {s['item']['to']} {'refused our email' if s.get('bounce') == 'blocked' else 'does not exist'}. Find another address or a form, put it in the data file, then set this row's status to ready")
    plants = [p for p in load(ROOT / "data")[0] if not p.get("hold") and (not p["email"] or p["email"].lower() in dead) and seen.get(p["id"], "") <= recent]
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
        emails, hints = ({e: u for e, u in x.items() if e not in dead} for x in (emails, hints))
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
    nw = sub.add_parser("news", help="was a closing called off, moved, or the plant sold as a business since it went on file?")
    nw.add_argument("--limit", type=int, default=15)
    nw.add_argument("--looked", nargs="*", default=[], help="plant ids whose stories you opened, after fixing the row if needed")
    nw.add_argument("--today", type=dt.date.fromisoformat, default=dt.datetime.now(ZoneInfo("America/New_York")).date())
    ld = sub.add_parser("leads", help="today's lead searches, without anything known or seen before")
    ld.add_argument("--similar", action="store_true", help="also search for other sites of owners on file and makers of the same products")
    ld.add_argument("--list", action="store_true", help="only show what is still to read, without searching")
    ld.add_argument("--done", nargs="+", default=[], metavar="URL", help="links dealt with")
    ld.add_argument("--today", type=dt.date.fromisoformat, default=dt.datetime.now(ZoneInfo("America/New_York")).date())
    ic = sub.add_parser("inboxes", help="is every address we'd write to still on the page it came from?")
    ic.add_argument("--limit", type=int, default=40)
    ic.add_argument("--today", type=dt.date.fromisoformat, default=dt.datetime.now(ZoneInfo("America/New_York")).date())
    sb = sub.add_parser("scout", help="search for more buyers that publish a finder's fee")
    sb.add_argument("--list", action="store_true", help="only show the sites still to read")
    sb.add_argument("--done", nargs="+", default=[], metavar="SITE", help="sites dealt with, added or not")
    sb.add_argument("--today", type=dt.date.fromisoformat, default=dt.datetime.now(ZoneInfo("America/New_York")).date())
    li = sub.add_parser("listings", help="are the property listings we'd write about still for sale?")
    li.add_argument("--today", type=dt.date.fromisoformat, default=dt.datetime.now(ZoneInfo("America/New_York")).date())
    fc = sub.add_parser("contacts", help="look for a published inbox or contact page for plants that have none")
    fc.add_argument("--limit", type=int, default=15)
    fc.add_argument("--today", type=dt.date.fromisoformat, default=dt.datetime.now(ZoneInfo("America/New_York")).date())
    wl = sub.add_parser("warn", help="new rows on state closing-notice lists (needs warn-scraper)")
    wl.add_argument("states", nargs="+")
    wl.add_argument("--limit", type=int, default=200)
    kn = sub.add_parser("known", help="is this company already in the system under another spelling?")
    kn.add_argument("names", nargs="+")
    kn.add_argument("--city", action="append", default=[], help="also list every plant already in this town")
    bu = sub.add_parser("buyers", help="which buyers fit a plant, best first, and why others don't")
    bu.add_argument("company")
    pl = sub.add_parser("plan", help="the emails that would go out in the coming days if automatic sending were on")
    pl.add_argument("--days", type=int, default=14)
    pl.add_argument("--state", default=ROOT / "data" / "state.json")
    pl.add_argument("--first-run", action="store_true", help="nothing was ever sent")
    pr = sub.add_parser("proof", help="the dated record of an introduction: approval, email, terms, answers. For an invoice or a dispute")
    pr.add_argument("name", help="the seller, the buyer, or the introduction's id")
    pr.add_argument("--state", default=ROOT / "data" / "state.json")
    wd = sub.add_parser("wanted", help="machines buyers publicly ask for, matched with what sellers listed")
    wd.add_argument("--find", metavar="WORDS", help="only show wanted lines with these words")
    wd.add_argument("--state", default=ROOT / "data" / "state.json")
    wd.add_argument("--today", type=dt.date.fromisoformat, default=dt.datetime.now(ZoneInfo("America/New_York")).date())
    ag = sub.add_parser("agenda", help="dates coming up in open deals: check-ins, closings, credits running out, fees due")
    ag.add_argument("--days", type=int, default=14)
    ag.add_argument("--state", default=ROOT / "data" / "state.json")
    ex = sub.add_parser("export", help="everyone written to, as a CSV other CRMs can import. Keep it out of the repository")
    ex.add_argument("file", nargs="?", default=ROOT / "out" / "contacts.csv")
    ex.add_argument("--state", default=ROOT / "data" / "state.json")
    rs = sub.add_parser("resume", help="start a paused kind of deal again, after its addresses or wording were fixed")
    rs.add_argument("lane")
    sub.add_parser("duplicates", help="leads that look like the same company twice")
    so = sub.add_parser("sources", help="which sources and kinds of plant give leads that can be reached, answer and agree")
    so.add_argument("--state", default=ROOT / "data" / "state.json")
    de = sub.add_parser("deals", help="open deals that are stuck, and why")
    de.add_argument("--state", default=ROOT / "data" / "state.json")
    mo = sub.add_parser("money", help="fees owed, overdue and paid, and each buyer's record")
    mo.add_argument("--state", default=ROOT / "data" / "state.json")
    hi = sub.add_parser("history", help="everything on file about a company: leads, emails, replies")
    hi.add_argument("name")
    hi.add_argument("--state", default=ROOT / "data" / "state.json")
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
    wo = sub.add_parser("wording", help="first emails that are too long, ask too much or use jargon")
    wo.add_argument("--lanes", default=ROOT / "data" / "lanes")
    sub.add_parser("coverage", help="how many buyers could pay for each kind of machinery")
    sub.add_parser("terms", help="check buyers' fee pages for changes")
    rl = sub.add_parser("read-list", help="equipment lines from a seller's attached xlsx, xls, csv, pdf or docx file")
    rl.add_argument("file")
    ng = sub.add_parser("nudge", help="prepare one reminder for each conversation gone quiet: prints the state rows to merge")
    ng.add_argument("--state", default=ROOT / "data" / "state.json")
    wa = sub.add_parser("write-answer", help="for a reply with no prepared answer: the facts to write one from, or with --file, a check of it and the fields to merge")
    wa.add_argument("key")
    wa.add_argument("--file", help="the written answer")
    wa.add_argument("--state", default=ROOT / "data" / "state.json")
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
    if a.cmd == "news":
        return news_check(a)
    if a.cmd == "known":
        plants, payers, _ = load(ROOT / "data")
        have = {p["company"] for p in plants} | {p["name"] for p in payers} | {c for i in load_lanes(ROOT / "data" / "lanes")[0] for c in i["companies"]}
        towns = lambda c: c + (f" (on file: {t}; another town is a new plant)" if (t := "; ".join(f"{p['city']}, {p['state']}" for p in plants if p["company"] == c)) else "")
        for n in a.names:
            near = [towns(c) for c in names.maybe(n, have)]
            print(f"{n}: {'; '.join(towns(c) for c in names.known(n, have)) or ('check, it may be ' + '; '.join(near) if near else 'new')}")
        for c in a.city:
            print(f"{c}: {'; '.join(p['company'] for p in plants if p['city'].lower() == c.lower()) or 'no plant here yet'}")
        return 0
    if a.cmd == "duplicates":
        found = quality.duplicates(load(ROOT / "data")[0], SHARED_MAIL)
        print("\n".join(f"{x} and {y}: {why}" for x, y, why in found) or "No likely duplicates")
        return 0
    if a.cmd == "sources":
        plants = load(ROOT / "data")[0]
        state = json.loads(Path(a.state).read_text()) if Path(a.state).exists() else {}
        for title, group in (("By source", lambda p: host(p["source_url"])), ("By event", lambda p: p["event"]), ("By size", quality.size)):
            print(title)
            rows = quality.breakdown(plants, state, group)
            single = [n for n, r in rows.items() if r["leads"] == 1 and not r["answered"]] if title == "By source" else []
            for name, r in rows.items():
                if name in single:
                    continue
                print(f"  {name}: " + ", ".join(f"{v} {k}" for k, v in r.items() if v))
            if single:
                print(f"  {len(single)} more sources gave one lead each and no answer yet")
        print("Already with an auction firm or dealer when we checked, by closing date")
        for name, n, taken in quality.timing(plants, dt.datetime.now(ZoneInfo("America/New_York")).date()):
            print(f"  {name}: {taken} of {n}")
        return 0
    if a.cmd == "deals":
        if not Path(a.state).exists():
            sys.exit(f"{a.state} is missing. Run import-state first.")
        found = health.warnings(json.loads(Path(a.state).read_text()), load(ROOT / "data")[0], dt.datetime.now(ZoneInfo("America/New_York")).date())
        for title, lines in found:
            print("\n".join([title, *("  " + x for x in lines)]))
        if not found:
            print("No open deal needs attention")
        return 0
    if a.cmd == "money":
        if not Path(a.state).exists():
            sys.exit(f"{a.state} is missing. Run import-state first.")
        print(money.summary(json.loads(Path(a.state).read_text()), dt.datetime.now(ZoneInfo("America/New_York")).date()))
        return 0
    if a.cmd == "history":
        plants, payers, _ = load(ROOT / "data")
        known_state = Path(a.state).exists()
        lines = history(a.name, plants, payers, load_lanes(ROOT / "data" / "lanes")[0], json.loads(Path(a.state).read_text()) if known_state else {})
        print("\n".join(lines) or "Not on file")
        if not known_state:
            print("Contact history not shown: run import-state first")
        return 0
    if a.cmd == "warn":
        return warn_lists(a)
    if a.cmd == "sort-reply":
        m = json.load(sys.stdin)
        kind = sort_reply(m["sender"], m["subject"], m["body"])
        back = back_on(m["body"], dt.datetime.now(ZoneInfo("America/New_York")).date()) if kind == "away" else None
        print(kind + (f" {back}" if back else ""))
        return 0
    if a.cmd == "wording":
        return wording_check(a)
    if a.cmd == "spam":
        return spam_check(a)
    if a.cmd == "leads":
        return find_leads(a)
    if a.cmd == "inboxes":
        return check_inboxes(a)
    if a.cmd == "scout":
        return scout_buyers(a)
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
            print("\n".join("- " + x for x in attachments.rows(attachments.to_text(a.file))))
        except (OSError, ValueError) as e:
            sys.exit(f"NOT READ: {e}")
        return 0
    if a.cmd == "nudge":
        due = answers.nudges(saved_state(a.state), dt.datetime.now(ZoneInfo("America/New_York")).date())
        print(json.dumps([{"op": "merge", "path": f"state/{k}", "data": v} for k, v in due.items()]))
        return 0
    if a.cmd == "report":
        state, today = saved_state(a.state), dt.datetime.now(ZoneInfo("America/New_York")).date()
        print(report(state, today, lane_restarts()))
        if money.ledger(state, today):
            print("\nMoney\n" + money.summary(state, today))
        if text := plan.slipping_text(plan.slipping(load(ROOT / "data")[0], state, today)):
            print("\n" + text)
        if text := plan.warning(coming_days(state, today)):
            print("\n" + text)
        if lost := quality.losses(state):
            print("\nWhy they said no\n" + "\n".join(f"  {why}: {len(who)} ({', '.join(who[:5])})" for why, who in lost.items()))
        if steps := quality.funnel_text(state):
            print("\nHow far deals get\n" + steps)
        if ahead := agenda.coming(state, load(ROOT / "data")[0], today):
            print("\nComing up")
            print("\n".join(f"  {d:%a %b} {d.day}: {what}" for d, what in ahead))
        if stuck := health.warnings(state, load(ROOT / "data")[0], today):
            print("\nStuck deals")
            print("\n".join(f"  {title}: {' '.join(x.rstrip('.') + '.' for x in lines)}" for title, lines in stuck))
        return 0
    if a.cmd == "buyers":
        plants, payers, _ = load(ROOT / "data")
        state = json.loads((ROOT / "data" / "state.json").read_text()) if (ROOT / "data" / "state.json").exists() else {}
        hits = [p for p in plants if names.same(a.company, p["company"]) or a.company.lower() in p["company"].lower()]
        for p in hits:
            print(f"{p['company']}, {p['city']}, {p['state']}: {', '.join(sorted(p['machinery']))}")
            for n, b in enumerate(buyers_for(p, payers), 1):
                liked, why = wants.judge(p, (state.get("terms-" + b["id"]) or {}).get("wants"))
                print(f"  {n}. {b['name']}: {fees.payout(b)}" + (" (wants the lead alone)" if b["rules"].get("exclusive") else "") + (f" ({why})" if why else ""))
            reasons = {}
            for b in payers:
                if why := why_not(p, b):
                    reasons.setdefault(why, []).append(b["name"])
            for why, who in sorted(reasons.items(), key=lambda x: len(x[1])):
                print(f"  Not offered, {why}: {', '.join(who[:6])}" + (f" and {len(who) - 6} more" if len(who) > 6 else ""))
        if not hits:
            print("No such plant on file")
        return 0
    if a.cmd == "plan":
        days = coming_days({} if a.first_run else saved_state(a.state), dt.datetime.now(ZoneInfo("America/New_York")).date(), a.days)
        for day, messages, reason in days:
            print(f"{day:%a %b} {day.day}: {len(messages)} emails" + ("" if messages else f" ({reason})"))
            for m in messages:
                print(f"  {m['claim']['item']['title']} <{m['to']}>: {m['subject']}")
        print(plan.warning(days) or f"New companies last for at least {a.days} days")
        if text := plan.slipping_text(plan.slipping(load(ROOT / "data")[0], {} if a.first_run else saved_state(a.state), dt.datetime.now(ZoneInfo("America/New_York")).date(), a.days)):
            print(text)
        return 0
    if a.cmd == "proof":
        state = saved_state(a.state)
        keys = proof.find(state, a.name)
        if not keys:
            print("No introduction on file for that name")
            return 1
        for k in keys:
            file = ROOT / "out" / f"proof-{k}.txt"
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text(proof.build(state, k, load(ROOT / "data")[1]))
            print(f"{file}: {state[k]['item'].get('title', k)}")
        print("These hold private emails, so never commit them")
        return 0
    if a.cmd == "wanted":
        return wanted_ads(a)
    if a.cmd == "agenda":
        today = dt.datetime.now(ZoneInfo("America/New_York")).date()
        ahead = agenda.coming(saved_state(a.state), load(ROOT / "data")[0], today, a.days)
        print("\n".join(f"{d:%a %b} {d.day}: {what}" for d, what in ahead) or f"Nothing dated in the next {a.days} days")
        return 0
    if a.cmd == "export":
        Path(a.file).parent.mkdir(parents=True, exist_ok=True)
        print(f"{export.write(saved_state(a.state), a.file)} rows in {a.file}. It holds private replies, so never commit it")
        return 0
    if a.cmd == "resume":
        lanes = {i["lane"] for i in load_lanes(ROOT / "data" / "lanes")[0]} | {"Equipment"}
        if a.lane not in lanes:
            sys.exit(f"No such kind of deal. Choose from: {', '.join(sorted(lanes))}")
        RESTARTS.write_text(json.dumps({**lane_restarts(), a.lane: str(dt.datetime.now(ZoneInfo("America/New_York")).date())}, indent=1, sort_keys=True) + "\n")
        print(f"{a.lane} starts again. Emails sent before today no longer count against it")
        return 0
    if a.cmd == "write-answer":
        state = saved_state(a.state)
        if a.key not in state or not state[a.key].get("item") or not state[a.key].get("said"):
            sys.exit(f"{a.key} has no reply on file. Run inbox first.")
        if state[a.key].get("status") != "replied" or state[a.key].get("answer") or state[a.key].get("answered_on"):
            sys.exit(f"{a.key} already has an answer, or needs none.")
        if not a.file:
            print(compose.sheet(a.key, state))
            return 0
        plants, payers, _ = load(ROOT / "data")
        text = Path(a.file).read_text().strip()
        if problems := compose.check(text, a.key, state, plants, payers):
            print("\n".join("FIX " + x for x in problems))
            return 1
        print(json.dumps({"answer": text, "note": "Claude wrote this answer for you, because none was prepared. Read it before you send it."}))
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
    elif a.cmd == "agreement":
        rate = a.rate
        if not rate:
            payer = next((p for p in load(ROOT / "data")[1] if names.same(p["name"], a.buyer)), None)
            if not payer or not payer["rules"].get("schedule"):
                sys.exit(f"{a.buyer} publishes no fee schedule, so add the fee it agreed to: --rate \"5% of the price it pays the owner\"")
            rate = "the rate in Buyer's published finder's fee program"
        print(paperwork.agreement(a.finder, a.buyer, rate))
    else:
        print(paperwork.invoice(a.number, a.finder, a.buyer, a.lead, a.amount, a.basis, dt.datetime.now(ZoneInfo("America/New_York")).date()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
