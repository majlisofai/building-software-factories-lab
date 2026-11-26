"""FEAT-101 allowance alerts: acceptance tests derived from specs/FEAT-101.md.

Protected: agents may not change this file; gates run the main repository's copy.
"""

from datetime import datetime, timedelta, timezone

from rating.alerts import allowance_alerts
from rating.models import UsageEvent

T0 = datetime(2026, 3, 10, 9, 0, tzinfo=timezone.utc)


def ev(n, mb, plan="S", at=None, type_="data", country="NL", sub="sub_00000000aa"):
    return UsageEvent(f"e{n}", sub, plan, type_, at or T0 + timedelta(minutes=n), country, mb)


def kinds(alerts):
    return [a.kind for a in alerts]


def test_ac1_80_percent_alert_once_at_crossing_event():
    events = [ev(0, 1600, at=T0 - timedelta(days=1)), ev(1, 50, at=T0)]
    alerts = allowance_alerts(events)
    assert kinds(alerts) == ["ALLOWANCE_80"]
    assert alerts[0].at == T0
    assert alerts[0].subscriber == "sub_00000000aa"


def test_ac2_80_percent_alert_not_repeated_in_month():
    events = [ev(0, 1600), ev(1, 50), ev(2, 10), ev(3, 10), ev(4, 10)]
    assert kinds(allowance_alerts(events)) == ["ALLOWANCE_80"]


def test_ac3_100_percent_alert_once():
    events = [ev(0, 10000, plan="M"), ev(1, 300, plan="M"), ev(2, 5, plan="M"), ev(3, 5, plan="M")]
    alerts = allowance_alerts(events)
    assert kinds(alerts) == ["ALLOWANCE_80", "ALLOWANCE_100"]
    assert alerts[1].at == T0 + timedelta(minutes=1)


def test_ac4_one_event_crossing_both_thresholds():
    alerts = allowance_alerts([ev(0, 2100)])
    assert kinds(alerts) == ["ALLOWANCE_80", "ALLOWANCE_100"]
    assert alerts[0].at == alerts[1].at == T0


def test_ac5_new_month_resets():
    april = datetime(2026, 4, 2, 8, 0, tzinfo=timezone.utc)
    events = [ev(0, 2100), ev(1, 1700, at=april)]
    alerts = allowance_alerts(events)
    assert kinds(alerts) == ["ALLOWANCE_80", "ALLOWANCE_100", "ALLOWANCE_80"]
    assert alerts[2].at == april


def test_ac6_roaming_voice_sms_and_unlimited_do_not_alert():
    events = [ev(0, 2500, country="DE"), ev(1, 36000, type_="voice")]
    events += [ev(10 + i, 1, type_="sms") for i in range(200)]
    events.append(ev(500, 50000, plan="UNL", sub="sub_00000000bb"))
    assert allowance_alerts(events) == []


def test_unsorted_input_is_handled():
    events = [ev(2, 10), ev(1, 50), ev(0, 1600)]
    alerts = allowance_alerts(events)
    assert kinds(alerts) == ["ALLOWANCE_80"]
    assert alerts[0].at == T0 + timedelta(minutes=1)


def test_subscribers_are_independent():
    events = [ev(0, 1700), ev(1, 1700, sub="sub_00000000cc")]
    alerts = allowance_alerts(events)
    assert sorted(a.subscriber for a in alerts) == ["sub_00000000aa", "sub_00000000cc"]
