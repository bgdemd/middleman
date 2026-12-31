import datetime as dt

from dealflow import inbox
from dealflow.replies import sort_reply

DAY = dt.date(2027, 1, 5)


def row(status="sent", to="info@acme.com", thread="t1", **more):
    return {"status": status, "sent_on": "2027-01-04", "thread": thread, "item": {"id": "p", "kind": "plant_email", "to": to, "subject": "Equipment", "title": "Acme", "companies": ["Acme"], "plants": []}, **more}


def msg(body, sender="Jo <info@acme.com>", mid="m1", labels=("INBOX",), **more):
    return {"id": mid, "sender": sender, "subject": "Re: Equipment", "plaintextBody": body, "labelIds": list(labels), "toRecipients": [], **more}


def go(s, *messages, thread="t1"):
    return inbox.changes([{"id": thread, "messages": list(messages)}], {"p": s}, DAY)


def test_searches_cover_every_open_conversation():
    state = {str(n): row(to=f"info@c{n}.com") for n in range(20)} | {"x": row("check", "a@x.com"), "no": row("opted_out", "n@n.com")}
    q = inbox.queries(state)
    assert all(any(f"from:c{n}.com" in x for x in q) for n in range(20)) and not any("n.com " in x and "from:n.com" in x for x in q)
    assert any("mailer-daemon" in x for x in q) and "in:sent newer_than:7d to:a@x.com" in q and inbox.queries({}) == []


def test_reply_is_answered_once():
    out, look = go(row(), msg("Hi", labels=("SENT",), mid="m0"), msg("Yes, we have two presses. How do you get paid?"))
    got = out["p"]
    assert got["status"] == "replied" and got["reply_to"] == "info@acme.com" and got["answer"] and got["seen"] == ["m1"] and not look
    assert go(row("replied", seen=["m1"]), msg("Yes, we have two presses."))[0] == {}


def test_no_bounce_and_away():
    assert go(row(), msg("No thanks"), msg("Actually maybe", mid="m2"))[0]["p"]["status"] == "opted_out"
    bounce = msg("Address not found: info@acme.com", "Mail Delivery Subsystem <mailer-daemon@googlemail.com>")
    assert sort_reply(bounce["sender"], bounce["subject"], bounce["plaintextBody"]) == "bounced"
    assert go(row(), bounce, thread="other")[0]["p"]["status"] == "bounced"
    assert go(row(to="xinfo@acme.com"), bounce, thread="other")[0] == {}
    away = go(row(), msg("I am out of the office and back on January 12."))[0]["p"]
    assert away["away_until"] == "2027-01-12" and "status" not in away


def test_agreed_stays_agreed_and_gets_the_missing_list():
    out, look = go(row("agreed", equipment="- 1 lathe"), msg("Here is the list:\n- 2 Haas VF-2 mills, 2015\n- 1 press\nJo Lee, jo@acme.com, decides."))
    assert "status" not in out["p"] and "equipment" not in out["p"] and "Haas" in out["p"]["said"] and look


def test_unclear_send_is_settled_from_the_sent_folder():
    sent = msg("Hello", "me@x.com", labels=("SENT",), toRecipients=["info@acme.com"])
    sent["subject"] = "Equipment"
    assert go(row("check", thread=""), sent, thread="t9")[0] == {"p": {"status": "sent", "thread": "t9"}}
    assert go(row("check", thread=""), sent | {"subject": "Lunch"}, thread="t9")[0] == {}


def test_other_threads_and_strangers():
    assert go(row(), msg("Hello", "a@stranger.com"), thread="zz")[0] == {}
    out, look = go(row(), msg("Yes, interested", "Sam <sam@broker.com>", attachments=[{"filename": "list.xlsx"}]))
    assert out["p"]["reply_to"] == "sam@broker.com" and len(look) >= 2


def test_two_threads_from_one_company_are_read_once():
    s, threads = row(), [{"id": "t2", "messages": [msg("How do you get paid?", mid="m9", date="2027-01-05T10:00:00Z")]}, {"id": "t1", "messages": [msg("Yes, we have presses.", mid="m1", date="2027-01-04T10:00:00Z")]}]
    got = inbox.changes(threads, {"p": s}, DAY)[0]["p"]
    assert got["said"].index("presses") < got["said"].index("paid") and got["seen"] == ["m1", "m9"]
    assert inbox.changes(threads, {"p": s | got}, DAY)[0] == {}


def test_replies_must_be_read_before_follow_ups(tmp_path):
    f, now = tmp_path / "state.json", dt.datetime(2027, 1, 5, 12)
    assert not inbox.fresh(f, now)
    inbox.mark(f, now)
    assert inbox.fresh(f, now + dt.timedelta(hours=1)) and not inbox.fresh(f, now + dt.timedelta(hours=3))


def test_turn_never_skips_a_step(tmp_path, capsys):
    import json
    import os
    from argparse import Namespace
    from dealflow import __main__ as cli
    settings, state = tmp_path / "s.jsonl", tmp_path / "state.json"
    rows = lambda on: settings.write_text("\n".join(json.dumps({"id": i, "version": 1, "data": d}) for i, d in (("auto", {"on": on}), ("me", {"name": "Pat Example", "address": "1 Main St, Town, MA 01000"}))))
    ask = lambda: (cli.turn(Namespace(settings=settings, state=state, out=tmp_path / "out", today=dt.date(2027, 1, 5))), capsys.readouterr().out)[1]
    rows(False)
    assert ask().startswith("OFF")
    rows(True)
    assert "import-state" in ask()
    state.write_text("{}")
    assert "Gmail searches" in ask()
    now = dt.datetime.now()
    inbox.mark(state, now, True)
    os.utime(state, (now.timestamp() - 60,) * 2)
    assert "apply the changes" in ask()
    inbox.mark(state, now)
    assert "to send" in ask()


def test_help_desk_replies_are_not_answers():
    for body in ("This inbox is not monitored. Do not reply.", "Thanks. Your ticket #123 has been created.", "We received your message and will respond within 2 business days."):
        assert sort_reply("info@acme.com", "Re: Equipment", body) == "auto", body
        assert go(row(), msg(body))[0] == {"p": {"seen": ["m1"]}}
    for body in ("Thank you for contacting us. We would like to sell two presses.", "We received your message. Are you a buyer? We will respond within 2 days"):
        assert sort_reply("info@acme.com", "Re: Equipment", body) == "person", body


def test_common_questions_have_an_answer():
    def topics(body, kind="plant_email"):
        s = row()
        s["item"]["kind"] = kind
        got = go(s, msg(body))[0]["p"]
        return got["topics"], got["answer"]
    assert topics("Is this a scam?")[0] == ["who"] and "independent finder" in topics("Who are you?")[1]
    assert topics("Can you come see it next week?")[0] == ["visit"] and topics("What companies do you work with?")[0] == ["buyers"]
    assert "yes" in topics("We would like to sell two presses.")[0]
    for body, kind in (("The equipment is moving to our Ohio plant.", "plant_email"), ("I forwarded this to our plant manager.", "plant_email"), ("We don't pay finder's fees.", "buyer_terms")):
        assert "could you send me" not in topics(body, kind)[1] and topics(body, kind)[1]
    assert topics("We would want $200k for the lot, can you do that?")[1] == ""


def test_a_mark_from_the_page_is_corrected():
    ack = msg("Your ticket #123 has been created.")
    assert go(row("replied"), ack)[0]["p"]["status"] == "sent"
    assert "status" not in go(row("replied", said="Yes, two presses"), ack)[0]["p"] and "status" not in go(row(), ack)[0]["p"]
    assert go(row("replied"), msg("Address not found: info@acme.com", "mailer-daemon@googlemail.com"))[0]["p"]["status"] == "bounced"


def test_every_way_of_opting_out_is_final():
    for body in ("STOP", "Stop please", "Opt out", "Please opt me out", "take my name off this list", "Never contact us again.", "Please delete my email address", "Remove", "This is spam. Do not email us."):
        assert go(row(), msg(body))[0]["p"]["status"] == "opted_out", body
    for body in ("No.", "We stop production in March, would buyers come before then?", "Yes. The end date is June 1.", "We can send you the list."):
        assert go(row(), msg(body))[0]["p"]["status"] == "replied", body


def test_only_their_own_words_are_read():
    ours = "Hello,\n\nCould you pass this to whoever is handling equipment at your Troy facility?\n\nWe can call. Reply no thanks if not interested.\n\nPat"
    s = row()
    s["item"]["body"] = ours
    for tail in ("**From:** Pat <p@x.com>\n**Sent:** Monday\n\n" + ours, ours, "Jo Lee\nThis email is confidential. If you are not the intended recipient, delete it and do not contact us.",
                 "Jo Lee\nTo unsubscribe from our newsletter, click here."):
        got = go(s, msg("Yes, we have two presses.\n\n" + tail))[0]["p"]
        assert got["status"] == "replied" and "call" not in got["topics"] and "Could you pass" not in got["said"], tail
    assert go(s, msg("Please unsubscribe us.\n\n" + ours))[0]["p"]["status"] == "opted_out"
    assert go(s, msg("This email is spam, do not contact us."))[0]["p"]["status"] == "opted_out"


def test_a_no_with_an_opening_goes_to_the_person():
    for body in ("We're not interested in an auction, but would sell directly.", "Not interested right now, try Bob at bob@acme.com", "I have no interest in this. Who are you?"):
        assert sort_reply("info@acme.com", "Re: Equipment", body) == "person", body
    for body in ("We are not interested.", "No thanks, but good luck.", "We are not interested, but thanks for asking.", "Not interested, but thanks. Please do not email us.", "We'll pass."):
        assert sort_reply("info@acme.com", "Re: Equipment", body) == "no", body


def test_the_hourly_commands_work_together(tmp_path):
    """The same commands the live run types: turn, inbox, import-state, turn."""
    import json
    import subprocess
    import sys
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    state, out, export = tmp_path / "state.json", tmp_path / "out", tmp_path / "export.jsonl"
    line = lambda i, d: json.dumps({"id": i, "version": 1, "data": d})

    def run(*args):
        r = subprocess.run([sys.executable, "-m", "dealflow", *map(str, args)], cwd=root, capture_output=True, text=True)
        assert "Traceback" not in r.stderr, r.stderr
        return r.stdout + r.stderr

    settings = tmp_path / "settings.jsonl"
    settings.write_text(line("auto", {"on": True, "adult": False}) + "\n" + line("me", {"name": "Pat Example", "address": "1 Main St, Town, MA 01000"}))
    turn = lambda: run("turn", settings, "--state", state, "--out", out, "--today", "2027-01-05")
    assert "import-state" in turn()
    rows = {"plant-a": row(), "plant-b": row(to="info@beta.com", thread="t2")}
    rows["plant-b"]["item"]["companies"] = ["Beta"]
    export.write_text("\n".join(line(k, v) for k, v in rows.items()))
    run("import-state", export, "--state", state)
    assert "from:acme.com" in turn()
    mail = tmp_path / "t1.json"
    mail.write_text(json.dumps({"id": "t1", "messages": [msg("Yes, we have two presses.")]}))
    printed = run("inbox", mail, "--state", state)
    merges = json.loads(printed[:printed.rindex("]") + 1])
    assert [m["path"] for m in merges] == ["state/plant-a"]
    assert "apply the changes" in turn()
    rows["plant-a"].update(merges[0]["data"])
    export.write_text("\n".join(line(k, v) for k, v in rows.items()))
    run("import-state", export, "--state", state)
    last = turn()
    assert "to send" in last and "info@acme.com" not in last


def test_a_short_name_in_brackets_counts_as_the_company():
    from dealflow.contacts import own_domain
    assert own_domain("www.iacgroup.com", "International Automotive Components (IAC)")
    assert own_domain("ppg.com", "Ozark Materials (PPG)")
    assert not own_domain("cngfuel.com", "Charter Next Generation (CNG)")
    assert not own_domain("clinton.com", "Jabil (Clinton plant)")


def test_a_colleague_or_the_parent_company_can_answer(tmp_path):
    """Whoever info@ passes it to answers from their own address."""
    state = {"p": row(to="info@acme.com"), "g": row(to="acme.shop@gmail.com")}
    q = inbox.queries(state)
    assert "from:acme.com" in q[0] and "from:acme.shop@gmail.com" in q[0] and any("business solicitation" in x for x in q)
    s = row(to="info@acme.com")
    s["item"]["subject"] = "Equipment at your Troy, OH facility"
    note = lambda who, body: {**msg(body), "sender": who, "subject": "RE: Equipment at your Troy, OH facility"}
    assert go(s, note("Bo <bo@acme.com>", "Yes, we have two presses."), thread="new")[0]["p"]["reply_to"] == "bo@acme.com"
    assert go(s, note("bo@acme.com", "Please remove us from your list."), thread="new")[0]["p"]["status"] == "opted_out"
    assert go(s, note("cy@parent.com", "Yes, call Cy.\n\n> This is a business solicitation."), thread="new")[0]["p"]["status"] == "replied"
    assert go(s, note("cy@other.com", "Buy our ads"), thread="new")[0] == {}
    file, now = tmp_path / "s.json", dt.datetime(2027, 1, 20, 9)
    assert inbox.since(file, now) == 60
    inbox.mark(file, now - dt.timedelta(days=10))
    assert inbox.since(file, now) == 12
    inbox.mark(file, now)
    assert inbox.since(file, now) == 4
