from factory import metrics
from factory.config import label

ISSUES = [
    {"number": 1, "created_at": "2026-11-01T08:00:00+00:00", "labels": [label("done")]},
    {"number": 2, "created_at": "2026-11-01T09:00:00+00:00", "labels": [label("blocked")]},
    {"number": 3, "created_at": "2026-11-01T10:00:00+00:00", "labels": [label("rejected")]},
]
PRS = {1: {"created_at": "2026-11-01T09:00:00+00:00", "merged_at": "2026-11-01T11:00:00+00:00"},
       3: {"created_at": "2026-11-01T10:30:00+00:00", "merged_at": None}}
LEDGERS = {
    1: [{"stage": "specs", "verdict": "pass", "cost_usd": 0.10},
        {"stage": "review", "verdict": "pass", "loops": 1, "cost_usd": 0.02},
        {"stage": "build", "verdict": "built", "story": "1.1", "cost_usd": 0.50},
        {"stage": "test", "verdict": "pass"}],
    2: [{"stage": "build", "verdict": "blocked", "story": "1.1", "reason": "intent gap: midnight", "cost_usd": 0.3}],
}


def test_compute_and_render():
    m = metrics.compute(ISSUES, PRS, LEDGERS)
    assert m["merged"] == 1
    assert m["lead_median_h"] == {"issue_to_pr": 0.75, "pr_to_merge": 2.0, "issue_to_merge": 3.0}
    assert m["revise_loops"] == {"reviews": 1, "total": 1, "max": 1}
    assert m["blocked"][0]["reason"] == "intent gap: midnight"
    assert round(m["cost_total"], 2) == 0.92 and round(m["cost_per_merge"], 2) == 0.92
    assert m["states"] == {"done": 1, "blocked": 1, "rejected": 1}
    text = metrics.render(m)
    assert "| build | 1 | 0 | 1 |" in text and "3.0 h" in text


def test_failures_table():
    text = metrics.render_failures(metrics.compute(ISSUES, PRS, LEDGERS),
                                   [{"issue": 3, "reason": "raw token on page"}])
    assert "| #2 | build | 1.1 | blocked | intent gap: midnight | ? |" in text
    assert "| #3 | approver | | rejected | raw token on page | ? |" in text
    assert "intent / spec / plan / gate / model" in text
