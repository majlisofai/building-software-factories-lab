import hashlib
import sys
from dataclasses import replace

import pytest

from forge import gates, ledger, worker

# Expected outcome per candidate, hashed as sha256("<candidate>:<first failing gate or ->").
# Learners diagnose candidates from gate reports, so the mapping is not spelled out here.
EXPECTED_FEAT_101 = {
    "good": "494c5b0bae61",
    "cand-1": "b30c7452126f",
    "cand-2": "31304b020b56",
    "cand-3": "56d91b4d5825",
    "cand-4": "0296cf71227f",
}


def _digest(candidate: str, record: dict) -> str:
    failed = next((n for n, g in record["gates"].items() if g["status"] in ("fail", "error")), "-")
    return hashlib.sha256(f"{candidate}:{failed}".encode()).hexdigest()[:12]


@pytest.mark.parametrize("candidate", sorted(EXPECTED_FEAT_101))
def test_feat_101_candidate_outcome(cfg, candidate):
    record = worker.run_task(cfg, "FEAT-101-T1", f"replay:{candidate}")
    assert record["verdict"] == ("accepted" if candidate == "good" else "rejected")
    assert _digest(candidate, record) == EXPECTED_FEAT_101[candidate]
    assert (cfg.reports / f"{record['run_id']}.md").exists()
    assert (cfg.transcripts / f"{record['run_id']}.log").exists()
    assert ledger.get(cfg.ledger_path, record["run_id"])["verdict"] == record["verdict"]


def test_fail_fast_skips_later_gates(cfg):
    record = worker.run_task(cfg, "FEAT-101-T1", "replay:cand-4")
    statuses = [g["status"] for g in record["gates"].values()]
    assert statuses[0] == "fail" and set(statuses[1:]) == {"skip"}


def test_holdout_hidden_from_worktree(cfg):
    record = worker.run_task(cfg, "FEAT-101-T1", "replay:good", gate=False)
    wt = worker.worktree_path(cfg, record["run_id"])
    assert not (wt / "tests" / "holdout").exists()
    assert (wt / "tests" / "acceptance").exists()
    assert "tests/holdout" not in worker.git.git(wt, "show", "--stat", "HEAD")


def test_replays_still_run_after_feature_is_merged(fresh_cfg):
    root = fresh_cfg.root
    if not (root / "rating" / "alerts.py").exists():  # simulate the Lab 05 merge
        worker.git.git(root, "apply", str(root / "replays" / "FEAT-101-T1" / "good.patch"))
        worker.git.git(root, "add", "-A")
        worker.git.git(root, "commit", "-q", "-m", "FEAT-101 merged")
    recorded = worker.REPLAY_BASE_RE.search(
        (root / "replays" / "FEAT-101-T1" / "good.patch").read_text()).group(1)
    for candidate in ("good", "cand-1"):
        record = worker.run_task(fresh_cfg, "FEAT-101-T1", f"replay:{candidate}")
        assert record["base"] == recorded
        assert _digest(candidate, record) == EXPECTED_FEAT_101[candidate]


def test_unknown_replay_is_error(cfg):
    record = worker.run_task(cfg, "FEAT-101-T1", "replay:does-not-exist")
    assert record["verdict"] == "error"


def test_agent_command_gets_prompt_and_budget_is_enforced(fresh_cfg):
    script = "import sys; open('PROMPT.txt','w').write(sys.argv[-1]); print('num_turns: 99')"
    agent = f"{sys.executable} -c \"{script}\""
    record = worker.run_task(fresh_cfg, "FEAT-101-T1", agent)
    assert record["verdict"] == "budget"
    assert record["turns"] == 99
    prompt = (worker.worktree_path(fresh_cfg, record["run_id"]) / "PROMPT.txt").read_text()
    assert "FEAT-101-T1" in prompt and "AGENTS.md" in prompt and "# FEAT-101: Allowance alerts" in prompt


def test_timeout_is_enforced(fresh_cfg):
    cfg = replace(fresh_cfg, timeout_s=1)
    record = worker.run_task(cfg, "FEAT-101-T1", f"{sys.executable} -c \"import time; time.sleep(5)\"")
    assert record["verdict"] == "budget"
    assert "timeout" in record["error"]


def test_task_with_own_acceptance_file_is_gated_on_it(fresh_cfg):
    from forge import specs

    specs.plan(fresh_cfg.root, "FEAT-102")
    worker.git.git(fresh_cfg.root, "add", "-A")
    worker.git.git(fresh_cfg.root, "commit", "-q", "--allow-empty", "-m", "plan FEAT-102")
    record = worker.run_task(fresh_cfg, "FEAT-102-T2", "replay:good")
    assert record["verdict"] == "accepted"
    assert "test_feat_102_t2.py" in record["gates"]["acceptance"]["reason"]


def test_secret_patterns():
    assert gates.SECRET_PATTERNS["AWS access key id"].search("key = AKIAABCDEFGHIJKLMNOP")
    assert not any(p.search("NOTIFY_URL = 'https://x.example'") for p in gates.SECRET_PATTERNS.values())


def test_added_and_removed_lines():
    diff = "--- a/x.py\n+++ b/x.py\n@@\n-def test_a():\n+def test_b():\n"
    assert gates.added_lines(diff) == [("x.py", "def test_b():")]
    assert gates.removed_lines(diff) == [("x.py", "def test_a():")]
