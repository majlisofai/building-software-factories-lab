import pytest

from forge import ledger, metrics


def rec(run_id, task, agent, verdict, start, end, gates=None, cost=None, merged_at=None):
    return {"run_id": run_id, "task": task, "spec": task[:8], "agent": agent,
            "started_at": start, "ended_at": end, "turns": None, "cost_usd": cost,
            "diff_lines": 10, "gates": gates or {}, "verdict": verdict,
            "merged": bool(merged_at) or None, "merged_at": merged_at}


FAIL_UNIT = {"lint": {"status": "pass", "reason": ""}, "unit": {"status": "fail", "reason": "1 failed"}}
PASS_ALL = {"unit": {"status": "pass", "reason": ""}}
RUNS = [
    rec("a", "FEAT-102-T1", "claude", "rejected", "2026-03-03T10:00:00+00:00",
        "2026-03-03T10:04:00+00:00", FAIL_UNIT, 0.50),
    rec("b", "FEAT-102-T1", "claude", "accepted", "2026-03-03T11:00:00+00:00",
        "2026-03-03T11:02:00+00:00", PASS_ALL, 0.30, merged_at="2026-03-03T12:00:00+00:00"),
    rec("c", "FEAT-102-T2", "replay:good", "accepted", "2026-03-03T11:00:00+00:00",
        "2026-03-03T11:00:30+00:00", PASS_ALL),
    rec("d", "FEAT-102-T2", "codex", "budget", "2026-03-03T13:00:00+00:00",
        "2026-03-03T13:15:00+00:00"),
]


def test_ledger_upsert_and_get(tmp_path):
    path = tmp_path / "runs.jsonl"
    ledger.upsert(path, RUNS[0])
    ledger.upsert(path, RUNS[1])
    ledger.upsert(path, dict(RUNS[0], verdict="accepted"))
    assert len(ledger.read(path)) == 2
    assert ledger.get(path, "a")["verdict"] == "accepted"
    assert ledger.get(path, None)["run_id"] == "b"
    with pytest.raises(LookupError):
        ledger.get(path, "zzz")


def test_metrics():
    m = metrics.compute(RUNS)
    assert m["runs"] == 4
    assert m["acceptance_rate"] == 0.5
    assert m["first_pass_rate"] == 0.5  # T1 failed first, T2 passed first
    assert m["gate_failures"] == {"unit": 1, "(budget)": 1}
    assert m["median_lead_time_s"] == 3600
    assert m["cost_per_accepted_usd"] == pytest.approx(0.40)
    text = metrics.render_metrics(m)
    assert "First-pass gate rate | 50%" in text and "$0.40" in text


def test_failures_taxonomy_table():
    text = metrics.render_failures(RUNS)
    assert "| a | FEAT-102-T1 | `claude` | `unit` | 1 failed | ? |" in text
    assert "spec / context / gate / task-size / model" in text
    assert "## By agent" in text
