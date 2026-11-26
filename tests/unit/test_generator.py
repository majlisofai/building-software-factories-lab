import json
import re
from collections import Counter

from generator.__main__ import main


def run(tmp_path, name, seed=42):
    out = tmp_path / name
    main(["--seed", str(seed), "--days", "3", "--out", str(out)])
    return out


def test_same_seed_same_bytes(tmp_path):
    a, b = run(tmp_path, "a"), run(tmp_path, "b")
    files = sorted(p.name for p in a.iterdir())
    assert files == sorted(p.name for p in b.iterdir())
    assert all((a / f).read_bytes() == (b / f).read_bytes() for f in files)


def test_other_seed_differs(tmp_path):
    a, b = run(tmp_path, "a"), run(tmp_path, "b", seed=7)
    assert (a / "usage-2026-03-02.jsonl").read_bytes() != (b / "usage-2026-03-02.jsonl").read_bytes()


def test_schema_and_anomaly_rates(tmp_path):
    out = run(tmp_path, "a")
    truth = json.loads((out / "ground-truth.json").read_text())
    rows = [json.loads(line) for p in sorted(out.glob("usage-*.jsonl")) for line in p.open()]
    assert len(rows) == truth["total_events"]
    assert len({r["subscriber"] for r in rows}) == 500
    assert all(re.fullmatch(r"sub_[0-9a-f]{10}", r["subscriber"]) for r in rows)
    assert {r["type"] for r in rows} == {"data", "voice", "sms"}

    base = truth["base_events"]
    counts = truth["anomaly_counts"]
    assert counts["duplicate_event_id"] == round(0.01 * base)
    for name in ("negative_quantity", "unknown_plan", "out_of_order_started_at"):
        assert counts[name] == round(0.005 * base)

    dup_ids = [i for i, n in Counter(r["event_id"] for r in rows).items() if n > 1]
    assert sorted(dup_ids) == sorted(truth["anomalies"]["duplicate_event_id"])
    neg = {r["event_id"] for r in rows if r["quantity"] < 0}
    assert neg == set(truth["anomalies"]["negative_quantity"])
    unknown = {r["event_id"] for r in rows if r["plan"] not in {"S", "M", "L", "UNL"}}
    assert unknown == set(truth["anomalies"]["unknown_plan"])


def test_out_of_order_events_are_earlier_than_predecessor(tmp_path):
    out = run(tmp_path, "a")
    truth = json.loads((out / "ground-truth.json").read_text())
    flagged = set(truth["anomalies"]["out_of_order_started_at"])
    found = set()
    for p in out.glob("usage-*.jsonl"):
        rows = [json.loads(line) for line in p.open()]
        latest = ""
        for r in rows:
            if r["started_at"] < latest:
                found.add(r["event_id"])
            latest = max(latest, r["started_at"])
    # A shifted event lands before its file predecessor unless it was already among the first.
    assert len(flagged & found) >= 0.9 * len(flagged)
