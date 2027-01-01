"""Factory machinery, medical equipment, real estate wholesaling, company records and companies for investors come before every other kind of deal."""
import datetime as dt
from pathlib import Path

from dealflow.data import load
from dealflow.queue import build
from dealflow.lanes import FIRST, load_lanes

ROOT = Path(__file__).resolve().parents[1]


def test_the_chosen_kinds_come_first():
    lanes, problems = load_lanes(ROOT / "data" / "lanes")
    assert not problems and FIRST <= {i["lane"] for i in lanes}
    plants, payers, _ = load(ROOT / "data")
    live, _ = build(plants, payers, {}, [], dt.date(2027, 1, 4), lanes)
    good = [i["lane"] in FIRST | {"Equipment"} for i in live if not i["low"]]
    assert good == sorted(good, reverse=True) and sum(good) > 20
    assert FIRST <= {i["lane"] for i in live if not i["low"]}
