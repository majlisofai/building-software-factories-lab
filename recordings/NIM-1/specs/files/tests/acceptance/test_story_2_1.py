"""Acceptance for story 2.1: roaming data capped at 500 cents per day, with the ROAMING_CAP alert (R5, R6).

Goes through `product.rating.rate_events(events)` / `rate_feed(data_dir)` (pinned by
test_story_1_1.py). Roaming data is any data event with a country other than NL: EUR 0.25/MB,
never out of the bundle allowance, capped at exactly 500 cents per subscriber token per UTC day.
"""

from collections import defaultdict
from datetime import date, datetime
from pathlib import Path

import pytest

from product.rating import rate_events, rate_feed

DATA_DIR = Path(__file__).resolve().parents[2] / "data" / "usage"
ROAMER = "sub_eb75b27455"  # the sample feed's heaviest roamer (plan M)
DAYS = (date(2026, 3, 2), date(2026, 3, 3), date(2026, 3, 4))


def ev(event_id, subscriber, plan, type_, quantity, started_at, country="NL"):
    """One usage event in the generator's fixed schema."""
    return {
        "event_id": event_id,
        "subscriber": subscriber,
        "plan": plan,
        "type": type_,
        "started_at": started_at,
        "country": country,
        "quantity": quantity,
    }


def charges(result):
    return {r.event_id: r.charge_cents for r in result.rated}


def utc(stamp):
    return datetime.fromisoformat(stamp.replace("Z", "+00:00"))


@pytest.fixture(scope="module")
def feed():
    return rate_feed(DATA_DIR)


def test_the_session_that_crosses_the_cap_pays_only_what_is_left():
    tok = "sub_test000021"
    events = [
        ev("home", tok, "M", "data", 100.0, "2026-03-02T07:00:00Z"),
        ev("a", tok, "M", "data", 10.0, "2026-03-02T08:00:00Z", "BE"),  # 250 cents
        ev("b", tok, "M", "data", 10.0, "2026-03-02T09:00:00Z", "BE"),  # 250: the cap is reached
        ev("c", tok, "M", "data", 1.0, "2026-03-02T10:00:00Z", "BE"),
        ev("d", tok, "M", "data", 30.0, "2026-03-02T23:59:59Z", "BE"),
        ev("next-day", tok, "M", "data", 30.0, "2026-03-03T00:00:00Z", "BE"),  # 750 -> 500: a new UTC day
    ]
    result = rate_events(events)
    assert charges(result) == {"home": 0, "a": 250, "b": 250, "c": 0, "d": 0, "next-day": 500}
    caps = [alert for alert in result.alerts if alert.kind == "ROAMING_CAP"]
    assert len(caps) == 2  # once per UTC day, at the crossing session's time
    assert {alert.at for alert in caps} == {utc("2026-03-02T09:00:00Z"), utc("2026-03-03T00:00:00Z")}
    assert all(alert.subscriber == tok for alert in caps)


def test_three_gb_of_roaming_on_one_day_is_500_cents():
    tok = "sub_test000022"
    events = [
        ev("all-at-once", tok, "M", "data", 3072.0, "2026-03-02T09:00:00Z", "FR"),
        ev("later", tok, "M", "data", 100.0, "2026-03-02T10:00:00Z", "FR"),
    ]
    result = rate_events(events)
    # 3072 MB x EUR 0.25/MB far above the cap; later roaming data that day charges 0 cents
    assert charges(result) == {"all-at-once": 500, "later": 0}
    caps = [alert for alert in result.alerts if alert.kind == "ROAMING_CAP"]
    assert len(caps) == 1 and caps[0].subscriber == tok
    assert caps[0].at == utc("2026-03-02T09:00:00Z")


def test_the_heavy_roamer_is_capped_on_each_roaming_day(feed):
    roaming = [r for r in feed.rated if r.subscriber == ROAMER and r.type == "data" and r.country != "NL"]
    assert roaming
    per_day = defaultdict(int)
    for r in roaming:
        assert r.started_at.tzinfo is not None  # UTC datetimes, so .date() is the UTC day
        per_day[r.started_at.date()] += r.charge_cents
    # 336 MB on 03-02, 1860 MB on 03-03 and 21 MB on 03-04: each day charges exactly 500 cents
    assert set(per_day) == set(DAYS)
    assert set(per_day.values()) == {500}
    caps = sorted(alert.at.date() for alert in feed.alerts
                  if alert.subscriber == ROAMER and alert.kind == "ROAMING_CAP")
    assert caps == list(DAYS)  # one ROAMING_CAP alert per roaming day


def test_voice_and_sms_abroad_are_not_roaming_data():
    tok = "sub_test000023"
    events = [
        ev("call", tok, "M", "voice", 600.0, "2026-03-02T08:00:00Z", "FR"),
        ev("text", tok, "M", "sms", 1.0, "2026-03-02T08:05:00Z", "FR"),
    ]
    result = rate_events(events)
    assert charges(result) == {"call": 0, "text": 0}  # inside the allowances, no cap drawn
    assert not [alert for alert in result.alerts if alert.kind == "ROAMING_CAP"]


def test_roaming_data_is_charged_even_on_unl():
    tok = "sub_test000024"
    events = [
        ev("abroad", tok, "UNL", "data", 10.0, "2026-03-02T09:00:00Z", "FR"),
        ev("home", tok, "UNL", "data", 10000.0, "2026-03-02T10:00:00Z"),
    ]
    result = rate_events(events)
    assert charges(result) == {"abroad": 250, "home": 0}  # only home data is unlimited
    assert not [alert for alert in result.alerts if alert.kind == "ROAMING_CAP"]  # 250 < 500
