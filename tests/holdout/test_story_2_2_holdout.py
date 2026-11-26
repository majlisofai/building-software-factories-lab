"""Holdout for 2.2: hidden from the build agent."""

from product.bill import export_bills, monthly_bills
from product.rating import rate
from product.roaming import apply_roaming_cap


def test_no_raw_token_anywhere_in_export():
    tokens = [f"sub_{i:010x}" for i in range(1, 30)]
    events = [{"event_id": f"e{i}", "subscriber": t, "plan": "S", "type": "data",
               "started_at": "2026-03-02T10:00:00Z", "country": "NL" if i % 2 else "US", "quantity": 1.0}
              for i, t in enumerate(tokens)]
    charges, _ = apply_roaming_cap(rate(events).charges)
    out = export_bills(monthly_bills(charges, "2026-03"))
    assert all(t not in out for t in tokens)
    assert all(t[4:] not in out for t in tokens)
    assert out.count("sub_******") == len(tokens)
