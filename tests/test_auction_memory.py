"""A sale page that was opened and found harmless isn't brought up again every week."""
import argparse
import datetime as dt
import json

from dealflow import __main__ as main, auctions


def test_a_harmless_page_is_remembered_but_not_forever(tmp_path, monkeypatch, capsys):
    (tmp_path / "data").mkdir()
    monkeypatch.setattr(main, "ROOT", tmp_path)
    monkeypatch.setattr(main, "load", lambda _: ([{"id": "acme", "email": "a@acme.com", "employees": 5}], [], []))
    pages = [("Old sale", "https://a.com/2019")]
    monkeypatch.setattr(auctions, "check", lambda plants: ({p["id"]: list(pages) for p in plants if pages}, {}))
    day = dt.date(2027, 1, 4)
    go = lambda days, *looked: main.auction_check(argparse.Namespace(today=day + dt.timedelta(days), limit=25, looked=list(looked)))
    assert go(0) == 1
    assert go(0, "acme") == 0
    assert go(8) == 0 and "LOOK" not in capsys.readouterr().out.split("\n")[-2]
    pages.append(("New sale", "https://b.com/2027"))
    assert go(16) == 1 and "https://a.com/2019" not in capsys.readouterr().out
    pages.pop()
    assert go(60) == 1  # lists change, so an old page is asked about again
    assert json.loads((tmp_path / "data" / "auction_cleared.json").read_text())["acme"]


def test_a_factory_nobody_checked_is_not_emailed():
    import datetime as dt
    from dealflow.auctions import unchecked
    item = lambda i, kind="plant_email", plants=("a",): {"id": i, "kind": kind, "plants": list(plants)}
    day, log = dt.date(2027, 1, 20), {"a": "2027-01-15", "b": "2027-01-01"}
    items = [item("fresh"), item("old", plants=("a", "b")), item("never", plants=("c",)), item("buyer", "buyer_terms", ("c",)), item("later", "follow_up", ("c",))]
    assert unchecked(items, log, day) == {"old", "never", "later"}
