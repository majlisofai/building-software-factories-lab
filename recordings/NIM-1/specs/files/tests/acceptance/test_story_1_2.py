"""Acceptance for story 1.2: out-of-bundle usage charged at the plan sheet's prices (R4).

Goes through `product.rating.rate_events(events)` (pinned by test_story_1_1.py). Every charge is
an exact number of integer cents; each individual charge is rounded half up to whole cents.
"""

from product.rating import rate_events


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


def test_m_data_above_the_allowance():
    # 10 GB (10240 MB) used, then a 300 MB session: exactly 300 MB x 2 cents = 600 cents
    events = [
        ev("ten-gb", "sub_test000002", "M", "data", 10240.0, "2026-03-02T09:00:00Z"),
        ev("session", "sub_test000002", "M", "data", 300.0, "2026-03-02T10:00:00Z"),
    ]
    assert charges(rate_events(events)) == {"ten-gb": 0, "session": 600}


def test_l_data_above_the_allowance():
    events = [
        ev("allowance", "sub_test000003", "L", "data", 30720.0, "2026-03-02T09:00:00Z"),
        ev("over", "sub_test000003", "L", "data", 500.0, "2026-03-02T10:00:00Z"),
    ]
    assert charges(rate_events(events)) == {"allowance": 0, "over": 500}  # 1 cent per MB


def test_voice_above_the_m_allowance_is_charged_per_started_second():
    # 27000 s is 9000 s above the 300 min allowance; pro rata of EUR 0.15/min = 0.25 cent/s
    events = [
        ev("call", "sub_test000004", "M", "voice", 27000.0, "2026-03-02T09:00:00Z"),
        ev("short-call", "sub_test000015", "M", "voice", 600.0, "2026-03-02T10:00:00Z"),
    ]
    assert charges(rate_events(events)) == {"call": 2250, "short-call": 0}


def test_sms_above_the_m_allowance():
    events = [
        ev(f"sms-{i}", "sub_test000005", "M", "sms", 1.0, f"2026-03-02T{i // 60:02d}:{i % 60:02d}:00Z")
        for i in range(501)
    ]
    result = charges(rate_events(events))
    assert result["sms-499"] == 0
    assert result["sms-500"] == 8  # the 501st SMS: EUR 0.08
    assert sum(result.values()) == 8


def test_half_a_cent_rounds_up():
    result = rate_events([
        ev("quarter", "sub_test000006", "S", "data", 2048.25, "2026-03-02T09:00:00Z"),  # 0.5 cent -> 1
        ev("fifth", "sub_test000007", "S", "data", 2048.2, "2026-03-02T09:00:00Z"),  # 0.4 cent -> 0
        ev("two-seconds", "sub_test000008", "M", "voice", 18002.0, "2026-03-02T09:00:00Z"),  # 0.5 -> 1
        ev("three-seconds", "sub_test000009", "L", "voice", 60003.0, "2026-03-02T09:00:00Z"),  # 0.5 -> 1
        ev("other-two", "sub_test000010", "L", "voice", 60002.0, "2026-03-02T09:00:00Z"),  # 1/3 cent -> 0
    ])
    assert charges(result) == {
        "quarter": 1,
        "fifth": 0,
        "two-seconds": 1,
        "three-seconds": 1,
        "other-two": 0,
    }


def test_each_charge_is_rounded_on_its_own():
    # The first call is 3 s above the L allowance: 0.5 cent rounds up to 1. The second is fully
    # out of bundle: 60003 s / 6 = 10000.5 cents rounds up to 10001. Rounding the sum of both
    # charges instead of each charge would give a different answer.
    events = [
        ev("first", "sub_test000011", "L", "voice", 60003.0, "2026-03-02T09:00:00Z"),
        ev("second", "sub_test000011", "L", "voice", 60003.0, "2026-03-02T10:00:00Z"),
    ]
    assert charges(rate_events(events)) == {"first": 1, "second": 10001}


def test_unl_home_data_is_never_charged():
    events = [
        ev("u1", "sub_test000012", "UNL", "data", 40000.0, "2026-03-02T09:00:00Z"),
        ev("u2", "sub_test000012", "UNL", "data", 10000.0, "2026-03-02T10:00:00Z"),
        ev("u3", "sub_test000013", "UNL", "voice", 180600.0, "2026-03-02T09:00:00Z"),  # 600 s over 3000 min
    ]
    # UNL home data is free; UNL voice above the allowance is EUR 0.10/min: 600 s -> 100 cents
    assert charges(rate_events(events)) == {"u1": 0, "u2": 0, "u3": 100}


def test_the_allowance_resets_at_the_utc_month_boundary():
    events = [
        ev("march", "sub_test000014", "S", "data", 2100.0, "2026-03-31T23:00:00Z"),
        ev("april", "sub_test000014", "S", "data", 10.0, "2026-04-01T01:00:00Z"),
    ]
    # March: 52 MB above the S allowance x 2 cents; April starts with a fresh allowance
    assert charges(rate_events(events)) == {"march": 104, "april": 0}
