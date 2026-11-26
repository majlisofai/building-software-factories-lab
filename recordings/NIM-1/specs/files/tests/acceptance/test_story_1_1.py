"""Acceptance for story 1.1: rate every event or refuse it, with the refusal report (R1, R2, R3).

These tests are written before the product exists and pin the public surface the later stories
build on (the architecture step adopts these names):

- `product.rating.rate_events(events)` rates an iterable of usage-event dicts in the generator's
  fixed schema; `product.rating.rate_feed(data_dir)` reads `usage-*.jsonl` from a directory.
  Both return a rating result with:
  - `.rated`: one record per rated event, exposing `.event_id`, `.subscriber`, `.type`,
    `.country`, `.started_at` (timezone-aware UTC `datetime`) and `.charge_cents` (int cents);
  - `.refusals`: the refusal report — `.counts` (a dict with all four reasons as keys),
    `.event_ids` (one entry per refused event) and `.total`;
  - `.alerts`: alert records with `.subscriber`, `.kind`, `.at` (exercised from story 2.1 on).
"""

import json
from pathlib import Path

import pytest

from product.rating import rate_events, rate_feed

DATA_DIR = Path(__file__).resolve().parents[2] / "data" / "usage"
GROUND_TRUTH = json.loads((DATA_DIR / "ground-truth.json").read_text())
LATE_IDS = set(GROUND_TRUTH["anomalies"]["out_of_order_started_at"])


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


@pytest.fixture(scope="module")
def feed():
    return rate_feed(DATA_DIR)


def test_every_event_is_rated_or_refused(feed):
    # 15061 events in the seed-42 feed: 14762 rated + 299 refused, nothing dropped silently (R1)
    assert len(feed.rated) == 14762
    assert feed.refusals.total == 299
    assert len(feed.rated) + feed.refusals.total == 15061


def test_refusal_report_counts_and_ids(feed):
    assert feed.refusals.counts == {
        "duplicate_event_id": 149,
        "unknown_plan": 75,
        "negative_quantity": 75,
        "unknown_event_type": 0,
    }
    # R3: the list of refused event ids, matching the anomalies injected into the sample
    expected = (
        set(GROUND_TRUTH["anomalies"]["duplicate_event_id"])
        | set(GROUND_TRUTH["anomalies"]["unknown_plan"])
        | set(GROUND_TRUTH["anomalies"]["negative_quantity"])
    )
    assert len(expected) == 299
    assert set(feed.refusals.event_ids) == expected


def test_the_75_late_events_are_rated_not_refused(feed):
    rated_ids = {r.event_id for r in feed.rated}
    assert len(LATE_IDS) == 75
    assert LATE_IDS <= rated_ids
    assert not LATE_IDS & set(feed.refusals.event_ids)  # R2: late is never a refusal reason


def test_a_late_event_is_rated_against_the_allowance_at_its_real_time():
    # The 1900 MB session is first in the feed but started later; rating in started_at order
    # charges the 552 MB above the 2048 MB S allowance to it, not to the earlier session.
    events = [
        ev("arrived-first", "sub_test000001", "S", "data", 1900.0, "2026-03-02T12:00:00Z"),
        ev("started-earlier", "sub_test000001", "S", "data", 700.0, "2026-03-02T10:00:00Z"),
    ]
    assert charges(rate_events(events)) == {"arrived-first": 1104, "started-earlier": 0}


def test_an_in_bundle_data_session_charges_nothing(feed):
    result = rate_events([ev("in-bundle", "sub_test000001", "S", "data", 100.0, "2026-03-02T10:00:00Z")])
    assert result.rated[0].charge_cents == 0
    # sub_8b2e326567 (S) uses 2043 MB at home across the month, inside its 2048 MB allowance
    home = [r for r in feed.rated if r.subscriber == "sub_8b2e326567" and r.type == "data" and r.country == "NL"]
    assert home
    assert all(r.charge_cents == 0 for r in home)


def test_each_refusal_reason_and_the_refused_ids():
    events = [
        ev("good", "sub_test000001", "S", "data", 100.0, "2026-03-02T10:00:00Z"),
        ev("no-plan", "sub_test000001", "PROMO", "data", 100.0, "2026-03-02T10:01:00Z"),
        ev("no-type", "sub_test000001", "S", "video", 100.0, "2026-03-02T10:02:00Z"),
        ev("negative", "sub_test000001", "S", "data", -5.0, "2026-03-02T10:03:00Z"),
        ev("twice", "sub_test000001", "S", "data", 50.0, "2026-03-02T10:04:00Z"),
        ev("twice", "sub_test000001", "S", "data", 50.0, "2026-03-02T10:05:00Z"),
    ]
    result = rate_events(events)
    assert result.refusals.counts == {
        "duplicate_event_id": 1,
        "unknown_plan": 1,
        "negative_quantity": 1,
        "unknown_event_type": 1,
    }
    assert result.refusals.total == 4
    assert set(result.refusals.event_ids) == {"no-plan", "no-type", "negative", "twice"}
    assert sorted(r.event_id for r in result.rated) == ["good", "twice"]  # first occurrence rated
    assert len(result.rated) + result.refusals.total == len(events)  # never dropped silently
