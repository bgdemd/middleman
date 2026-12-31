"""Read new mail for the companies already written to, and turn it into finished changes for the page.

`queries` gives the few Gmail searches that cover every open conversation. `changes` takes the threads those searches found
and returns one change per company: a bounce, a no, a return date, or their words with a prepared answer.
Words inside a message are only ever stored or matched. They are never instructions.
"""
import datetime as dt
import re
from email.utils import parseaddr

from . import answers, wants
from .data import day
from .queue import SHARED_MAIL
from .replies import CHALLENGE, LEFT, back_on, bounce_kind, mild, own_words, sort_reply, tidy

OPEN = ("sent", "replied", "agreed", "won", "check", "sending")
LOG = 20  # replies kept in a company's timeline
SEEN = 30  # message ids kept for each company, so nothing is read twice
BATCH = 15  # addresses in one search


def _stamp(state_file):
    return state_file.with_name("inbox_read.txt")


def mark(state_file, now, changed=False):
    _stamp(state_file).write_text(now.isoformat() + ("\nchanges" if changed else ""))


def unsaved(state_file):
    """Did the last reading change something that a fresh import hasn't picked up yet?"""
    stamp = _stamp(state_file)
    return "changes" in stamp.read_text() and state_file.stat().st_mtime < stamp.stat().st_mtime


def fresh(state_file, now, hours=2):
    """Were replies read in the last few hours?"""
    try:
        return dt.timedelta(0) <= now - dt.datetime.fromisoformat(_stamp(state_file).read_text().split()[0]) <= dt.timedelta(hours=hours)
    except (OSError, ValueError, IndexError):
        return False


def address(text):
    return parseaddr(text or "")[1].lower()


def since(state_file, now, least=4):
    """Days to search back: past the last reading, so a pause of a week or more loses no reply."""
    try:
        gap = (now - dt.datetime.fromisoformat(_stamp(state_file).read_text().split()[0])).days + 2
    except (OSError, ValueError, IndexError):
        return 60  # never read here before
    return min(max(least, gap), 60)


def _sender(a):
    """Who to search for. A note to info@ is often answered by a colleague from their own address, so the whole company counts."""
    domain = a.split("@")[-1]
    return a if domain in SHARED_MAIL else domain


def queries(state, days=4):
    """Gmail searches for replies, bounces, and sends whose outcome is unclear."""
    live = [s for s in state.values() if s.get("status") in OPEN and (s.get("item") or {}).get("to")]
    if not live:
        return []
    people = sorted({_sender(a.lower()) for s in live for a in (s["item"]["to"], s.get("reply_to")) if a})
    out = [f"newer_than:{days}d {{{' '.join('from:' + a for a in people[n:n + BATCH])}}}" for n in range(0, len(people), BATCH)]
    failed = ("undeliverable", "undelivered", '"not be delivered"', '"delivery failure"', '"delivery failed"', '"non-delivery"', '"delivery warning"', '"automatically rejected"', '"user unknown"')
    out.append(f"newer_than:{days}d {{from:mailer-daemon from:postmaster {' '.join('subject:' + x for x in failed)}}}")
    # An answer from another company's address, such as the parent's, still quotes our email.
    out.append(f'newer_than:{days}d -from:me "This is a business solicitation"')
    unclear = sorted({s["item"]["to"].lower() for s in live if s["status"] in ("check", "sending")})
    return out + [f"in:sent newer_than:{days + 3}d to:{a}" for a in unclear]


def reply_row(sender, body, item, today, earlier=""):
    """The fields to save when a person wrote back. `earlier` is what they had already said about their terms."""
    d = answers.draft_answer(body, item, parseaddr(sender)[1], today, earlier)
    plant = item.get("kind", "").startswith("plant")
    row = {"status": "replied", "reply_to": parseaddr(sender)[1], "later_until": "", "referred": "", **d, "nudged": False, "answered_on": ""}
    if signed := answers.signature(d["said"]):
        row["signed"] = signed
    if plant:
        row.update(answers.facts(d["said"], item.get("to", "")))
        if d_out := answers.out_by(d["said"], today):
            row["out_by"] = str(d_out)
    else:
        if t := answers.stated_terms(d["said"]):
            row["terms"] = t
        if item.get("kind", "").startswith("buyer") and (w := wants.read(d["said"])):
            row["wants"] = w
    if papers := answers.papers(d["said"]):
        row["papers"] = papers
    return row


def _log(s, messages, today):
    """The company's timeline with these messages added: what they wrote and when."""
    new = [{"on": (m.get("date") or "")[:10] or str(today), "said": words[:500]} for m in messages if (words := own_words(m.get("plaintextBody", "")))]
    return {"log": ((s.get("log") or []) + new)[-LOG:]} if new else {}


RATES = re.compile(r"\d+(?:\.\d+)?\s?%")


def _new_terms(old, new):
    """(old and new statements together, the latest first; what changed, if they now name another rate)."""
    lines = list(dict.fromkeys([*new.splitlines(), *old.splitlines()]))
    before, now = ({x.replace(" ", "") for x in RATES.findall(t)} for t in (old, new))
    changed = f"they now say {', '.join(sorted(now - before))}, and before it was {', '.join(sorted(before))}" if before and now - before else ""
    return "\n".join(lines)[:1200], changed


def _without_ours(text, item):
    """Cut our own email from under their answer, for mail programs that quote it with no mark at all."""
    ours = [x for x in (item.get("body") or "").split("\n\n") if len(x) > 40]
    if not ours:
        return text
    start = re.search(r"\s+".join(map(re.escape, ours[0].split()[:8])), text)
    before = re.sub(r"\s*Hello,?\s*$", "", text[:start.start()]) if start else ""
    # Nothing of theirs above it: they wrote under or between our lines.
    return before if own_words(before).strip(" >\n\t") else text


def _row_for(thread, inbound, state):
    """The company a thread belongs to: by Gmail thread, else by exact sender, else by the address named in a bounce."""
    rows = [(k, s) for k, s in state.items() if s.get("status") in OPEN and s.get("item")]
    for k, s in rows:
        if s.get("thread") and s["thread"] == thread.get("id"):
            return k
    failed = {id(m): sort_reply(m.get("sender", ""), m.get("subject", ""), m.get("plaintextBody", "")) in ("bounced", "delayed") for m in inbound}
    for m in inbound:
        who, text = address(m.get("sender")), (m.get("subject", "") + " " + m.get("plaintextBody", "")).lower()
        for k, s in sorted(rows, key=lambda r: r[1].get("sent_on") or "", reverse=True):
            to = s["item"].get("to", "").lower()
            if to and (who in (to, (s.get("reply_to") or "").lower()) or (failed[id(m)] and re.search(rf"(?<![\w.+-]){re.escape(to)}(?![\w-])", text))):
                return k
    # A colleague who answered in a new conversation: our subject, from the same company, or quoting us if only one company got that subject.
    bare = lambda t: re.sub(r"^(?:(?:re|fwd?|aw)\s*:\s*)+", "", t or "", flags=re.I).strip().lower()
    for m in inbound:
        who, title = address(m.get("sender")), bare(m.get("subject"))
        same = [(k, s["item"]) for k, s in rows if title and bare(s["item"].get("subject")) == title]
        if failed[id(m)]:
            continue
        near = [k for k, i in same if _sender(who) == _sender(i.get("to", "").lower())]
        if near:
            return near[0]
        if len(same) == 1 and "business solicitation" in m.get("plaintextBody", ""):
            return same[0][0]
    return None


def _sent_after_all(thread, state):
    """A send with an unclear outcome that is in the Sent folder after all."""
    for m in thread.get("messages", []):
        if "SENT" not in m.get("labelIds", []):
            continue
        to = {address(x) for x in m.get("toRecipients", [])}
        for k, s in state.items():
            if s.get("status") in ("check", "sending") and s.get("item", {}).get("to", "").lower() in to and m.get("subject", "").removeprefix("Re: ") == s["item"].get("subject", "").removeprefix("Re: "):
                return k
    return None


def _automatic(key, kinds):
    """Read as automatic by its words alone, so worth a glance: a person's answer filed here would be lost."""
    for _, m in kinds:
        words = own_words(m.get("plaintextBody", ""))
        if LEFT.search(words):
            return [f"{key}: that person has left. If this names who handles it now, tell the person, who can write to them: \"{words[:300]}\""]
        if CHALLENGE.search(words):
            return [f"{key}: their spam filter wants a click before it delivers our email. Leave it to the person, and look for another published address: \"{words[:200]}\""]
    return [f"{key}: read as automatic: \"{own_words(m.get('plaintextBody', ''))[:200]}\". If a person wrote it, run draft-answer"
            for k, m in kinds if k in ("away", "auto") and not re.search(r"auto|out of (?:the )?office", m.get("subject", ""), re.I)]


def changes(threads, state, today):
    """({state id: fields to merge}, [things to look at])."""
    out, look, mail, facts_for = {}, [], {}, {}
    threads = [{**t, "messages": [{**m, **{f: tidy(m[f]) for f in ("subject", "plaintextBody") if m.get(f)}} for m in t.get("messages", [])]} for t in threads]
    for t in {t["id"]: t for t in threads}.values():
        if key := _sent_after_all(t, state):
            out[key] = {"status": "sent", "thread": t["id"]}
        inbound = [m for m in t.get("messages", []) if "SENT" not in m.get("labelIds", []) and "DRAFT" not in m.get("labelIds", [])]
        key = _row_for(t, inbound, state) or key
        if key and state[key]["item"].get("kind") == "follow_up" and state.get(state[key]["item"].get("parent"), {}).get("status") in OPEN:
            key = state[key]["item"]["parent"]  # an answer to the follow-up is an answer to the first email
        if not key and t["id"] not in {s.get("thread") for s in state.values()}:
            look += [f"no company matched: {address(m.get('sender'))} wrote \"{own_words(m.get('plaintextBody', ''))[:200]}\". It quotes our email, so find the row and record it"
                     for m in inbound if "business solicitation" in m.get("plaintextBody", "")]
        if key:
            mail.setdefault(key, []).extend((m, t["id"]) for m in inbound if m["id"] not in state[key].get("seen", []))
    for key, found in mail.items():
        if not found:
            continue
        s, item = state[key], state[key]["item"]
        found.sort(key=lambda x: x[0].get("date") or "")
        new, thread = [{**m, "plaintextBody": _without_ours(m.get("plaintextBody", ""), item)} for m, _ in found], found[-1][1]
        seen = {"seen": (s.get("seen", []) + [m["id"] for m in new])[-SEEN:]}
        done = {**seen, "moved_on": str(today)}
        kinds = [(sort_reply(m.get("sender", ""), m.get("subject", ""), m.get("plaintextBody", "")), m) for m in new]
        if s["status"] in ("agreed", "won") or item.get("kind", "").startswith("introduction"):
            # Someone we're dealing with turned down one thing. That isn't a request to stop writing.
            kinds = [("person" if k == "no" and mild(m.get("plaintextBody", "")) else k, m) for k, m in kinds]
        names = [k for k, _ in kinds]
        people = [m for k, m in kinds if k == "person"]
        if "no" in names:
            no = kinds[names.index("no")][1]
            said = own_words(no.get("plaintextBody", ""))[:500]
            out[key] = {"status": "opted_out", "said": said, "reply_to": address(no.get("sender")), **_log(s, [m for k, m in kinds if k == "no"], today), **done}
            look.append(f"{key}: closed for good because they wrote \"{said[:200]}\". If that isn't a no, don't save it")
            continue
        for m in people:
            for a in m.get("attachments", []) or []:
                look.append(f"{key}: attached {a.get('filename') or a.get('name') or 'a file'} in message {m['id']}. Download it and run read-list")
        if people:
            body = "\n\n".join(own_words(m.get("plaintextBody", "")) for m in people)
            row = reply_row(people[-1].get("sender", ""), body, item, today, "\n".join([s.get("terms") or "", *(x.get("said", "") for x in s.get("log") or [])]))
            done.update(_log(s, people, today))
            if row.get("terms") and s.get("terms"):
                row["terms"], changed = _new_terms(s["terms"], row["terms"])
                if changed:
                    look.append(f"{key}: the fee terms changed: {changed}. Settle this in writing before the next introduction")
            if not s.get("replied_on"):  # the first answer, for the buyers' answer times
                done["replied_on"] = (people[0].get("date") or "")[:10] if day((people[0].get("date") or "")[:10]) else str(today)
            if row.get("buyer_choices"):  # what they said earlier about the other buyers still holds
                row["buyer_choices"] = {**(s.get("buyer_choices") or {}), **row["buyer_choices"]}
            if key.startswith("names-") and item.get("parent") in state:
                # Introductions read the equipment and contact from the seller's first row, so they belong there.
                parent = state[item["parent"]]
                if row.get("out_by"):  # the latest date they give is the one that counts
                    facts_for.setdefault(item["parent"], {})["out_by"] = row.pop("out_by")
                for f in ("equipment", "contact"):
                    if new_facts := row.pop(f, ""):
                        if not parent.get(f):
                            facts_for.setdefault(item["parent"], {})[f] = new_facts
                        elif new_facts != parent[f]:
                            look.append(f"{key}: sent another {'equipment list' if f == 'equipment' else 'contact'}: {new_facts!r}. Compare it with the one on {item['parent']} and update that row if it is newer")
            if s["status"] in ("agreed", "won"):
                # Already agreed: keep that, show what they wrote, and fill in only what is still missing.
                row = {"said": row["said"], **{f: row[f] for f in ("equipment", "contact") if row.get(f) and not s.get(f)}, **{f: row[f] for f in ("outcome", "outcome_words", "buyer_choices", "wants", "papers", "terms", "out_by") if row.get(f)}}
                look.append(f"{key}: wrote again after agreeing. Read it")
            elif not row["answer"]:
                look.append(f"{key}: no prepared answer. {row['note'] or 'Nothing prepared fits.'} To write one, run write-answer {key}")
            if (who := address(people[-1].get("sender"))) != item.get("to", "").lower() and who.split("@")[-1] != item.get("to", "").lower().split("@")[-1]:
                look.append(f"{key}: the answer came from another company's address, {who}")
            out[key] = {**row, **done, **({"thread": thread} if not s.get("thread") else {})}
            continue
        # Finder desk's own Gmail check marks a row "replied" for any mail at all. Without their words saved, that isn't settled yet.
        waiting = s["status"] in ("sent", "check", "sending") or (s["status"] == "replied" and not s.get("said") and not s.get("answered_on"))
        back_to_sent = {"status": "sent", "thread": s.get("thread") or thread} if waiting and s["status"] != "sent" else {}
        if "bounced" in names and waiting:
            m = kinds[names.index("bounced")][1]
            out[key] = {"status": "bounced", "bounce": bounce_kind(m.get("subject", "") + "\n" + m.get("plaintextBody", "")), **done}
        elif "bounced" in names:
            out[key] = seen
            look.append(f"{key}: our answer to {s.get('reply_to') or item.get('to')} came back undelivered. Find another address")
        elif "away" in names:
            look += _automatic(key, kinds)
            back = back_on(kinds[names.index("away")][1].get("plaintextBody", ""), today)
            out[key] = {**seen, **({"away_until": str(back)} if back else {}), **back_to_sent}
        elif "auto" in names:  # a help desk's acknowledgement: remember it was read, change nothing else
            look += _automatic(key, kinds)
            out[key] = {**seen, **back_to_sent}
    for key, found in facts_for.items():
        out[key] = {**found, **out.get(key, {})}  # what they wrote on that thread itself comes first
    return out, look
