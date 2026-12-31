"""Pick today's automatic emails. Nothing is sent here: the daily job claims each one, sends it, then records it.

Automatic sending is on only while the page's settings/auto document says so. The person turns it on or off there.
"""
import datetime as dt

try:
    import holidays
except ImportError:
    holidays = None

from . import drafts, zones
from .replies import paused
from .queue import COUNTED, DAILY_NEW, DAILY_TOTAL, SHARED_MAIL, Blocklist, company_key, locked

WARM_UP_DAYS, WARM_UP = 3, 10  # start small, so a personal Gmail account isn't flagged
TROUBLE = 3                    # this many bounces or unclear sends in a week stops everything
ADULTS_ONLY = {"records-micro1-company-referral-terms"}
HOLIDAYS = {(1, 1), (7, 4), (12, 25)}


def day_off(day):
    """Weekends, US federal holidays (with the days they're observed), the day after Thanksgiving and Christmas Eve."""
    if day.weekday() > 4 or (day.month, day.day) in HOLIDAYS | {(12, 24)}:
        return True
    if not holidays:
        return False
    us = holidays.US(years=[day.year, day.year + 1])
    yesterday = us.get(day - dt.timedelta(days=1)) or ""
    return day in us or "Thanksgiving" in yesterday


def talking(state):
    """Domains and companies in a live conversation. Nobody else there gets a first email while someone is answering."""
    domains, names = set(), set()
    for s in state.values():
        item = s.get("item") or {}
        if s.get("status") in ("replied", "agreed", "won"):
            domains.add((item.get("to") or "").lower().split("@")[-1])
            names |= {company_key(c) for c in item.get("companies", [])}
    return domains - SHARED_MAIL - {""}, names


def outbox(items, state, me, auto, suppressed, today, now=None, restarts=None):
    """Return (messages, reason). An empty list always comes with a reason. With `now`, only this hour's share for places in business hours."""
    if auto.get("on") is not True:
        return [], "automatic sending is off"
    name, address = (me.get("name") or "").strip(), (me.get("address") or "").strip()
    if not name or len(address) < 10:
        return [], "name or postal address is missing"
    if day_off(today):
        return [], "not a working day"
    block = Blocklist(suppressed, state)
    if block.bad:
        return [], "suppressed.txt has a line that can't be read"
    mail = [s for s in state.values() if s.get("item", {}).get("kind") in COUNTED | {"introduction"} and s.get("sent_on")]
    week = str(today - dt.timedelta(days=7))
    if sum(s["status"] in ("bounced", "check", "sending") and s["sent_on"] >= week for s in mail) >= TROUBLE:
        return [], "too many bounces or unclear sends this week"
    days = {s["sent_on"] for s in mail if s["sent_on"] < str(today)}
    done = [s for s in mail if s["sent_on"] == str(today)]
    room = (WARM_UP if len(days) < WARM_UP_DAYS else DAILY_TOTAL) - len(done)
    per_lane = {}
    for s in done:
        if s["item"]["kind"] != "introduction":
            per_lane[s["item"].get("lane", "Equipment")] = per_lane.get(s["item"].get("lane", "Equipment"), 0) + 1
    if now and room > 0:
        room = zones.share(room, now)
    busy, names = talking(state)
    stopped = paused(state, today, restarts)
    today_domains = {s["item"]["to"].lower().split("@")[-1] for s in done} - SHARED_MAIL
    out = []
    for i in sorted(items, key=lambda i: (-i["score"], i["id"])):
        if len(out) >= room:
            break
        first = i["kind"] != "introduction"
        # An email to a colleague someone named ("ref-"), or one naming buyers to a seller ("names-"), continues a conversation, so the person sends it too.
        # An introduction shares a seller's details with a buyer, so the person always sends it.
        if (i["kind"] not in COUNTED or i["low"] or i["id"] in state or i["id"].startswith(("ref-", "names-", "followup-names-")) or locked(i, state) or block.blocks(i)
                or (i["id"] in ADULTS_ONLY and auto.get("adult") is not True) or (first and per_lane.get(i["lane"], 0) >= DAILY_NEW)
                or drafts.problems(i["kind"], i["subject"], i["body"])):
            continue
        if i["kind"] != "follow_up" and i["lane"] in stopped:
            continue
        domain = i["to"].lower().split("@")[-1]
        if now and not zones.open_now(i.get("state", ""), now):
            continue
        if first and (domain in busy | today_domains or names & {company_key(c) for c in i["companies"]}):
            continue
        parent = state.get(i["parent"], {}) if i["kind"] == "follow_up" else {}
        if i["kind"] == "follow_up" and parent.get("status") != "sent":
            continue
        body = i["body"].replace("{{NAME}}", name).replace("{{ADDRESS}}", address)
        if "{{" in body or "[ADD" in body:
            continue
        if first:
            per_lane[i["lane"]] = per_lane.get(i["lane"], 0) + 1
            if domain not in SHARED_MAIL:
                today_domains.add(domain)
        out.append({"id": i["id"], "to": i["to"], "subject": i["subject"], "body": body, "thread": parent.get("thread", ""),
                    "claim": {"status": "sending", "sent_on": str(today), "by": "auto", "item": {k: v for k, v in i.items() if k != "status"}}})
    why = "".join(f"{lane} is paused: {reason}. " for lane, reason in sorted(stopped.items()))
    return out, "" if out else why + "nothing new to send, or today's limit is reached, or nobody is in business hours now"
