import datetime as dt

from dealflow import statepages

PAGE = """SM Sealy Mattress Manufacturing Company
State filing Filed Oct 23, 2026/ Trinity, NC/ Plant closing/ effective Dec 31, 2026 / State record
114 employees affected
GT The Goodyear Tire and Rubber Company
State filing Filed Oct 5, 2026/ Akron, OH/ Plant closing / State record
51 employees affected
JR James River Management Company, Inc.
State filing Filed Oct 5, 2026/ Richmond, NC/ Mass layoff/ effective Nov 30, 2026 / State record
80 employees affected
NM Northside Medical Center
State filing Filed Oct 5, 2026/ Cary, NC/ Plant closing / State record
300 employees affected
F FTGU, LLC
State filing Filed Oct 19, 2026/ Conover, NC/ Plant closing/ effective Dec 16, 2026 / State record
93 employees affected
AO Acme Old Works
State filing Filed Jan 5, 2026/ Cary, NC/ Plant closing / State record
90 employees affected
"""
DAY = dt.date(2026, 12, 31)


def test_only_new_factory_closings_come_through():
    on_file = [{"company": "Powered by FTGU, LLC (Our Home)", "city": "Conover", "state": "NC", "employees": 93}]
    new, failed = statepages.find(DAY, set(), {}, on_file, lambda u: PAGE, ["NC"])
    assert [t for t, _ in new] == ["Sealy Mattress Manufacturing Company, Trinity, NC: plant closing, 114 jobs, 2026-12-31", "The Goodyear Tire and Rubber Company, Akron, OH: plant closing, 51 jobs"] and not failed
    assert not statepages.find(DAY, {"Goodyear Tire and Rubber"}, {u: 1 for _, u in new}, on_file, lambda u: PAGE, ["NC"])[0]


def test_a_page_that_fails_is_reported_and_every_state_gets_a_turn():
    def down(url):
        raise OSError("limit")
    assert statepages.find(DAY, set(), {}, (), down, ["OH"])[1] == ["OH closing list: limit"]
    week = {c for i in range(5) for c in statepages.today(DAY + dt.timedelta(days=i))}
    assert week == set(statepages.CODES) and len(week) == 40
