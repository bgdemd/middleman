"""Turn leads plus saved state into the approval queue. The queue holds only new things to do.

State is what the person has done, keyed by item id. The page saves it, the engine only reads it:
  {"status": ..., "sent_on": "YYYY-MM-DD", "item": {the queue item as it was when acted on}}
Keeping the item means a changed contact or a removed lead can't restart or hide a conversation.
"""
import datetime as dt
import re
from collections import Counter, defaultdict
from urllib.parse import urlparse

from . import drafts, fees, money, seller as sellers, value, wanted, wants
from .answers import missing
from .data import EMAIL, day, slug, usable_email
from .match import buyers_for, fits, score, usable

DAILY_NEW = 20           # first-contact and follow-up emails offered per lane per day
DAILY_TOTAL = 25         # across all lanes, so a personal Gmail account is not flagged
DAILY_FORMS = 5          # closing plants reachable only by web form; each takes a minute by hand
STALE_DAYS = 45          # a source page read longer ago than this is read again before anyone is emailed
CREDIT_DAYS = 5          # after an introduction the buyer never confirmed
ASK_SELLER_DAYS = (28, 80)  # after the first introduction, when the seller is asked the same
STATUS_DAYS = (21, 45, 90)  # after an introduction, when the buyer is asked how it went
LISTING_DAYS = 10        # a property listing read longer ago than this is checked again before anyone is emailed
FOLLOW_UP_DAYS = 7       # one follow-up, then stop
UNCONFIRMED = 3          # leads a buyer may leave unanswered before it gets no more
CHECK_IN_DAYS = 5        # between two questions to one buyer or seller about how a lead is going
NAMES_MAX = 4            # buyers a seller is asked to consider at once. More would read as a mailing list
SILENT_DAYS = 14         # after an introduction with no answer, the next buyer may be named too
LEADS_A_DAY = 2          # new leads one buyer gets in a day, so each is read
NAMES_ROUNDS = 3         # times a seller is asked to approve buyers, at least a week apart
NAMES_DAYS = 3           # a seller who agreed is waited on for less time, because buyers can't be told until it answers
COUNTED = {"buyer_terms", "plant_email", "follow_up", "lane_email"}
FIRST_CONTACT = {"plant_email", "plant_form"}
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
            who = (s.get("reply_to") or "").lower()  # a parent company or colleague who said no for them
            if who:
                self.mail.add(who)
                if who.split("@")[-1] not in SHARED_MAIL:
                    self.domains.add(who.split("@")[-1])
            if item.get("kind", "").startswith("introduction") and not (item.get("id") or "").startswith("asked-"):
                continue  # the buyer said no. The seller named in the message didn't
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


def _dropped(intro, today):
    """Is this introduction going nowhere? The buyer passed, said no, never got it, or stayed silent."""
    sent = day(intro.get("sent_on"))
    return intro.get("outcome") == "passed" or intro.get("status") in ("opted_out", "bounced") or intro.get("status") == "sent" and bool(sent) and (today - sent).days >= SILENT_DAYS


def due(s, today, wait=FOLLOW_UP_DAYS):
    """Time for the one follow-up: a week after the first email, and not before someone who is away is back."""
    return (today - dt.date.fromisoformat(s["sent_on"])).days >= wait and str(today) > (s.get("away_until") or "")


def dead_addresses(state):
    """{address: "dead" or "blocked"} for every first email that came back."""
    return {v["item"]["to"].lower(): v.get("bounce") or "dead" for v in state.values() if v.get("status") == "bounced" and (v.get("item") or {}).get("to")}


def build(plants, payers, state, suppressed, today, lane_items=()):
    block = Blocklist(suppressed, state)
    acted = {k: v for k, v in state.items() if v.get("status", "ready") != "ready"}
    dead = dead_addresses(acted)
    # An email that never arrived isn't a first contact. The plant is written to again once there is another way in.
    contacted = {pid for v in acted.values() if v["status"] != "bounced" and v.get("item", {}).get("kind") in FIRST_CONTACT for pid in v["item"].get("plants", [])}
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
                      "body": body, "source": source, "plants": list(plant_ids), "companies": sorted(set(companies)), "lane": "Equipment", "payer": "", "parent": "", "low": False, "payout": fees.PLANT_PAYOUT, **extra})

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
        rank = 70 + min(fit, 20) if asking else 100 + round(90 * fit / len(plants)) + (50 if p["rules"].get("schedule") or p["rules"].get("profit_share") else 0) - (110 if p["rules"].get("exclusive") else 0)
        add("buyer_terms" if email else "buyer_form", item_id, p["name"], email, p["phone"], rank, why, subject, body,
            p["contact_url"] or p["source_url"], companies=[p["name"]], payer=p["id"], payout=fees.payout(p))

    # First contact with plants, in writing only: one message per inbox or web form.
    by_email, by_form = defaultdict(list), defaultdict(list)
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
        elif x.get("checked_at") and (today - (day(x["checked_at"]) or dt.date.min)).days > STALE_DAYS:
            held.append({"id": x["id"], "title": name, "reason": f"source last read on {x['checked_at']}, so read it again and update checked_at", "score": x["score"], "source": x["source_url"]})
        elif email and email.lower() not in dead:
            by_email[email.lower()].append(x)
        elif x.get("form_url"):
            by_form[x["form_url"]].append(x)
        elif email:
            held.append({"id": x["id"], "title": name, "reason": f"{email} " + ("refused our email, so find its web form" if dead[email.lower()] == "blocked" else "doesn't exist any more, so find another address or a web form"), "score": x["score"], "source": x["source_url"]})
        else:
            held.append({"id": x["id"], "title": name, "reason": "can only be phoned, so it is parked" if x["phone"] else "no published business contact yet", "score": x["score"], "source": x["source_url"]})

    for kind, groups in (("plant_email", by_email), ("plant_form", by_form)):
        for group in groups.values():
            group.sort(key=lambda x: (-x["score"], x["id"]))
            best = group[0]
            where = "; ".join(f"{x['city']}, {x['state']}" for x in group)
            why = best["why"] + [f"Buyers that fit: {', '.join(best['buyers'][:4])}"]
            to = usable_email(best) if kind == "plant_email" else ""
            item_id = "plant-" + slug(to) if to else "form-" + best["id"]
            subject, body = drafts.plant_intro(group, today)
            if best.get("form_note") and not to:
                why.append("Form: " + best["form_note"])
            if item_id in acted:  # same inbox, but a plant that wasn't in the first message
                held.append({"id": best["id"], "title": f"{best['company']}, {where}", "reason": "same inbox as an earlier message, so mention it in that conversation"})
                continue
            names = " and ".join(sorted({x["company"] for x in group}))
            add(kind, item_id, f"{names} ({where})", to, best["phone"], best["score"], why, subject, body, best["source_url"] if to else best["form_url"],
                [x["id"] for x in group], [x["company"] for x in group], state=best["state"])

    on_file = {p["id"]: p for p in payers}
    for key, s in acted.items():  # one reminder to a buyer who hasn't stated terms, and to a seller who hasn't approved the buyers named
        item = s.get("item", {})
        naming, buyer = key.startswith("names-"), item.get("kind") == "buyer_terms"
        if not (naming or buyer) or s["status"] != "sent" or not s.get("sent_on") or not item.get("to") or block.blocks(item) or not due(s, today, NAMES_DAYS if naming else FOLLOW_UP_DAYS):
            continue
        sent = day(s["sent_on"])
        when, why = f"{sent:%B} {sent.day}", [f"No reply logged since {sent}", "Last message about this"]
        if naming:
            names = [on_file[b]["name"] for b in item.get("buyers", []) if b in on_file]
            if not names or state.get(item.get("parent"), {}).get("status") != "agreed" or any(k.startswith("names-") and k.endswith("-" + item["parent"]) and v["status"] in ("agreed", "replied") for k, v in acted.items()):
                continue
            subject, body = drafts.names_reminder(item["subject"], when, names)
            why.insert(0, "Seller agreed, and introductions wait for this answer")
        else:
            p = on_file.get(item.get("payer"))
            if not p or not (usable(p) or p["tier"] == "ask"):
                continue
            subject, body = drafts.buyer_follow_up(item["subject"], when, p["tier"] == "ask")
        add("follow_up", "followup-" + key, f"Follow up: {item['title']}", item["to"], item.get("phone", ""), 298 if naming else item["score"] + 5, why, subject, body, item["source"],
            item.get("plants", []), item.get("companies", []), parent=key, **({"state": item["state"]} if item.get("state") else {}), **({} if naming else {"payer": item.get("payer", ""), "payout": item.get("payout", "")}))

    for key, s in acted.items():
        item = s.get("item", {})
        if item.get("kind") not in FIRST_CONTACT or key.startswith("names-") or block.blocks(item):
            continue
        common = dict(plant_ids=item["plants"], companies=item["companies"], parent=key)
        place = {"state": item["state"]} if item.get("state") else {}
        if s["status"] == "sent" and item["kind"] == "plant_email" and s.get("sent_on"):
            sent = dt.date.fromisoformat(s["sent_on"])
            rows = [index[p] for p in item["plants"] if p in index]
            over = rows and all(x.get("hold") for x in rows)  # sold or auctioned since we wrote
            if due(s, today) and not over:
                subject, body = drafts.follow_up(item["subject"], f"{sent:%B} {sent.day}")
                add("follow_up", "followup-" + key, f"Follow up: {item['title']}", item["to"], item["phone"], item["score"] + 5,
                    [f"No reply logged since {sent}", "Last message to this company"], subject, body, item["source"], **common, **place)
        if s["status"] == "replied" and s.get("referred") and not key.startswith("ref-"):
            group = [index[p] for p in item["plants"] if p in index]
            if group and not block.hits(s["referred"], companies=item["companies"], plant_ids=item["plants"]):
                subject, body = drafts.referred(group, today, item["to"] or "your company")
                add("plant_email", "ref-" + key, f"{item['title']}: the person they named", s["referred"], "", item["score"] + 10,
                    [f"{item['to'] or 'Their reply'} pointed to this address", "They answered, so this is not a cold email"], subject, body, item["source"],
                    item["plants"], item["companies"], **place)
        if s["status"] == "agreed" and not (key.startswith("ref-") and state.get(key[4:], {}).get("status") == "agreed"):
            group = [index[p] for p in item["plants"] if p in index]
            if listed := wants.kinds_listed(s.get("equipment")):  # the list decides, so a specialist is offered its part too
                group = [{**x, "machinery": x["machinery"] | listed} for x in group]
            takers = [p for p in agreed if any(p in buyers_for(x, payers) for x in group)]
            intro = lambda p: f"lead-{p['id']}-{key}"
            gone = [p for p in payers if intro(p) in acted and acted[intro(p)]["status"] != "skipped"]
            already = {k: v for k, v in sellers.talking_to(s, takers).items() if s.get("allow") != k and intro(on_file[k]) not in acted}
            held += [{"id": intro(p), "title": f"Introduce {item['title']} to {p['name']}", "reason": f"the seller already talks to them, so they'd owe no fee. It wrote: \"{already[p['id']]}\""} for p in takers if p["id"] in already]
            takers = [p for p in takers if p["id"] not in already]
            open_to = [p for p in takers if not p["rules"].get("exclusive")]
            if any(p["rules"].get("exclusive") for p in gone):
                continue
            if not open_to and not gone:
                open_to = takers[:1]
            seller = s.get("reply_to") or item["to"]
            if seller:  # a seller reached only by web form is asked by hand, as the introduction itself reminds
                asked = [v for k, v in acted.items() if k.startswith("names-") and v.get("item", {}).get("parent") == key and v["status"] not in ("bounced", "skipped")]
                choice = {b: say for v in asked for b, say in (v.get("buyer_choices") or {}).items()}
                approved = {b for v in asked if v["status"] == "agreed" for b in v["item"].get("buyers", []) if choice.get(b, "yes") == "yes"}
                started = {p["id"] for p in open_to if intro(p) in acted or f"register-{p['id']}-{key}" in acted}
                new = [p for p in open_to if p["id"] not in started and not any(p["id"] in v["item"].get("buyers", []) for v in asked)]
                named = {b for v in asked for b in v["item"].get("buyers", [])} | started
                live = {b for b in named if choice.get(b) != "no" and not _dropped(acted.get(f"lead-{b}-{key}", {}), today)}
                new = value.best_first(new, s.get("equipment") or "", group, {p["id"]: state.get("terms-" + p["id"], {}).get("terms") or "" for p in new})
                new, later = new[:max(NAMES_MAX - len(live), 0)], new[max(NAMES_MAX - len(live), 0):]
                held += [{"id": intro(p), "title": f"Introduce {item['title']} to {p['name']}", "reason": f"{NAMES_MAX} better placed buyers go first. It takes the place of one that drops out"} for p in later]
                rounds = [v for k, v in acted.items() if k.startswith("names-") and k.endswith("-" + key)]
                tries, last = len(rounds) + 1, max((day(v.get("sent_on")) or dt.date.min for v in rounds), default=None)
                waiting = any(v["status"] in ("sent", "sending", "check") or v["status"] == "replied" and not v.get("answered_on") for v in rounds)
                if new and rounds and (waiting or tries > NAMES_ROUNDS or last and (today - last).days < FOLLOW_UP_DAYS):
                    # Buyers agree one by one. The seller hears about them together, not in an email each.
                    why = "it hasn't answered about the buyers already named" if waiting else f"it was asked {NAMES_ROUNDS} times already" if tries > NAMES_ROUNDS else "it was asked less than a week ago"
                    held.append({"id": f"names-{tries}-{key}", "title": f"Name {', '.join(p['name'] for p in new)} to {item['title']}", "reason": why})
                elif new:
                    subject, body = drafts.name_buyers(group, new)
                    add("plant_email", f"names-{tries}-{key}", f"Name the buyers to {item['title']}", seller, "", 299, ["Seller agreed", "They were promised the buyers' names before anything is shared", "Introductions unlock once they say yes"],
                        subject, body, item["source"], buyers=[p["id"] for p in new], buyer_names={p["id"]: p["name"] for p in new}, **common, **place)
                held += [{"id": intro(p), "title": f"Introduce {item['title']} to {p['name']}", "reason": "their answer about this buyer isn't clear. Read it, then set the buyer to yes or no"}
                         for p in open_to if choice.get(p["id"]) == "unclear" and p["id"] not in started]
                open_to = [p for p in open_to if p["id"] in approved | started and (choice.get(p["id"], "yes") == "yes" or intro(p) in acted)]
            for p in open_to:
                silent = [k for k, v in acted.items() if k.startswith("lead-") and (v.get("item") or {}).get("payer") == p["id"] and v["status"] == "sent" and day(v.get("sent_on")) and (today - day(v["sent_on"])).days >= CREDIT_DAYS]
                if len(silent) >= UNCONFIRMED and intro(p) not in acted:
                    held.append({"id": intro(p), "title": f"Introduce {item['title']} to {p['name']}", "reason": f"it hasn't answered about the last {len(silent)} leads, so your credit for them isn't in writing. Get that first"})
                    continue
                share = [x for x in group if fits(x, p)] or group  # one inbox can cover plants this buyer doesn't take
                email = usable_email(p)
                guess, worth = value.note(p, s.get("equipment") or "", state.get("terms-" + p["id"], {}).get("terms") or "")
                warn = p["rules"].get("warn", []) + ([worth] if worth else [])
                if said := (state.get("terms-" + p["id"], {}).get("terms") or "").strip():
                    warn = [f"Their terms, in their words: {said}", *warn]
                rank = 200 + min(guess // 1000, 99)  # the buyer likely to pay most comes first
                if gaps := missing(s.get("equipment") or "", s.get("contact") or "", s.get("said") or ""):
                    warn = [*warn, "The buyer will ask for: " + ", ".join(gaps)]
                if s.get("signed") and s["signed"].split(",")[0] not in (s.get("contact") or ""):
                    warn = [*warn, f"Their reply was signed by {s['signed']}. Add the name if this is the person who decides"]
                tags = set().union(*(x["machinery"] for x in group))
                if owed := sellers.claims(s):
                    warn = ["The message passes on what the seller said about leases or loans. Check that it is right", *warn]
                if past := sellers.story(s):
                    warn = ["The message passes on what the seller said about faults and use. Check that it is right and fine to share", *warn]
                if p["rules"].get("mdna"):
                    warn = [*warn, "Listed as a member by the machinery dealers' association, MDNA"]
                if folder := sellers.photos(s):
                    warn = ["The message includes the seller's photo link. Open it first to check that it shows only the machines", *warn]
                if asked := wanted.matches(s.get("equipment"), p.get("wanted") or []):
                    rank = min(rank + 30, 299)
                    warn = [*(f"They publicly ask for \"{ad}\", and the seller lists \"{have}\"" for have, ad in asked[:3]), *warn]
                likes = [wants.judge(x, state.get("terms-" + p["id"], {}).get("wants")) for x in group]
                if likes and all(n < 0 for n, _ in likes):
                    rank = 200  # still offered, but after buyers who want this kind
                elif any(n > 0 for n, _ in likes):
                    rank = min(rank + 30, 299)
                warn = [*dict.fromkeys(why for _, why in likes if why), *warn]
                for passed_on, reason in money.passes(state, p["id"]):
                    if not passed_on or passed_on & tags:
                        rank = 200  # still offered, but after buyers with no such history
                        warn = [f"Before you send: they passed on a similar lead. \"{reason}\"", *warn]
                reg = f"register-{p['id']}-{key}"
                if p["rules"].get("register_first") and state.get(reg, {}).get("status") != "agreed":
                    subject, body = drafts.register_lead(p, share, s.get("equipment") or "")
                    add("introduction" if email else "introduction_form", reg, f"Register {item['title']} with {p['name']}", email, p["phone"], rank,
                        ["Seller agreed", "This buyer wants leads registered without the company name first. Check that the list doesn't name the company", *warn], subject, body,
                        p["contact_url"] or p["source_url"], payer=p["id"], machinery=sorted(tags), **common)
                    continue
                subject, body = drafts.buyer_lead(p, share, item["to"] or item["source"], s.get("equipment") or "", s.get("contact") or "", day(s.get("out_by")), owed, folder, past)
                add("introduction" if email else "introduction_form", intro(p), f"Introduce {item['title']} to {p['name']}", email, p["phone"], rank,
                    ["Seller agreed", f"{p['name']} confirmed terms", "The seller said yes to this buyer by name" if seller else "Check that the seller agreed to this buyer by name", *warn], subject, body, p["contact_url"] or p["source_url"], payer=p["id"], machinery=sorted(tags), **common)

    # A finder is paid only if the buyer reports the sale, so ask. Introductions are the person's to send, and so are these.
    for key, s in acted.items():
        item = s.get("item", {})
        if key.startswith("lead-") and s["status"] == "sent" and day(s.get("sent_on")) and (today - day(s["sent_on"])).days >= CREDIT_DAYS and str(today) > (s.get("away_until") or "") and not block.blocks(item):
            sent = day(s["sent_on"])
            subject, body = drafts.credit_check(" and ".join(item["companies"]), f"{sent:%B} {sent.day}")
            add(item["kind"], f"credit-{key}", f"Get your credit confirmed: {item['title']}", item["to"], item["phone"], 195,
                [f"Sent {(today - sent).days} days ago and never confirmed", "Without their written yes, a fee is hard to claim"], subject, body, item["source"],
                item["plants"], item["companies"], payer=item.get("payer", ""), machinery=item.get("machinery", []))
        if not key.startswith("lead-") or s["status"] != "agreed" or s.get("sold_on") or money.amount(s.get("fee")) or not s.get("sent_on") or block.blocks(item):
            continue
        sent = dt.date.fromisoformat(s["sent_on"])
        n = sum((today - sent).days >= d for d in STATUS_DAYS)
        if s.get("outcome") or any(state.get(f"status-{x}-{key}", {}).get("outcome") for x in range(1, len(STATUS_DAYS) + 1)):
            continue  # they already said how it went
        if n:
            subject, body = drafts.status_check(" and ".join(item["companies"]), f"{sent:%B} {sent.day}")
            add(item["kind"], f"status-{n}-{key}", f"Ask how it went: {item['title']}", item["to"], item["phone"], 190,
                [f"Introduced {(today - sent).days} days ago and no fee recorded", "Buyers don't always report a sale"], subject, body, item["source"],
                item["plants"], item["companies"], payer=item.get("payer", ""), machinery=item.get("machinery", []))

    for key, s in acted.items():  # the seller's side of the same question
        item = s.get("item") or {}
        met = {k: v for k, v in acted.items() if k.startswith("lead-") and (v.get("item") or {}).get("parent") == key and v["status"] in ("sent", "replied", "agreed") and day(v.get("sent_on"))}
        told = {k: v for k, v in acted.items() if k.startswith("asked-") and (v.get("item") or {}).get("parent") == key}
        bought = {v["sold_to"] for v in told.values() if v.get("sold_to")}
        for k, v in met.items():
            if v["item"].get("payer") in bought and not v.get("sold_on") and not money.amount(v.get("fee")) and not block.blocks(v["item"]):
                sent, it = day(v["sent_on"]), v["item"]
                subject, body = drafts.sale_claim(" and ".join(it["companies"]), f"{sent:%B} {sent.day}")
                words = next(x["sold_words"] for x in told.values() if x.get("sold_to") == it["payer"])
                add(it["kind"], f"claim-{k}", f"Ask for your fee: {it['title']}", it["to"], it["phone"], 292, [f"The seller says it sold to them: \"{words}\"", "The buyer hasn't reported it"], subject, body, it["source"],
                    it["plants"], it["companies"], payer=it["payer"], machinery=it.get("machinery", []))
        seller = s.get("reply_to") or item.get("to")
        open_ = {k: v for k, v in met.items() if not v.get("sold_on")}
        if not open_ or not seller or any("sold_words" in v for v in told.values()) or block.blocks({**item, "to": seller}) or block.blocks(item):
            continue
        first_on = min(day(v["sent_on"]) for v in open_.values())
        n = sum((today - first_on).days >= d for d in ASK_SELLER_DAYS)
        names = {v["item"]["payer"]: on_file[v["item"]["payer"]]["name"] for v in open_.values() if v["item"].get("payer") in on_file}
        if n and names and str(today) > (s.get("away_until") or ""):
            subject, body = drafts.seller_check(list(names.values()), f"{first_on:%B} {first_on.day}")
            add("introduction", f"asked-{n}-{key}", f"Ask the seller how it went: {item['title']}", seller, "", 188, [f"Introduced {(today - first_on).days} days ago and no sale recorded", "Buyers don't always report a sale, and the seller knows"],
                subject, body, item["source"], item["plants"], item["companies"], parent=key, buyer_names=names)

    for row in money.ledger(state, today):
        n = money.reminder(row, today)
        item = state[row["id"]].get("item") or {}
        if n and row["fee"] and not block.blocks(item):
            subject, body = drafts.fee_reminder(" and ".join(item["companies"]), row["fee"], row["due"])
            add(item["kind"], f"overdue-{n}-{row['id']}", f"Fee overdue: {row['title']}", item["to"], item["phone"], 290,
                [f"${row['fee']:,.2f} was due on {row['due']}", "Check your bank account before sending", *([] if row["stated"] else ["The buyer stated no payment date, so this assumes 30 days. Check the agreement"])],
                subject, body, item["source"], item["plants"], item["companies"], payer=row["payer"])

    # A buyer with many leads would get a check-in for each. One at a time, the most important first, with some days between.
    checks = ("credit-", "status-", "overdue-", "claim-", "asked-")
    asked_on = {}
    for k, v in acted.items():
        if k.startswith(checks) and (to := (v.get("item") or {}).get("to", "").lower()) and day(v.get("sent_on")):
            asked_on[to] = max(asked_on.get(to, dt.date.min), day(v["sent_on"]))
    for i in sorted((i for i in items if i["id"].startswith(checks) and i["to"]), key=lambda i: (-i["score"], i["id"])):
        to = i["to"].lower()
        wait = 1 if i["id"].startswith(("overdue-", "claim-")) else CHECK_IN_DAYS  # money that is due doesn't wait for politeness
        if to in asked_on and (today - asked_on[to]).days < wait:
            items.remove(i)
            held.append({"id": i["id"], "title": i["title"], "reason": "one check-in at a time: another goes to this address first" if asked_on[to] == today else f"one check-in at a time: another went out on {asked_on[to]}"})
        else:
            asked_on[to] = today

    given = Counter((v.get("item") or {}).get("to", "").lower() for k, v in acted.items() if k.startswith(("lead-", "register-")) and day(v.get("sent_on")) == today)
    for i in sorted((i for i in items if i["id"].startswith(("lead-", "register-")) and i["to"]), key=lambda i: (-i["score"], i["id"])):
        if given[i["to"].lower()] >= LEADS_A_DAY:
            items.remove(i)
            held.append({"id": i["id"], "title": i["title"], "reason": f"this buyer already gets {LEADS_A_DAY} new leads today, so this one follows tomorrow"})
        else:
            given[i["to"].lower()] += 1

    # Other lanes arrive as finished drafts. One company is contacted by one lane only.
    known = {i["to"].lower() for i in items if i["to"]} | {v["item"].get("to", "").lower() for v in acted.values() if v.get("item")} - {""}
    for x in sorted(lane_items, key=lambda i: (-i["score"], i["id"])):
        if x["id"] in acted or block.blocks(x):
            continue
        if x.get("after") and state.get(x["after"], {}).get("status") in ("opted_out", "skipped"):
            held.append({"id": x["id"], "title": x["title"], "reason": "the company it depends on said no or was skipped"})
            continue
        if x.get("hold"):
            held.append({"id": x["id"], "title": x["title"], "reason": x["hold"], "source": x["source"]})
            continue
        if x.get("seen_on") and (today - dt.date.fromisoformat(x["seen_on"])).days > LISTING_DAYS:
            held.append({"id": x["id"], "title": x["title"], "reason": f"listing last seen on {x['seen_on']}, so open it again first: it may be sold", "source": x["source"]})
            continue
        goes_on = state.get(x.get("after") or "", {}).get("status") == "agreed"  # leads for a partner who said yes; the person sends them
        if x["to"] and x["to"].lower() in known and not goes_on:
            held.append({"id": x["id"], "title": x["title"], "reason": "another message already goes to this inbox"})
            continue
        known.add(x["to"].lower())
        items.append(x)
    ruled_out = {x["id"] for x in lane_items if x.get("hold")}
    for key, s in acted.items():
        item = s.get("item", {})
        if key in ruled_out or item.get("kind") != "lane_email" or s["status"] != "sent" or not s.get("sent_on") or block.blocks(item) or locked(item, state):
            continue
        sent = dt.date.fromisoformat(s["sent_on"])
        if due(s, today):
            subject, body = drafts.follow_up(item["subject"], f"{sent:%B} {sent.day}", item.get("topic") or "a possible referral arrangement")
            add("follow_up", "followup-" + key, f"Follow up: {item['title']}", item["to"], item["phone"], min(item["score"] + 5, 100),
                [f"No reply logged since {sent}", "Last message to this company"], subject, body, item["source"], companies=item["companies"], parent=key, lane=item["lane"],
                low=item.get("low", False), payout=item.get("payout", ""), **({"after": item["after"]} if item.get("after") else {}))

    # One company gets one first email, even when two of its plants or brands list different addresses.
    domain = lambda i: (i.get("to") or "").lower().split("@")[-1]
    first = lambda i: i["kind"] in ("plant_email", "buyer_terms", "lane_email") and not i["id"].startswith(("ref-", "names-")) and not i.get("after") and domain(i) not in SHARED_MAIL | {""}
    written = {domain(v["item"]) for v in acted.values() if v.get("item") and first({"id": "", "kind": "", **v["item"]}) and v["status"] not in ("bounced", "skipped")}
    for i in sorted(items, key=lambda i: (i["low"], -i["score"], i["id"])):
        if first(i):
            if domain(i) in written:
                items.remove(i)
                held.append({"id": i["id"], "title": i["title"], "reason": f"another first email already goes to {domain(i)}"})
            written.add(domain(i))

    items.sort(key=lambda i: (i["low"], -i["score"], i["id"]))  # deals that can't reach the payout goal go last
    used = defaultdict(int)
    for v in acted.values():
        item = v.get("item", {})
        if v.get("sent_on") == str(today) and item.get("kind") in COUNTED | {"introduction", "plant_form"}:
            bucket = "form" if item["kind"] == "plant_form" else "mail"
            if item["kind"] != "introduction":
                used[bucket, item.get("lane", "Equipment")] += 1
            used[bucket] += 1
    live = []
    for i in items:
        bucket = "mail" if i["kind"] in COUNTED else "form" if i["kind"] == "plant_form" else None
        if bucket and not locked(i, state) and not i["low"]:  # locked and low-payout items take no one's place; the page checks the limits again
            if used[bucket, i["lane"]] >= (DAILY_NEW if bucket == "mail" else DAILY_FORMS) or (bucket == "mail" and used["mail"] >= DAILY_TOTAL):
                held.append({"id": i["id"], "title": i["title"], "reason": "over today's limit, comes back tomorrow"})
                continue
            used[bucket, i["lane"]] += 1
            used[bucket] += 1
        elif i["kind"] == "introduction":  # never held back, but it uses up the total
            used["mail"] += 1
        live.append(i)
    shown = {i["id"] for i in live}
    for i in [i for i in live if locked(i, state) and i["after"] not in shown | set(acted)]:  # comes with the item that unlocks it
        live.remove(i)
        held.append({"id": i["id"], "title": i["title"], "reason": "comes with the company it depends on"})
    held.sort(key=lambda h: -h.get("score", 0))
    return live, held

