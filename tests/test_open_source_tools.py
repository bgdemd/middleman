"""Tests for the pieces built on outside open source tools and data."""
import datetime as dt

import pytest

TODAY = dt.date(2026, 12, 30)


@pytest.mark.parametrize("text, day", [
    ("I am out of the office until 5 January.", dt.date(2027, 1, 5)),
    ("I will be back Monday.", dt.date(2027, 1, 4)),
    ("Out of office through the 8th of January", dt.date(2027, 1, 8)),
    ("I'll be away until 2027-01-06", dt.date(2027, 1, 6)),
    ("I'll return on Monday, January 11th.", dt.date(2027, 1, 11)),
    ("Please call back 800-555-1212 in 2 days", None),
    ("I will be back in the spring.", None),
    ("I will be back in September.", None),
])
def test_away_dates_in_other_wordings(text, day):
    pytest.importorskip("dateparser")
    from dealflow.replies import back_on
    assert back_on(text, TODAY) == day


HEAD = "hash_id,first_inserted_date,notice_date,effective_date,postal_code,company,location,jobs,is_closure,is_superseded\n"


def test_notices_keep_new_factories_and_put_them_first():
    from dealflow.notices import new
    text = HEAD + "\n".join([
        "1,2026-12-29 10:00:00+00:00,2026-12-20,2027-02-20,OH,Acme Holdings,Marion,300,,False",
        "2,2026-12-29 10:00:00+00:00,2026-12-20,2027-02-20,OH,Best Plastics Inc,Akron,80,True,False",
        "3,2026-12-29 10:00:00+00:00,2026-12-20,2027-02-20,CA,Seaside Hotel,Napa,90,True,False",
        "4,2026-11-01 10:00:00+00:00,2026-10-20,2027-01-20,CA,Older Foods,Napa,90,True,False",
        "5,2026-12-29 10:00:00+00:00,2026-12-20,2027-02-20,OH,Replaced Foods,Lima,90,True,True",
        "6,2026-12-29 10:00:00+00:00,2019-12-20,2020-02-20,OH,Long Gone Foods,Lima,90,True,False",
        "7,2026-12-29 10:00:00+00:00,,,PA,No Date Steel,Erie,,,False",
        "8,2026-12-29 10:00:00+00:00,2026-12-20,,OH,Tiny Foods,Lima,5,True,False"])
    rows, skipped, newest = new(text, dt.date(2026, 12, 23), TODAY, 40)
    assert [r["company"] for r in rows] == ["Best Plastics Inc", "No Date Steel", "Acme Holdings"]
    assert skipped == 1 and newest == dt.date(2026, 12, 29)


def test_notices_say_so_when_the_file_changes():
    from dealflow.notices import new
    with pytest.raises(ValueError):
        new("a,b\n1,2\n", TODAY, TODAY)
    with pytest.raises(ValueError):
        new(HEAD, TODAY, TODAY)


def test_a_notice_is_also_known_by_its_trade_name():
    from dealflow.names import known
    from dealflow.notices import also_called
    assert any(known(n, ["Randall Foods"]) for n in also_called("Jobbers Meat Packing Co., (Randall Foods) LLC"))
    assert "StaCyc, LLC" in also_called("LiveWire EV, LLC / StaCyc, LLC")
