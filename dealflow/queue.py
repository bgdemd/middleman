"""Turn leads plus saved state into the approval queue. The queue holds only new things to do.

State is what the person has done, keyed by item id. The page saves it, the engine only reads it:
  {"status": ..., "sent_on": "YYYY-MM-DD", "item": {the queue item as it was when acted on}}
Keeping the item means a changed contact or a removed lead can't restart or hide a conversation.
"""
import datetime as dt
import re
from collections import defaultdict

from . import drafts
from .data import slug, usable_email
from .match import buyers_for, score, usable

DAILY_NEW = 10           # first-contact and follow-up emails offered per day
DAILY_CALLS = 5          # best-scored calls only
FOLLOW_UP_DAYS = 7       # one follow-up, then stop
COUNTED = {"buyer_terms", "plant_email", "follow_up"}
FIRST_CONTACT = {"plant_email", "call"}
SHARED_MAIL = {"gmail.com", "yahoo.com", "outlook.com", "hotmail.com", "aol.com", "icloud.com", "comcast.net"}


def digits(phone):
    return re.sub(r"\D", "", phone or "")[-10:]


def company_key(name):
    return re.sub(r"[^a-z0-9]", "", re.sub(r"\(.*?\)", "", name.lower()))


class Blocklist:
    """Everyone who said no, plus suppressed.txt. Matches address, company domain, phone or company."""

    def __init__(self, lines, state):
        self.mail = {s.strip().lower() for s in lines if s.strip()}
        self.phones, self.companies, self.plants = set(), set(), set()
        for s in state.values():
            if s.get("status") != "opted_out":
                continue
            item = s.get("item", {})
            to = (item.get("to") or s.get("to") or "").lower()
            if to:
                self.mail.add(to)
                if to.split("@")[-1] not in SHARED_MAIL:
                    self.mail.add(to.split("@")[-1])
            if digits(item.get("phone")):
                self.phones.add(digits(item["phone"]))
            self.companies.update(company_key(c) for c in item.get("companies", []))
            self.plants.update(item.get("plants", []))

    def hits(self, email="", phone="", company="", plant_id=""):
        e = email.lower()
        return bool((e and (e in self.mail or e.split("@")[-1] in self.mail)) or (digits(phone) and digits(phone) in self.phones)
                    or (company and company_key(company) in self.companies) or plant_id in self.plants)


def build(plants, payers, state, suppressed, today):
    block = Blocklist(suppressed, state)
    acted = {k: v for k, v in state.items() if v.get("status", "ready") != "ready"}
    contacted = {pid for v in acted.values() if v.get("item", {}).get("kind") in FIRST_CONTACT for pid in v["item"].get("plants", [])}
    items, held = [], []

    def add(kind, item_id, title, to, phone, score_, why, subject, body, source, plant_ids=(), companies=(), **extra):
        if item_id in acted:
            return
        issues = drafts.problems(kind, subject, body)
        if issues:
            held.append({"id": item_id, "title": title, "reason": "; ".join(issues)})
            return
        items.append({"id": item_id, "kind": kind, "title": title, "to": to, "phone": phone, "score": score_, "why": why, "subject": subject,
                      "body": body, "source": source, "plants": list(plant_ids), "companies": sorted(set(companies)), "payer": "", "parent": "", **extra})

    # Buyers first: without agreed terms there is no fee.
    agreed = []
    for p in payers:
        if p["rules"].get("auction") and not usable(p):
            held.append({"id": p["id"], "title": p["name"], "reason": "runs auctions, so get a lawyer's OK on state auction rules first", "source": p["source_url"]})
        if not usable(p) or block.hits(p["email"], p["phone"], p["name"]):
            continue
        item_id = "terms-" + p["id"]
        if state.get(item_id, {}).get("status") == "agreed":
            agreed.append(p)
        fits = sum(p in buyers_for(x, payers) for x in plants)
        if not fits:
            continue
        why = [f"Fits {fits} of {len(plants)} plants", p["fee_terms_quote"] or "No amount published"]
        if p["rules"].get("exclusive"):
            why.append("Wants leads nobody else has seen, so use it only for a lead you give to no one else")
        email = usable_email(p)
        subject, body = drafts.buyer_terms(p)
        rank = 100 + fits + (50 if p["rules"].get("schedule") else 0) - (110 if p["rules"].get("exclusive") else 0)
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
        if x["id"] in contacted or block.hits(email, x["phone"], x["company"], x["id"]):
            continue
        if not x["buyers"]:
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
                item_id, to, subject, body = "call-" + best["id"], "", f"Call {best['company']}", drafts.call_script(best)
            else:
                item_id, to = "plant-" + slug(usable_email(best)), usable_email(best)
                subject, body = drafts.plant_intro(group, today)
                if item_id in acted:  # same inbox, but a plant that wasn't in the first message
                    held.append({"id": best["id"], "title": f"{best['company']}, {where}", "reason": "same inbox as an earlier message, so mention it in that conversation"})
                    continue
            add(kind, item_id, f"{best['company']} ({where})", to, best["phone"], best["score"], why, subject, body, best["source_url"],
                [x["id"] for x in group], [x["company"] for x in group])

    for key, s in acted.items():
        item = s.get("item", {})
        if item.get("kind") not in FIRST_CONTACT or block.hits(item.get("to", ""), item.get("phone", "")) or set(item["plants"]) & block.plants:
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
            fits = [p for p in agreed if any(p in buyers_for(x, payers) for x in group)]
            intro = lambda p: f"lead-{p['id']}-{key}"
            gone = [p for p in payers if intro(p) in acted and acted[intro(p)]["status"] != "skipped"]
            open_to = [p for p in fits if not p["rules"].get("exclusive")]
            if any(p["rules"].get("exclusive") for p in gone):
                continue
            if not open_to and not gone:
                open_to = fits[:1]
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

    items.sort(key=lambda i: (-i["score"], i["id"]))
    used = lambda kinds: sum(v.get("sent_on") == str(today) and v.get("item", {}).get("kind") in kinds for v in acted.values())
    room = {"mail": DAILY_NEW - used(COUNTED), "call": DAILY_CALLS - used({"call"})}
    live = []
    for i in items:
        bucket = "mail" if i["kind"] in COUNTED else "call" if i["kind"] == "call" else None
        if bucket:
            if room[bucket] <= 0:
                held.append({"id": i["id"], "title": i["title"], "reason": "over today's limit, comes back tomorrow"})
                continue
            room[bucket] -= 1
        live.append(i)
    held.sort(key=lambda h: -h.get("score", 0))
    return live, held
