"""Acceptance: 1.2 Allowance alerts (R5)."""

from product.alerts import allowance_alerts
from product.rating import rate


def ev(event_id, mb, day, plan="S", country="NL", sub="sub_0000acc012"):
    return {"event_id": event_id, "subscriber": sub, "plan": plan, "type": "data",
            "started_at": f"2026-03-{day:02d}T12:00:00Z", "country": country, "quantity": mb}


def test_80_and_100_once_per_month():
    # S: 2048 MB; 80% = 1638.4 MB
    charges = rate([ev("a", 1700.0, 2), ev("b", 200.0, 3), ev("c", 200.0, 4), ev("d", 500.0, 5)]).charges
    alerts = allowance_alerts(charges)
    assert [(a.kind, a.at.day) for a in alerts] == [("ALLOWANCE_80", 2), ("ALLOWANCE_100", 4)]


def test_unl_and_roaming_never_alert():
    charges = rate([ev("a", 99_999.0, 2, plan="UNL"), ev("b", 5000.0, 2, country="ES")]).charges
    assert allowance_alerts(charges) == []
