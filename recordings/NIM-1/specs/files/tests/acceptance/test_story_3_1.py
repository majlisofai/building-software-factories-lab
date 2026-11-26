"""Acceptance for story 3.1: one bill per subscriber per month, behind the mask (R7, R8).

Pins the billing surface: `product.billing.build_bills(rating_result)` takes what
`product.rating.rate_events(events)` / `rate_feed(data_dir)` return (pinned by test_story_1_1.py)
and returns `{subscriber token: {"YYYY-MM": bill}}`. A bill exposes `.subscriber` (masked),
`.month`, `.lines` (one entry per charged type, each with `.type` and `.charged_cents`),
`.roaming_cents`, `.total_cents`, and `.to_dict()` (a JSON-serialisable export).
"""

import json
from datetime import date
from pathlib import Path

import pytest

from product.billing import build_bills
from product.rating import rate_events, rate_feed

DATA_DIR = Path(__file__).resolve().parents[2] / "data" / "usage"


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


def line_cents(bill):
    return {line.type: line.charged_cents for line in bill.lines}


def load_feed_events():
    events = []
    for path in sorted(DATA_DIR.glob("usage-*.jsonl")):
        events.extend(json.loads(line) for line in path.read_text().splitlines() if line.strip())
    return events


@pytest.fixture(scope="module")
def result():
    return rate_feed(DATA_DIR)


@pytest.fixture(scope="module")
def bills(result):
    return build_bills(result)


def test_every_subscriber_has_a_bill_for_the_month_present(bills):
    subscribers = {e["subscriber"] for e in load_feed_events()}
    assert len(subscribers) == 500
    for token in subscribers:  # 2026-03 is the one month present in the sample data
        assert "2026-03" in bills[token]


def test_the_heavy_roamers_bill(bills):
    bill = bills["sub_eb75b27455"]["2026-03"]
    assert bill.month == "2026-03"
    # 500 cents of roaming data on each of 03-02, 03-03 and 03-04; the 3395 s of voice and the
    # 3 SMS (also abroad) are in bundle, so there is no voice or SMS line
    assert line_cents(bill) == {"data": 1500}
    assert bill.roaming_cents == 1500
    assert bill.total_cents == 1500


def test_the_second_capped_roamers_bill(result, bills):
    bill = bills["sub_8d4f8d5238"]["2026-03"]
    assert line_cents(bill) == {"data": 1500}
    assert bill.roaming_cents == 1500
    assert bill.total_cents == 1500
    per_day = {}
    for r in result.rated:
        if r.subscriber == "sub_8d4f8d5238" and r.type == "data" and r.country != "NL":
            per_day[r.started_at.date()] = per_day.get(r.started_at.date(), 0) + r.charge_cents
    # every roaming day hit the cap, 2026-03-04 with 1669 MB among them
    assert per_day == {date(2026, 3, 2): 500, date(2026, 3, 3): 500, date(2026, 3, 4): 500}


def test_the_bill_is_masked_and_hides_the_raw_token(bills):
    for token, mask in [("sub_eb75b27455", "sub_******7455"), ("sub_8d4f8d5238", "sub_******5238")]:
        bill = bills[token]["2026-03"]
        assert bill.subscriber == mask
        export = json.dumps(bill.to_dict())
        assert token not in export and token[4:] not in export  # the raw token never in the export
        assert mask in export


def test_in_bundle_usage_gets_no_line(bills):
    # UNL subscriber: 985 MB data, 11915 s voice and 9 SMS, all inside the allowances
    bill = bills["sub_db46fb7bf3"]["2026-03"]
    assert bill.lines == []
    assert bill.total_cents == 0
    assert bill.roaming_cents == 0


def test_out_of_bundle_lines_per_type():
    tok = "sub_test000041"
    events = [ev("call", tok, "S", "voice", 9000.0, "2026-03-02T09:00:00Z")]  # 3000 s over -> 1000 cents
    events += [
        ev(f"sms-{i}", tok, "S", "sms", 1.0, f"2026-03-02T{i // 60:02d}:{i % 60:02d}:00Z")
        for i in range(101)
    ]  # the 101st SMS is 10 cents; no data events, so no data line
    bill = build_bills(rate_events(events))[tok]["2026-03"]
    assert line_cents(bill) == {"voice": 1000, "sms": 10}
    assert bill.roaming_cents == 0
    assert bill.total_cents == 1010


def test_one_bill_per_month_present():
    tok = "sub_test000042"
    events = [
        ev("march", tok, "S", "data", 2100.0, "2026-03-31T23:00:00Z"),
        ev("april", tok, "S", "data", 10.0, "2026-04-01T01:00:00Z"),
    ]
    subscriber_bills = build_bills(rate_events(events))[tok]
    assert set(subscriber_bills) == {"2026-03", "2026-04"}
    assert line_cents(subscriber_bills["2026-03"]) == {"data": 104}  # 52 MB over the S allowance
    assert subscriber_bills["2026-04"].lines == []  # April's 10 MB is inside the fresh allowance
    assert subscriber_bills["2026-04"].total_cents == 0
