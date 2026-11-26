"""Acceptance: 1.1 Rate usage events against plans (R1-R4)."""

from product.rating import rate


def ev(event_id, quantity, type_="data", plan="M", country="NL", at="2026-03-10T09:00:00Z"):
    return {"event_id": event_id, "subscriber": "sub_0000acc011", "plan": plan, "type": type_,
            "started_at": at, "country": country, "quantity": quantity}


def charged(result):
    return {c.event_id: c.amount_cents for c in result.charges}


def test_home_data_charged_only_above_allowance():
    # M: 10 GB = 10240 MB, then 2 c/MB
    result = rate([ev("a", 10_000.0), ev("b", 300.0, at="2026-03-10T10:00:00Z")])
    assert charged(result) == {"a": 0, "b": 120}


def test_voice_sms_out_of_bundle():
    # M voice 300 min, 0.15 EUR/min per started second; SMS 500, 0.08 EUR
    events = [ev("v0", 18_000.0, "voice"), ev("v1", 61.0, "voice", at="2026-03-10T10:00:00Z")]
    events += [ev(f"s{i}", 1.0, "sms", at=f"2026-03-11T{i // 60:02d}:{i % 60:02d}:00Z") for i in range(501)]
    result = charged(rate(events))
    assert result["v0"] == 0 and result["v1"] == 15  # 61 s * 15/60 = 15.25 -> 15
    assert result["s499"] == 0 and result["s500"] == 8


def test_roaming_data_25_cents_per_mb():
    assert charged(rate([ev("r", 3.0, country="FR")])) == {"r": 75}


def test_unknown_plan_type_negative_rejected_with_reason():
    result = rate([ev("p", 1.0, plan="PROMO"), ev("t", 1.0, type_="mms"), ev("n", -1.0), ev("ok", 1.0)])
    assert {r.event_id: r.reason for r in result.rejected} == {
        "p": "unknown plan", "t": "unknown type", "n": "negative quantity"}
    assert [c.event_id for c in result.charges] == ["ok"]


def test_late_event_rated_in_started_at_order():
    events = [ev("x", 10_200.0, at="2026-03-10T12:00:00Z"), ev("late", 100.0, at="2026-03-10T08:00:00Z")]
    # the late event is earlier, so it uses allowance first and x pays the overflow (60 MB)
    assert charged(rate(events)) == {"late": 0, "x": 120}
