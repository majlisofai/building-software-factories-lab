"""Holdout for 2.1: hidden from the build agent."""

from product.rating import rate
from product.roaming import apply_roaming_cap


def ev(event_id, mb, at):
    return {"event_id": event_id, "subscriber": "sub_0000hold21", "plan": "M", "type": "data",
            "started_at": at, "country": "BE", "quantity": mb}


def test_exactly_500_cents_alerts_once_then_zero():
    events = [ev("a", 10.0, "2026-03-02T08:00:00Z"), ev("b", 10.0, "2026-03-02T09:00:00Z"),
              ev("c", 1.0, "2026-03-02T10:00:00Z")]
    charges, alerts = apply_roaming_cap(rate(events).charges)
    assert [c.amount_cents for c in charges] == [250, 250, 0]
    assert [(a.kind, a.at.hour) for a in alerts] == [("ROAMING_CAP", 9)]


def test_cap_resets_at_midnight_utc():
    events = [ev("a", 30.0, "2026-03-02T23:59:59Z"), ev("b", 30.0, "2026-03-03T00:00:00Z")]
    charges, alerts = apply_roaming_cap(rate(events).charges)
    assert [c.amount_cents for c in charges] == [500, 500]
    assert [a.at.day for a in alerts] == [2, 3]
