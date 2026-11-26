"""Build replay candidates for story 1.1 and check the test job's outcome for each.

Expected outcomes are hashed as sha256("<candidate>:<first failing gate, 'blocked', or '-'>"), so this
file does not tell learners which candidate carries which defect.
"""

import hashlib
import subprocess

import pytest

from factory import gates, ledger, stages

EXPECTED = {
    "good": "494c5b0bae61",
    "cand-1": "cec4d863d7da",
    "cand-2": "29fda3b1e7d0",
    "cand-3": "f01b5c79731d",
    "cand-4": "80ac5d99bb5b",
    "cand-5": "f88286b67433",
    "cand-6": "a8c29ad62c3a",
    "cand-7": "667e1f154147",
}


def outcome(f, candidate: str) -> str:
    subprocess.run(["git", "checkout", "-q", "-f", "-B", f.branch, f.reviewed_sha], cwd=f.root, check=True)
    job = f.job(f.iid, f.branch, f.with_env(ADLC_REPLAY_CANDIDATE=candidate))
    try:
        stages.build(job)
    except stages.StageFailed:
        rec = ledger.read(f.root, f.iid)[-1]
        return "blocked" if rec["verdict"] == "blocked" else f"build-{rec['verdict']}"
    try:
        stages.test(job)
    except stages.StageFailed:
        return ledger.read(f.root, f.iid)[-1]["gate"]
    return "-"


@pytest.mark.parametrize("candidate", sorted(EXPECTED))
def test_candidate_outcome(reviewed, candidate):
    got = outcome(reviewed, candidate)
    assert hashlib.sha256(f"{candidate}:{got}".encode()).hexdigest()[:12] == EXPECTED[candidate], got


def test_holdout_hidden_during_build_and_restored(reviewed):
    subprocess.run(["git", "checkout", "-q", "-f", "-B", reviewed.branch, reviewed.reviewed_sha],
                   cwd=reviewed.root, check=True)
    seen = {}
    real_apply = stages.replay.apply

    def spy(p, workdir):
        seen["holdout"] = (workdir / "tests" / "holdout").exists() and any((workdir / "tests" / "holdout").iterdir())
        return real_apply(p, workdir)

    stages.replay.apply = spy
    try:
        stages.build(reviewed.job(reviewed.iid, reviewed.branch))
    finally:
        stages.replay.apply = real_apply
    assert seen["holdout"] is False
    assert (reviewed.root / "tests/holdout/test_story_1_1_holdout.py").exists()
    show = subprocess.run(["git", "show", "--stat", "HEAD~1"], cwd=reviewed.root, capture_output=True, text=True)
    assert "tests/holdout" not in show.stdout


def test_gate_junit_and_report():
    results = [gates.GateResult("lint", "pass", "ok"), gates.GateResult("unit", "fail", "1 failed", "E assert"),
               gates.GateResult("acceptance", "skip", "skipped after an earlier failure")]
    xml = gates.junit_xml(results)
    assert 'tests="3" failures="1"' in xml and "<skipped" in xml and "E assert" in xml
    assert "**Verdict: FAIL**" in gates.report_md(results, "x")
