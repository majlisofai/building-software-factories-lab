"""Acceptance: 2.1 Roaming daily cap (R6)."""

from product.rating import rate
from product.roaming import apply_roaming_cap


def ev(event_id, mb, at, country="DE"):
    return {"event_id": event_id, "subscriber": "sub_0000acc021", "plan": "L", "type": "data",
            "started_at": at, "country": country, "quantity": mb}


def test_daily_cap_500_cents_with_one_alert():
    events = [ev("a", 12.0, "2026-03-02T08:00:00Z"), ev("b", 12.0, "2026-03-02T09:00:00Z"),
              ev("c", 4.0, "2026-03-02T10:00:00Z"), ev("d", 4.0, "2026-03-03T10:00:00Z")]
    charges, alerts = apply_roaming_cap(rate(events).charges)
    assert [(c.event_id, c.amount_cents) for c in charges] == [("a", 300), ("b", 200), ("c", 0), ("d", 100)]
    assert [(a.kind, a.at.hour) for a in alerts] == [("ROAMING_CAP", 9)]
