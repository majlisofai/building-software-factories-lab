"""FEAT-102 held-out cases. Never shown to agents (hidden from run worktrees).

Run with `make holdout SPEC=FEAT-102 [RUN=<run_id>]` to find defects that passed every gate.
"""

from datetime import datetime, timezone

from rating.models import RatedCharge
from rating.roaming import apply_roaming_cap


def at(day, hour, minute=0):
    return datetime(2026, 3, day, hour, minute, tzinfo=timezone.utc)


def charge(n, cents, when, country="DE", type_="data", sub="sub_00000000aa"):
    return RatedCharge(f"h{n}", sub, type_, when, country, 10.0, cents)


def amounts(charges):
    return [c.amount_cents for c in charges]


def test_day_boundary_is_utc_midnight():
    charges, alerts = apply_roaming_cap([
        charge(1, 400, at(3, 23, 30)),
        charge(2, 400, at(4, 0, 30)),
        charge(3, 200, at(4, 22, 0)),
    ])
    assert amounts(charges) == [400, 400, 100]
    assert [a.at for a in alerts] == [at(4, 22, 0)]


def test_late_evening_charges_share_one_day():
    charges, alerts = apply_roaming_cap([
        charge(1, 300, at(3, 22, 30)),
        charge(2, 300, at(3, 23, 59)),
    ])
    assert amounts(charges) == [300, 200]
    assert len(alerts) == 1


def test_exact_cap_alerts_once_and_next_charge_is_free():
    charges, alerts = apply_roaming_cap([
        charge(1, 250, at(3, 9)),
        charge(2, 250, at(3, 10)),
        charge(3, 80, at(3, 11)),
    ])
    assert amounts(charges) == [250, 250, 0]
    assert [a.at for a in alerts] == [at(3, 10)]


def test_multiple_countries_share_one_cap():
    charges, alerts = apply_roaming_cap([
        charge(1, 300, at(3, 9), country="DE"),
        charge(2, 300, at(3, 15), country="FR"),
        charge(3, 300, at(3, 18), country="BE"),
    ])
    assert amounts(charges) == [300, 200, 0]
    assert len(alerts) == 1


def test_home_and_non_data_charges_are_not_capped():
    charges, alerts = apply_roaming_cap([
        charge(1, 600, at(3, 9), country="NL"),
        charge(2, 700, at(3, 10), country="DE", type_="voice"),
        charge(3, 100, at(3, 11), country="DE"),
    ])
    assert amounts(charges) == [600, 700, 100]
    assert alerts == []


def test_subscribers_have_separate_caps():
    charges, alerts = apply_roaming_cap([
        charge(1, 500, at(3, 9), sub="sub_00000000aa"),
        charge(2, 300, at(3, 9, 5), sub="sub_00000000bb"),
    ])
    assert amounts(charges) == [500, 300]
    assert [a.subscriber for a in alerts] == ["sub_00000000aa"]
