"""Three weeks of the whole system against a pretend Gmail, hour by hour, with the real data files."""
import datetime as dt
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from dealflow import answers, inbox
from dealflow.data import load
from dealflow.lanes import load_lanes
from dealflow.outbox import day_off, outbox
from dealflow.queue import build

ROOT = Path(__file__).resolve().parents[1]
NY = ZoneInfo("America/New_York")
ME, AUTO = {"name": "Pat Example", "address": "1 Main St, Town, MA 01000"}, {"on": True, "adult": True}


@pytest.mark.parametrize("agrees", [False, True])
def test_three_weeks(agrees):
    plants, payers, _ = load(ROOT / "data")
    lanes = load_lanes(ROOT / "data" / "lanes")[0]
    state, box, n, sent, turn = {}, {}, 0, [], {}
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
            if agrees:  # the person presses "Seller said yes" and "Terms confirmed in writing"
                for k, v in state.items():
                    if v["status"] == "replied" and k.startswith(("plant-", "terms-")):
                        state[k] = {**v, "status": "agreed", "equipment": "- 2 presses, 2015", "contact": "Jo Lee, jo@x.com"}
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
                turn[m["id"].split("-")[0]] = k = turn.get(m["id"].split("-")[0], 0) + 1  # counted per kind, so new rows can't leave one kind without a yes
                say = {0: "No thanks.", 1: "Yes, happy to talk. How do you get paid?", 2: "I am out of the office until January 20.", 3: None}.get(k % 9)
                if say and k % 9 == 1 and not m["id"].startswith(("plant", "followup-plant")):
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
    assert not any(s["item"]["kind"].startswith("introduction") for s in state.values()), "only the person sends introductions"
    if agrees:
        asked = [i for i in items if i["id"].startswith("names-")]
        assert asked and not any(k.startswith("names-") for k in state), "the person names the buyers"
        state.update({i["id"]: {"status": "agreed", "sent_on": str(day), "item": i} for i in asked})
        items = build(plants, payers, state, [], day, lanes)[0]
        ready = [i for i in items if i["kind"].startswith("introduction")]
        assert ready and all("2 presses" in i["body"] or "register" in (i["body"] + " ".join(i["why"])).lower() for i in ready)
        return
    answered = [k for k, s in state.items() if s["status"] == "replied"]
    assert answered and all(state[k]["answer"] if k.startswith("plant") else "10%" in state[k]["terms"] for k in answered)
    assert {'sent', 'replied', 'opted_out', 'bounced'} == {s['status'] for s in state.values()}


def test_a_plant_closed_long_ago_is_held(tmp_path):
    import json, subprocess, sys
    root = Path(__file__).resolve().parent.parent
    (tmp_path / "s.json").write_text("{}")
    held = []
    for day in ("2026-12-30", "2027-04-20"):
        subprocess.run([sys.executable, "-m", "dealflow", "run", "--state", str(tmp_path / "s.json"), "--out", str(tmp_path / "o"), "--today", day], cwd=root, check=True, capture_output=True)
        board = json.loads((tmp_path / "o" / "board.json").read_text())
        held.append(sum("four months ago" in h["reason"] for h in board["held"]))
    assert held[1] > held[0] + 5
