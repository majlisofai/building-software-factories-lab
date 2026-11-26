"""Acceptance: 2.2 Masked monthly bill (R7, R8)."""

import json

from product.bill import export_bills, mask, monthly_bills
from product.rating import rate

TOKEN = "sub_9f8e7d6c5b"


def test_bill_lines_and_masked_export():
    base = {"subscriber": TOKEN, "plan": "S"}
    events = [
        dict(base, event_id="a", type="data", started_at="2026-03-02T08:00:00Z", country="IT", quantity=2.0),
        dict(base, event_id="b", type="sms", started_at="2026-04-01T00:00:00Z", country="NL", quantity=1.0),
    ]
    bills = monthly_bills(rate(events).charges, "2026-03")
    assert mask(TOKEN) == "sub_******6c5b"
    assert [(b.subscriber_masked, b.lines["data"], b.roaming_cents, b.total_cents) for b in bills] == [
        ("sub_******6c5b", 50, 50, 50)]
    out = export_bills(bills)
    assert TOKEN not in out and json.loads(out)[0]["month"] == "2026-03"
