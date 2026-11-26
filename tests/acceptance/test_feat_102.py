"""FEAT-102 roaming daily cap: acceptance tests derived from specs/FEAT-102.md.

Protected: agents may not change this file; gates run the main repository's copy.
Lab 02: write one test per acceptance criterion before any code exists. They must fail on
main (rating/roaming.py does not exist yet) and pass once the feature is delivered.
"""

from datetime import datetime, timedelta, timezone

from rating.models import RatedCharge
from rating.roaming import ROAMING_DAILY_CAP_CENTS, apply_roaming_cap

NOON = datetime(2026, 3, 3, 12, 0, tzinfo=timezone.utc)


def charge(n, cents, at=None, country="DE", type_="data", sub="sub_00000000aa"):
    return RatedCharge(f"c{n}", sub, type_, at or NOON + timedelta(minutes=n), country, 10.0, cents)


def test_ac1_cap_holds_and_alerts_once():
    charges, alerts = apply_roaming_cap([charge(0, 300), charge(30, 300)])
    assert ROAMING_DAILY_CAP_CENTS == 500
    assert [c.amount_cents for c in charges] == [300, 200]
    assert [(a.kind, a.at) for a in alerts] == [("ROAMING_CAP", NOON + timedelta(minutes=30))]


# TODO AC2: charges at 23:30Z and 00:30Z the next day belong to different days.
# TODO AC3: charges that reach exactly 500 cents; what happens to the next charge?
# TODO AC4: roaming in DE and FR on the same day shares one cap.
# TODO AC5: home (NL) charges, and voice/SMS while abroad, are unchanged.
