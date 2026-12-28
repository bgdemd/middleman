"""Turn leads plus saved state into the approval queue. The queue holds only new things to do.

State is what the person has done, keyed by item id. The page saves it, the engine only reads it:
  {"status": ..., "sent_on": "YYYY-MM-DD", "item": {the queue item as it was when acted on}}
Keeping the item means a changed contact or a removed lead can't restart or hide a conversation.
"""
import datetime as dt
import re
from collections import defaultdict
from urllib.parse import urlparse

from . import drafts
from .data import EMAIL, slug, usable_email
from .match import buyers_for, fits, score, usable

DAILY_NEW = 10           # first-contact and follow-up emails offered per lane per day
DAILY_TOTAL = 25         # across all lanes, so a personal Gmail account is not flagged
DAILY_CALLS = 5          # best-scored calls per lane
FOLLOW_UP_DAYS = 7       # one follow-up, then stop
COUNTED = {"buyer_terms", "plant_email", "follow_up", "lane_email"}
CALLS = {"call", "lane_call"}
FIRST_CONTACT = {"plant_email", "call"}
SHARED_MAIL = {"gmail.com", "yahoo.com", "outlook.com", "hotmail.com", "aol.com", "icloud.com", "comcast.net"}


def digits(phone):
    return re.sub(r"\D", "", phone or "")[-10:]


def company_key(name):
    return re.sub(r"[^a-z0-9]", "", re.sub(r"\(.*?\)", "", name.lower()))


def host(url):
    return (urlparse(url).hostname or "").lower().removeprefix("www.")


class Blocklist:
    """Everyone who said no, plus suppressed.txt. Matches address, domain and its subdomains, phone or company."""

    def __init__(self, lines, state):
        self.mail, self.domains = set(), set()
        self.phones, self.companies, self.plants, self.bad = set(), set(), set(), []
        for raw in lines:
            s = raw.strip().lower()
            if not s or s.startswith("#"):
                continue
            s = host(s) if "://" in s else s.removeprefix("www.").removeprefix("@")
            if EMAIL.match(s):
                self.mail.add(s)
            elif re.fullmatch(r"[a-z0-9-]+(\.[a-z0-9-]+)+", s) and re.search(r"[a-z]", s):
                self.domains.add(s)
            elif len(digits(s)) == 10 and not re.search(r"[a-z]", s):
                self.phones.add(digits(s))
            else:
                self.bad.append(raw.strip())
        for s in state.values():
            if s.get("status") != "opted_out":
                continue
            item = s.get("item", {})
            to = (item.get("to") or s.get("to") or "").lower()
            if to:
                self.mail.add(to)
                if to.split("@")[-1] not in SHARED_MAIL:
                    self.domains.add(to.split("@")[-1])
            if digits(item.get("phone")):
                self.phones.add(digits(item["phone"]))
            self.companies.update(company_key(c) for c in item.get("companies", []))
            self.plants.update(item.get("plants", []))

    def domain(self, name):
        return bool(name) and any(name == d or name.endswith("." + d) for d in self.domains)

    def hits(self, email="", phone="", companies=(), plant_ids=(), url=""):
        e = email.lower()
        return bool((e and (e in self.mail or self.domain(e.split("@")[-1]))) or (digits(phone) and digits(phone) in self.phones)
                    or self.companies & {company_key(c) for c in companies} or self.plants & set(plant_ids) or self.domain(host(url)))

    def blocks(self, item):
        own_site = item["source"] if item["kind"].startswith("lane") else ""
        return self.hits(item.get("to", ""), item.get("phone", ""), item.get("companies", []), item.get("plants", []), own_site)


def locked(item, state):
    """True while the item waits for another one to be agreed. The page unlocks it by the same rule."""
    return bool(item.get("after")) and state.get(item["after"], {}).get("status") not in ("agreed", "won")


def build(plants, payers, state, suppressed, today, lane_items=()):
    block = Blocklist(suppressed, state)
    acted = {k: v for k, v in state.items() if v.get("status", "ready") != "ready"}
    contacted = {pid for v in acted.values() if v.get("item", {}).get("kind") in FIRST_CONTACT for pid in v["item"].get("plants", [])}
    was_called = {digits(v["item"].get("phone")) for v in acted.values() if v.get("item", {}).get("kind") in CALLS}
    items, held = [], []
    held += [{"id": "suppressed", "title": b, "reason": "line in suppressed.txt not understood"} for b in block.bad]

    def add(kind, item_id, title, to, phone, score_, why, subject, body, source, plant_ids=(), companies=(), **extra):
        if item_id in acted:
            return
        issues = drafts.problems(kind, subject, body)
        if issues:
            held.append({"id": item_id, "title": title, "reason": "; ".join(issues)})
            return
        items.append({"id": item_id, "kind": kind, "title": title, "to": to, "phone": phone, "score": score_, "why": why, "subject": subject,
                      "body": body, "source": source, "plants": list(plant_ids), "companies": sorted(set(companies)), "lane": "Equipment", "payer": "", "parent": "", **extra})

    # Buyers first: without agreed terms there is no fee.
    # An "ask" buyer publishes no fee, so it counts as a fee payer only after it agrees to one.
    payers = [{**p, "tier": "fee_agreed"} if p["tier"] == "ask" and state.get("terms-" + p["id"], {}).get("status") == "agreed" else p for p in payers]
    agreed = []
    for p in payers:
        if p["rules"].get("auction") and not usable(p):
            held.append({"id": p["id"], "title": p["name"], "reason": "runs auctions, so get a lawyer's OK on state auction rules first", "source": p["source_url"]})
        asking = p["tier"] == "ask"
        if not (usable(p) or asking) or block.hits(p["email"], p["phone"], [p["name"]], url=p["contact_url"]):
            continue
        item_id = "terms-" + p["id"]
        if state.get(item_id, {}).get("status") == "agreed":
            agreed.append(p)
        fit = sum(fits(x, p) for x in plants)
        if not fit:
            continue
        why = [f"Fits {fit} of {len(plants)} plants", p["fee_terms_quote"] or ("Buys outright but publishes no finder's fee, so this only asks" if asking else "No amount published")]
        if p["rules"].get("exclusive"):
            why.append("Wants leads nobody else has seen, so use it only for a lead you give to no one else")
        email = usable_email(p)
        subject, body = drafts.buyer_ask(p) if asking else drafts.buyer_terms(p)
        rank = 50 + min(fit, 20) if asking else 100 + fit + (50 if p["rules"].get("schedule") else 0) - (110 if p["rules"].get("exclusive") else 0)
        add("buyer_terms" if email else "buyer_form", item_id, p["name"], email, p["phone"], rank, why, subject, body,
            p["contact_url"] or p["source_url"], companies=[p["name"]], payer=p["id"])

    # First contact with plants: one message per inbox and one call per number.
    by_email, by_phone = defaultdict(list), defaultdict(list)
    index = {}
    for x in plants:
        index[x["id"]] = x
        x["score"], x["why"] = score(x, today)
        x["buyers"] = [b["name"] for b in buyers_for(x, payers)]
        email, name = usable_email(x), f"{x['company']}, {x['city']}, {x['state']}"
        if x["id"] in contacted or block.hits(email, x["phone"], [x["company"]], [x["id"]], x.get("contact_url", "")):
            continue
        if x.get("hold"):
            held.append({"id": x["id"], "title": name, "reason": x["hold"], "source": x["source_url"]})
        elif not x["buyers"]:
            held.append({"id": x["id"], "title": name, "reason": "no fee-paying buyer fits"})
        elif x["verified"] != "page_read":
            held.append({"id": x["id"], "title": name, "reason": "closing seen only in a headline, source page not read yet", "score": x["score"], "source": x["source_url"]})
        elif email:
            by_email[email.lower()].append(x)
        elif digits(x["phone"]):
            by_phone[digits(x["phone"])].append(x)
        else:
            held.append({"id": x["id"], "title": name, "reason": "no published business contact yet", "score": x["score"], "source": x["source_url"]})

    for kind, groups in (("plant_email", by_email), ("call", by_phone)):
        for group in groups.values():
            group.sort(key=lambda x: (-x["score"], x["id"]))
            best = group[0]
            where = "; ".join(f"{x['city']}, {x['state']}" for x in group)
            why = best["why"] + [f"Buyers that fit: {', '.join(best['buyers'][:4])}"]
            if kind == "call":
                if digits(best["phone"]) in was_called:
                    held.append({"id": best["id"], "title": f"{best['company']}, {where}", "reason": "that number was already called"})
                    continue
                item_id, to, subject, body = "call-" + best["id"], "", f"Call {best['company']}", drafts.call_script(best, group)
            else:
                item_id, to = "plant-" + slug(usable_email(best)), usable_email(best)
                subject, body = drafts.plant_intro(group, today)
                if item_id in acted:  # same inbox, but a plant that wasn't in the first message
                    held.append({"id": best["id"], "title": f"{best['company']}, {where}", "reason": "same inbox as an earlier message, so mention it in that conversation"})
                    continue
            if best.get("call_hours") and kind == "call":
                why.append(best["call_hours"])
            names = " and ".join(sorted({x["company"] for x in group}))
            add(kind, item_id, f"{names} ({where})", to, best["phone"], best["score"], why, subject, body, best["source_url"],
                [x["id"] for x in group], [x["company"] for x in group])

    for key, s in acted.items():
        item = s.get("item", {})
        if item.get("kind") not in FIRST_CONTACT or block.blocks(item):
            continue
        common = dict(plant_ids=item["plants"], companies=item["companies"], parent=key)
        if s["status"] == "sent" and item["kind"] == "plant_email" and s.get("sent_on"):
            sent = dt.date.fromisoformat(s["sent_on"])
            if (today - sent).days >= FOLLOW_UP_DAYS:
                subject, body = drafts.follow_up(item["subject"], f"{sent:%B} {sent.day}")
                add("follow_up", "followup-" + key, f"Follow up: {item['title']}", item["to"], item["phone"], item["score"] + 5,
                    [f"No reply logged since {sent}", "Last message to this company"], subject, body, item["source"], **common)
        if s["status"] == "agreed":
            group = [index[p] for p in item["plants"] if p in index]
            takers = [p for p in agreed if any(p in buyers_for(x, payers) for x in group)]
            intro = lambda p: f"lead-{p['id']}-{key}"
            gone = [p for p in payers if intro(p) in acted and acted[intro(p)]["status"] != "skipped"]
            open_to = [p for p in takers if not p["rules"].get("exclusive")]
            if any(p["rules"].get("exclusive") for p in gone):
                continue
            if not open_to and not gone:
                open_to = takers[:1]
            for p in open_to:
                email = usable_email(p)
                reg = f"register-{p['id']}-{key}"
                if p["rules"].get("register_first") and state.get(reg, {}).get("status") != "agreed":
                    subject, body = drafts.register_lead(p, group)
                    add("introduction" if email else "introduction_form", reg, f"Register {item['title']} with {p['name']}", email, p["phone"], 200,
                        ["Seller agreed", "This buyer wants leads registered without the company name first"], subject, body,
                        p["contact_url"] or p["source_url"], payer=p["id"], **common)
                    continue
                subject, body = drafts.buyer_lead(p, group, item["to"] or item["phone"])
                add("introduction" if email else "introduction_form", intro(p), f"Introduce {item['title']} to {p['name']}", email, p["phone"], 200,
                    ["Seller agreed", f"{p['name']} confirmed terms"], subject, body, p["contact_url"] or p["source_url"], payer=p["id"], **common)

    # Other lanes arrive as finished drafts. One company is contacted by one lane only.
    called = {digits(i["phone"]) for i in items if i["kind"] in CALLS} | was_called
    known = {i["to"].lower() for i in items if i["to"]} | {v["item"].get("to", "").lower() for v in acted.values() if v.get("item")} - {""}
    for x in sorted(lane_items, key=lambda i: (-i["score"], i["id"])):
        if x["id"] in acted or block.blocks(x):
            continue
        if x.get("after") and state.get(x["after"], {}).get("status") in ("opted_out", "skipped"):
            held.append({"id": x["id"], "title": x["title"], "reason": "the company it depends on said no or was skipped"})
            continue
        if x["kind"] == "lane_call" and digits(x["phone"]) in called:
            held.append({"id": x["id"], "title": x["title"], "reason": "that number is already on the call list"})
            continue
        if x["to"] and x["to"].lower() in known:
            held.append({"id": x["id"], "title": x["title"], "reason": "another message already goes to this inbox"})
            continue
        if x["kind"] == "lane_call":
            called.add(digits(x["phone"]))
        known.add(x["to"].lower())
        items.append(x)
    for key, s in acted.items():
        item = s.get("item", {})
        if item.get("kind") != "lane_email" or s["status"] != "sent" or not s.get("sent_on") or block.blocks(item) or locked(item, state):
            continue
        sent = dt.date.fromisoformat(s["sent_on"])
        if (today - sent).days >= FOLLOW_UP_DAYS:
            subject, body = drafts.follow_up(item["subject"], f"{sent:%B} {sent.day}", item.get("topic") or "a possible referral arrangement")
            add("follow_up", "followup-" + key, f"Follow up: {item['title']}", item["to"], item["phone"], min(item["score"] + 5, 100),
                [f"No reply logged since {sent}", "Last message to this company"], subject, body, item["source"], companies=item["companies"], parent=key, lane=item["lane"], **({"after": item["after"]} if item.get("after") else {}))

    items.sort(key=lambda i: (-i["score"], i["id"]))
    used = defaultdict(int)
    for v in acted.values():
        item = v.get("item", {})
        if v.get("sent_on") == str(today) and item.get("kind") in COUNTED | CALLS | {"introduction"}:
            bucket = "call" if item["kind"] in CALLS else "mail"
            if item["kind"] != "introduction":
                used[bucket, item.get("lane", "Equipment")] += 1
            used[bucket] += 1
    live = []
    for i in items:
        bucket = "mail" if i["kind"] in COUNTED else "call" if i["kind"] in CALLS else None
        if bucket and not locked(i, state):  # a locked item can't be sent yet, so it takes no one's place
            if used[bucket, i["lane"]] >= (DAILY_NEW if bucket == "mail" else DAILY_CALLS) or (bucket == "mail" and used["mail"] >= DAILY_TOTAL):
                held.append({"id": i["id"], "title": i["title"], "reason": "over today's limit, comes back tomorrow"})
                continue
            used[bucket, i["lane"]] += 1
            used[bucket] += 1
        elif i["kind"] == "introduction":  # never held back, but it uses up the total
            used["mail"] += 1
        live.append(i)
    held.sort(key=lambda h: -h.get("score", 0))
    return live, held


def start_here(live, plants, state, today, days=7):
    """The few actions to do first: closings within days, then calls that unlock others, then the best-paying buyer."""
    index = {p["id"]: p for p in plants}
    dated = []
    for i in live:
        shops = [index[x] for x in i["plants"] if x in index] if i["kind"] in FIRST_CONTACT else []
        dates = [p["closing_date"] for p in shops if p["closing_date"] and 0 <= (p["closing_date"] - today).days <= days]
        if dates:
            small = any(p.get("signal") == "owner_run" for p in shops)
            dated.append((not small, i["kind"] != "call", min(dates), -i["score"], i["id"], i))
    out = [{"id": d[4], "note": f"Reported to close by {d[2]:%B} {d[2].day}, so this one can't wait."} for d in sorted(dated, key=lambda d: d[:5])[:2]]
    waiting = defaultdict(int)
    for i in live:
        if locked(i, state):
            waiting[i["after"]] += 1
    out += [{"id": i["id"], "note": f"A yes here opens {waiting[i['id']]} more message{'s' if waiting[i['id']] > 1 else ''}."} for i in live if i["id"] in waiting][:1]
    out += [{"id": i["id"], "note": "Has the clearest published fees. Get its terms in writing before you name a company."} for i in live if i["kind"] == "buyer_terms"][:1]
    return out
