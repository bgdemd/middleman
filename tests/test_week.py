"""Three weeks of the whole system against a pretend Gmail, hour by hour, with the real data files."""
import datetime as dt
from pathlib import Path
from zoneinfo import ZoneInfo

from dealflow import answers, inbox
from dealflow.data import load
from dealflow.lanes import load_lanes
from dealflow.outbox import day_off, outbox
from dealflow.queue import build

ROOT = Path(__file__).resolve().parents[1]
NY = ZoneInfo("America/New_York")
ME, AUTO = {"name": "Pat Example", "address": "1 Main St, Town, MA 01000"}, {"on": True, "adult": True}


def test_three_weeks():
    plants, payers, _ = load(ROOT / "data")
    lanes = load_lanes(ROOT / "data" / "lanes")[0]
    state, box, n, sent = {}, {}, 0, []
    day = dt.date(2027, 1, 4)
    for _ in range(21):
        for hour in range(8, 21):
            now = dt.datetime.combine(day, dt.time(hour), NY)
            # Replies first, as the README says
            found, _look = inbox.changes(list(box.values()), state, day)
            for k, v in found.items():
                state[k] = {**state[k], **v}
            for k, v in answers.nudges(state, day).items():
                state[k] = {**state[k], **v}
            items = build(plants, payers, state, [], day, lanes)[0]
            for m in outbox(items, state, ME, AUTO, [], day, now)[0]:
                n += 1
                if m["id"].startswith("followup-"):  # only a company that stayed quiet gets one
                    parent = state[m["id"].removeprefix("followup-")]
                    assert parent["status"] == "sent" and not parent.get("said")
                assert m["id"] not in state and "{{" not in m["body"]
                sent.append((day, m["to"], m["id"]))
                thread = m["thread"] or f"t{n}"
                state[m["id"]] = {**m["claim"], "status": "sent", "thread": thread}
                mails = box.setdefault(thread, {"id": thread, "messages": []})["messages"]
                stamp = now.isoformat()
                mails.append({"id": f"s{n}", "labelIds": ["SENT"], "sender": "me@x.com", "toRecipients": [m["to"]], "subject": m["subject"], "plaintextBody": m["body"], "date": stamp})
                say = {0: "No thanks.", 1: "Yes, happy to talk. How do you get paid?", 2: "I am out of the office until January 20.", 3: None}.get(n % 9)
                if say and n % 9 == 1 and not m["id"].startswith(("plant", "followup-plant")):
                    say = "Yes, we pay finders 10% within 30 days of the sale."
                if n % 40 == 5:
                    mails.append({"id": f"r{n}", "labelIds": ["INBOX"], "sender": "Mail <mailer-daemon@googlemail.com>", "subject": "Failed", "plaintextBody": "Address not found " + m["to"], "date": stamp})
                elif say:
                    mails.append({"id": f"r{n}", "labelIds": ["INBOX"], "sender": m["to"], "subject": "Re: " + m["subject"], "plaintextBody": say, "date": stamp})
        day += dt.timedelta(days=1)

    assert len(sent) > 40
    assert not any(day_off(d) or d.weekday() > 4 for d, _, _ in sent)
    per_day = [sum(d == x for d, _, _ in sent) for x in sorted({d for d, _, _ in sent})]
    assert max(per_day[:3]) <= 10 and max(per_day) <= 25
    by = {}
    for d, to, i in sent:
        by.setdefault(to, []).append((d, i))
    for to, mails in by.items():
        assert len(mails) <= 2, (to, mails)
        if len(mails) == 2:
            assert mails[1][1].startswith("followup-") and (mails[1][0] - mails[0][0]).days >= 7
    answered = [k for k, s in state.items() if s["status"] == "replied"]
    assert answered and all(state[k]["answer"] if k.startswith("plant") else "10%" in state[k]["terms"] for k in answered)
    assert not any(s["item"]["kind"].startswith("introduction") for s in state.values())
    assert {'sent', 'replied', 'opted_out', 'bounced'} == {s['status'] for s in state.values()}
