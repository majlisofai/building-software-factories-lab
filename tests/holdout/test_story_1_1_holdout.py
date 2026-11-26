"""Holdout for 1.1: hidden from the build agent."""

from product.rating import rate


def ev(event_id, quantity, at, plan="S", type_="data", sub="sub_0000hold11"):
    return {"event_id": event_id, "subscriber": sub, "plan": plan, "type": type_,
            "started_at": at, "country": "NL", "quantity": quantity}


def test_duplicate_event_id_rejected_and_charged_once():
    events = [ev("d", 3000.0, "2026-03-02T10:00:00Z"), ev("d", 3000.0, "2026-03-02T10:00:00Z"),
              ev("d", 3000.0, "2026-03-02T11:00:00Z")]
    result = rate(events)
    assert [c.event_id for c in result.charges] == ["d"]
    assert [(r.event_id, r.reason) for r in result.rejected] == [("d", "duplicate event_id")] * 2
    assert result.charges[0].amount_cents == 1904  # (3000 - 2048) MB * 2 c


def test_duplicate_does_not_consume_allowance():
    events = [ev("a", 2000.0, "2026-03-02T10:00:00Z"), ev("a", 2000.0, "2026-03-02T10:00:00Z"),
              ev("b", 48.0, "2026-03-02T11:00:00Z")]
    assert [c.amount_cents for c in rate(events).charges] == [0, 0]


def test_allowance_resets_at_utc_month_boundary():
    events = [ev("mar", 2048.0, "2026-03-31T23:59:59Z"), ev("apr", 10.0, "2026-04-01T00:00:00Z"),
              ev("mar2", 10.0, "2026-03-31T23:59:59+00:00")]
    assert {c.event_id: c.amount_cents for c in rate(events).charges} == {"mar": 0, "mar2": 20, "apr": 0}


def test_offset_timestamp_counts_in_utc_month():
    # 2026-04-01T01:30+02:00 is 2026-03-31T23:30Z: March allowance
    events = [ev("a", 2048.0, "2026-03-15T10:00:00Z"), ev("b", 5.0, "2026-04-01T01:30:00+02:00")]
    assert [c.amount_cents for c in rate(events).charges] == [0, 10]
