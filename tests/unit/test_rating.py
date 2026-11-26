from datetime import datetime, timedelta, timezone

import pytest

from rating.models import UsageEvent
from rating.plans import PLANS, ROAMING_DATA_CENTS_PER_MB
from rating.rate import InvalidEvent, rate_events

T0 = datetime(2026, 3, 2, 8, 0, tzinfo=timezone.utc)


def ev(n, qty, plan="S", type_="data", country="NL", at=None, sub="sub_00000000aa"):
    return UsageEvent(f"e{n}", sub, plan, type_, at or T0 + timedelta(minutes=n), country, qty)


def amounts(events):
    return [c.amount_cents for c in rate_events(events)]


def test_usage_within_allowance_is_free():
    assert amounts([ev(0, 1000), ev(1, 1000)]) == [0, 0]


def test_only_usage_above_allowance_is_charged():
    # S: 2048 MB, 2 cents per MB out of bundle
    assert amounts([ev(0, 2000), ev(1, 100)]) == [0, 104]


def test_voice_out_of_bundle_per_second():
    # S: 6000 s, 20 cents per minute
    assert amounts([ev(0, 6000, type_="voice"), ev(1, 90, type_="voice")]) == [0, 30]


def test_sms_out_of_bundle():
    events = [ev(i, 1, type_="sms") for i in range(101)]
    assert amounts(events)[-1] == PLANS["S"].sms_cents


def test_roaming_data_charged_per_mb_and_not_from_allowance():
    assert amounts([ev(0, 10, country="DE"), ev(1, 2000)]) == [10 * ROAMING_DATA_CENTS_PER_MB, 0]


def test_unlimited_data_is_free():
    assert amounts([ev(0, 100_000, plan="UNL")]) == [0]


def test_allowance_resets_each_month():
    april = datetime(2026, 4, 1, 0, 5, tzinfo=timezone.utc)
    assert amounts([ev(0, 2048), ev(1, 100, at=april)]) == [0, 0]


def test_charges_follow_started_at_order():
    charges = rate_events([ev(2, 1), ev(1, 1), ev(0, 1)])
    assert [c.event_id for c in charges] == ["e0", "e1", "e2"]


@pytest.mark.parametrize("bad", [
    {"plan": "XL"}, {"quantity": -5.0}, {"type": "mms"},
])
def test_invalid_events_are_refused(bad):
    base = dict(event_id="x", subscriber="sub_00000000aa", plan="S", type="data",
                started_at=T0, country="NL", quantity=1.0)
    with pytest.raises(InvalidEvent):
        rate_events([UsageEvent(**{**base, **bad})])
