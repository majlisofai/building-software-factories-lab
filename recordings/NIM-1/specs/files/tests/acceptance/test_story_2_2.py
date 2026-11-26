"""Acceptance for story 2.2: the 80% and 100% home allowance alerts (R6).

Goes through `product.rating.rate_events(events)` / `rate_feed(data_dir)` (pinned by
test_story_1_1.py). `ALLOWANCE_80` / `ALLOWANCE_100` fire once per subscriber per UTC month at
the first event crossing 80% / 100% of the home data allowance; home data only, never UNL.
"""

from datetime import datetime
from pathlib import Path

import pytest

from product.rating import rate_events, rate_feed

DATA_DIR = Path(__file__).resolve().parents[2] / "data" / "usage"
ALMOST = "sub_8b2e326567"  # S, 2043 MB of a 2048 MB home allowance
OVER = "sub_576c307511"    # S, 2930 MB at home
UNL = "sub_db46fb7bf3"     # UNL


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


def utc(stamp):
    return datetime.fromisoformat(stamp.replace("Z", "+00:00"))


def kinds(result, token):
    return [alert.kind for alert in result.alerts if alert.subscriber == token]


@pytest.fixture(scope="module")
def feed():
    return rate_feed(DATA_DIR)


def test_just_under_the_allowance_gets_exactly_one_allowance_80(feed):
    eighties = [a for a in feed.alerts if a.subscriber == ALMOST and a.kind == "ALLOWANCE_80"]
    assert len(eighties) == 1
    assert not [a for a in feed.alerts if a.subscriber == ALMOST and a.kind == "ALLOWANCE_100"]
    assert eighties[0].at.tzinfo is not None
    assert (eighties[0].at.year, eighties[0].at.month) == (2026, 3)  # crossed in the month present


def test_past_the_allowance_gets_the_100_alert(feed):
    eighties = [a for a in feed.alerts if a.subscriber == OVER and a.kind == "ALLOWANCE_80"]
    hundreds = [a for a in feed.alerts if a.subscriber == OVER and a.kind == "ALLOWANCE_100"]
    assert len(eighties) == 1 and len(hundreds) == 1
    assert eighties[0].at <= hundreds[0].at
    assert (hundreds[0].at.year, hundreds[0].at.month) == (2026, 3)


def test_unl_is_never_alerted(feed):
    assert not [k for k in kinds(feed, UNL) if k.startswith("ALLOWANCE")]
    result = rate_events([ev("unl-data", "sub_test000031", "UNL", "data", 50000.0, "2026-03-02T09:00:00Z")])
    assert not [a.kind for a in result.alerts if a.kind.startswith("ALLOWANCE")]


def test_one_session_jumping_past_both_thresholds_records_both_alerts():
    tok = "sub_test000032"
    events = [
        ev("warm-up", tok, "S", "data", 100.0, "2026-03-02T10:00:00Z"),
        ev("the-jump", tok, "S", "data", 2000.0, "2026-03-02T12:30:00Z"),  # 2100 MB: past 80% and 100%
    ]
    result = rate_events(events)
    assert len(result.alerts) == 2
    assert all(alert.subscriber == tok for alert in result.alerts)
    crossings = {alert.kind: alert.at for alert in result.alerts}
    assert set(crossings) == {"ALLOWANCE_80", "ALLOWANCE_100"}
    # both are due at that session's time
    assert crossings["ALLOWANCE_80"] == utc("2026-03-02T12:30:00Z")
    assert crossings["ALLOWANCE_100"] == utc("2026-03-02T12:30:00Z")


def test_allowance_alerts_fire_once_per_utc_month():
    once = rate_events([
        ev("first", "sub_test000033", "S", "data", 1700.0, "2026-03-02T10:00:00Z"),  # past 80%
        ev("second", "sub_test000033", "S", "data", 300.0, "2026-03-03T10:00:00Z"),  # still under 100%
    ])
    assert [a.kind for a in once.alerts if a.subscriber == "sub_test000033"] == ["ALLOWANCE_80"]
    every_month = rate_events([
        ev("march", "sub_test000034", "S", "data", 1700.0, "2026-03-02T10:00:00Z"),
        ev("april", "sub_test000034", "S", "data", 1700.0, "2026-04-02T10:00:00Z"),
    ])
    # each UTC month gets its own crossing alert
    assert [a.kind for a in every_month.alerts].count("ALLOWANCE_80") == 2
    assert sorted(a.at for a in every_month.alerts) == [utc("2026-03-02T10:00:00Z"), utc("2026-04-02T10:00:00Z")]


def test_roaming_data_never_triggers_an_allowance_alert():
    tok = "sub_test000035"
    events = [
        # 2000 MB abroad would cross 80% of the 2048 MB S allowance if roaming counted
        ev("abroad", tok, "S", "data", 2000.0, "2026-03-02T09:00:00Z", "FR"),
        ev("home", tok, "S", "data", 2000.0, "2026-03-02T10:00:00Z"),  # crosses 80% of home data
    ]
    result = rate_events(events)
    # the roaming session also crosses the 500 cent cap, but that is a ROAMING_CAP alert, not an
    # allowance alert; it is the home session that crosses 80%, at its own time
    allowance_alerts = [(a.kind, a.at) for a in result.alerts if a.kind.startswith("ALLOWANCE")]
    assert allowance_alerts == [("ALLOWANCE_80", utc("2026-03-02T10:00:00Z"))]
