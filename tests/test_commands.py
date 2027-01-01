"""Every command once, from the command line down, on a copy of the live data. No network and no email."""
import datetime as dt
import io
import json
import shutil
import socket
import sys
import urllib.error
from pathlib import Path

import pytest

from dealflow import __main__ as cli, gdelt, reader, spam, warnlists

LIVE = Path(__file__).resolve().parent.parent / "data"
DAY = "2027-01-05"


@pytest.fixture
def go(tmp_path, monkeypatch, capsys):
    shutil.copytree(LIVE, tmp_path / "data")
    (tmp_path / "data" / "state.json").write_text("{}")
    monkeypatch.setattr(cli, "ROOT", tmp_path)

    def no_network(*a, **k):
        raise AssertionError("a test tried to use the network")
    monkeypatch.setattr(socket.socket, "connect", no_network)
    monkeypatch.setattr(reader, "_call", lambda tool, arguments, timeout: "Title: Nothing here\nURL: https://example.com/\nplain words")

    def no_file(moment):
        raise urllib.error.HTTPError("https://example.com/", 404, "not found", None, None)
    monkeypatch.setattr(gdelt.find, "__defaults__", ((), no_file))

    def command(*args, stdin=""):
        monkeypatch.setattr(sys, "argv", ["dealflow", *map(str, args)])
        monkeypatch.setattr(sys, "stdin", io.StringIO(stdin))
        code = cli.main()
        return code, capsys.readouterr().out
    command.dir = tmp_path
    return command


def test_the_daily_steps_in_order(go):
    export, settings = go.dir / "export", go.dir / "settings"
    export.write_text("")
    settings.write_text("\n".join(json.dumps({"id": i, "version": 1, "data": d}) for i, d in (("auto", {"on": False}), ("me", {"name": "Pat Example"}))))
    assert go("import-state", "--empty") == (0, f"0 saved to {go.dir / 'data' / 'state.json'}\n")
    code, out = go("run", "--today", DAY)
    assert code == 0 and "0 data problems" in out
    writes = json.loads(go("sync", "--empty")[1])
    assert writes["files"] and not writes["deletes"]
    name = Path(writes["files"][0]["file_path"]).stem
    export.write_text(json.dumps({"id": name, "version": 7, "data": {"kind": "old"}}) + "\n" + json.dumps({"id": "gone", "version": 3, "data": {}}))
    writes = json.loads(go("sync", export)[1])
    assert [f["ifVersion"] for f in writes["files"] if "ifVersion" in f] == [7] and writes["deletes"] == [{"op": "delete", "path": "queue/gone", "ifVersion": 3}]
    code, out = go("outbox", settings, "--today", DAY, "--whole-day")
    assert code == 0 and "\n0 to send" in "\n" + out
    assert go("turn", settings)[1].startswith("OFF")
    assert "Nothing has been sent" in go("inbox")[1]
    assert go("inbox", "--none")[0] == 0 and go("nudge") == (0, "[]\n") and go("report")[0] == 0


def test_a_missing_or_broken_export_stops_the_run(go):
    bad = go.dir / "bad"
    bad.write_text("not json")
    for args in (("import-state",), ("import-state", bad), ("sync", bad), ("run", "--state", go.dir / "none.json"), ("report", "--state", go.dir / "none.json")):
        with pytest.raises(SystemExit) as stop:
            go(*args)
        assert isinstance(stop.value.code, str), args


@pytest.mark.parametrize("args", [
    ("read", "https://example.com/"), ("search", "press brake"), ("auctions", "--limit", 2), ("leads", "--today", DAY), ("leads", "--list"),
    ("inboxes", "--limit", 2), ("listings", "--today", DAY), ("contacts", "--limit", 2), ("coverage",), ("terms",)])
def test_commands_that_look_things_up(go, args):
    code, out = go(*args)
    assert code in (0, 1) and out


def test_a_page_that_fails_is_reported_not_raised(go, monkeypatch):
    def down(*a):
        raise ValueError("rate limit")
    monkeypatch.setattr(reader, "_call", down)
    assert "NOT READ: rate limit" in go("read", "https://example.com/")[1]
    with pytest.raises(SystemExit):
        go("search", "x")
    late = "--today", "2028-03-01"  # long after every remembered check, so there is always something to look up
    for args in (("auctions", "--limit", 2, *late), ("leads", *late), ("inboxes", "--limit", 2, *late), ("listings", *late), ("contacts", "--limit", 2, *late), ("terms",)):
        code, out = go(*args)
        assert code == 1 and "rate limit" in out, args


def test_the_state_lists(go, monkeypatch):
    seen = []
    monkeypatch.setattr(warnlists, "new_rows", lambda code, folder: ([{"Company": "Acme"}] * 3, "file", ["k"]))
    monkeypatch.setattr(warnlists, "remember", lambda *a: seen.append(a))
    assert "nothing marked as seen" in go("warn", "WI", "--limit", 2)[1] and not seen
    assert go("warn", "WI")[0] == 0 and seen


def test_replies_and_papers(go):
    ask = lambda cmd, **m: go(cmd, stdin=json.dumps(m))[1]
    back = dt.date.today() + dt.timedelta(days=20)
    assert ask("sort-reply", sender="a@b.com", subject="Re: x", body="Please remove me").strip() == "no"
    assert ask("sort-reply", sender="a@b.com", subject="Out of office", body=f"I am out of the office until {back:%B} {back.day}.").strip() == f"away {back}"
    item = {"kind": "plant_email", "title": "Acme", "to": "info@acme.com", "subject": "Presses", "body": "Hello"}
    assert isinstance(json.loads(ask("draft-answer", sender="a@acme.com", body="What do you charge?", item=item)), dict)
    assert go("fee", 1000)[1].startswith("$")
    assert "5% of the price" in go("agreement", "Pat Example", "Acme", "--rate", "5% of the price")[1]
    with pytest.raises(SystemExit):
        go("agreement", "Pat Example", "Nobody at all")
    assert "1,234.50" in go("invoice", "1", "Pat Example", "Acme", "Two presses", 1234.5, "5%", "--pdf", go.dir / "i.pdf")[1]
    assert (go.dir / "i.pdf").read_bytes().startswith(b"%PDF")


def test_an_equipment_list_and_the_spam_score(go, monkeypatch):
    sheet = go.dir / "list.csv"
    sheet.write_text("Item,Year\nHaas VF-2 mill,2015\n")
    assert "Haas VF-2" in go("read-list", sheet)[1]
    go("run", "--today", DAY)
    monkeypatch.setattr(spam, "check", lambda items: [(i["id"], 9.0, ["BAD"]) for i in items][:1])
    code, out = go("spam")
    assert code == 1 and "FIX" in out
