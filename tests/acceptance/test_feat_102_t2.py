"""FEAT-102-T2 roaming totals for bill checks: acceptance tests for AC6 of specs/FEAT-102.md.

Protected: agents may not change this file; gates run the main repository's copy.
Task FEAT-102-T2 is gated on this file only, so it can run in parallel with FEAT-102-T1.
"""

from datetime import date, datetime, timezone

from rating.models import RatedCharge
from rating.summary import roaming_totals_by_day


def charge(n, cents, day, hour, country="DE", type_="data", sub="sub_00000000aa"):
    at = datetime(2026, 3, day, hour, 0, tzinfo=timezone.utc)
    return RatedCharge(f"c{n}", sub, type_, at, country, 10.0, cents)


def test_ac6_roaming_totals_per_subscriber_and_utc_day():
    totals = roaming_totals_by_day([
        charge(1, 120, 3, 9),
        charge(2, 80, 3, 23, country="FR"),
        charge(3, 50, 4, 0),
        charge(4, 900, 3, 10, country="NL"),
        charge(5, 300, 3, 11, type_="voice"),
    ])
    assert totals == {
        ("sub_00000000aa", date(2026, 3, 3)): 200,
        ("sub_00000000aa", date(2026, 3, 4)): 50,
    }
