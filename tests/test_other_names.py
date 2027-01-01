"""One company under two names is found, however the second name is written. Cases from the state closing lists."""
import pytest

from dealflow import names


@pytest.mark.parametrize("a, b", [
    ("Compass Group USA, Inc. d/b/a Chartwells", "Chartwells"),
    ("Compass Group USA, Inc. d/b/a Chartwells", "Compass Group USA"),
    ("Compass Group USA, Inc. (dba Chartwells)", "Compass Group USA, Inc. dba Chartwells"),
    ("Acme Castings, formerly known as Zenith Foundry", "Zenith Foundry LLC"),
    ("Bicycle Corporation of America (Kent", "Kent"),
    ("JPMorgan Chase & Co.", "JPMorgan Chase"),
    ("Smith & Co.", "Smith"),
    ("Bosch GmbH", "Bosch"),
])
def test_found_both_ways(a, b):
    assert names.known(a, [b]) == [b] and names.known(b, [a]) == [a]


@pytest.mark.parametrize("a, b", [
    ("Ford (Lansing)", "GM (Lansing)"),
    ("Smith and Sons", "Smith & Co."),
    ("Dba Foods", "Foods Direct"),
])
def test_different_companies_stay_apart(a, b):
    assert not names.known(a, [b]) and not names.known(b, [a])
