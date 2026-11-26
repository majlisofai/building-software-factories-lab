"""The whole pipeline in replay mode against the fake GitLab: issue -> pickup -> stages -> MR -> approver."""

import json
import subprocess

import pytest

from factory import config, evidence, ledger, metrics, stages

LABEL = config.label


def run_to_mr(f, monkeypatch):
    issue = f.ticket()
    started = stages.pickup(f.cfg, f.gl, None, start_pipeline=False)
    assert started["branch"].startswith(f"adlc/{issue['iid']}-")
    job = f.job(issue["iid"], started["branch"])

    def fake_shots(base, paths, out_dir, names=None):
        out_dir.mkdir(parents=True, exist_ok=True)
        shots = []
        for i, page in enumerate(paths, 1):
            png = out_dir / evidence.screenshot_name(i, page, names[i - 1] if names else None)
            png.write_bytes(b"\x89PNG\r\n\x1a\n")
            shots.append((page, png, "page"))
        return shots

    monkeypatch.setattr(evidence, "screenshots", fake_shots)
    for name in stages.STAGES:
        stages.RUNNERS[name](job)
    return issue["iid"], job


def test_pipeline_end_to_end_and_approval(factory, monkeypatch):
    iid, job = run_to_mr(factory, monkeypatch)
    root, store = factory.root, factory.store
    for name in ("intent.md", "specs.md", "architecture.md", "plan.md", "review.md", "gates.md", "test.md",
                 "evidence.md", "code-review.md", "mr.md", "ledger.jsonl"):
        assert (root / f"adlc/{iid}/{name}").exists(), name
    shots = sorted(p.name for p in (root / f"adlc/{iid}/screenshots").glob("*.png"))
    rows = json.loads((root / f"adlc/{iid}/evidence.json").read_text())
    assert shots and len(shots) == len(rows) and shots[0].startswith("01-")
    assert all(r["look_for"] for r in rows)
    stages_run = [r["stage"] for r in ledger.read(root, iid)]
    assert stages_run[:4] == ["pickup", "specs", "plan", "review"]
    assert stages_run.count("build") == 5 and stages_run[-3:] == ["test", "evidence", "mr"]
    issue = store.issue(iid)
    assert LABEL("in-review") in issue["labels"] and LABEL("in-progress") not in issue["labels"]
    mr = store.data["mrs"][0]
    assert mr["source_branch"] == job.branch and f"Closes #{iid}" in mr["description"]
    assert "/uploads/" in mr["description"] and "gates.md" in mr["description"]
    assert any("Code review" in n["body"] for n in store.notes("MergeRequest", mr["iid"]))
    comments = [n["body"] for n in store.notes("Issue", iid)]
    for stage in ("pickup", "specs", "plan", "review", "build", "test", "evidence", "mr"):
        assert any(f"ADLC · {stage}" in c for c in comments), stage
    # every stage commit is on the branch; acceptance tests frozen at the specs commit
    log = subprocess.run(["git", "log", "--format=%s"], cwd=root, capture_output=True, text=True).stdout
    assert "adlc(specs)" in log and "adlc(mr)" in log
    # the approver merges: reconcile labels the issue done and closes it
    store.set_mr_state(mr["iid"], "merged")
    assert stages.reconcile(factory.cfg, factory.gl) == [f"#{iid} done"]
    issue = store.issue(iid)
    assert LABEL("done") in issue["labels"] and issue["state"] == "closed"
    m = metrics.compute([issue], {iid: store.mr(mr["iid"])}, {iid: ledger.read(root, iid)})
    assert m["merged"] == 1 and m["stages"]["build"]["built"] == 5 and m["cost_total"] == 0.0
    assert "Lead time issue → merge" in metrics.render(m)


def test_rejected_mr_records_reason(factory, monkeypatch):
    iid, _ = run_to_mr(factory, monkeypatch)
    mr = factory.store.data["mrs"][0]
    factory.store.set_mr_state(mr["iid"], "closed", note="Bill export shows the raw token in one place.")
    assert stages.reconcile(factory.cfg, factory.gl) == [f"#{iid} rejected"]
    issue = factory.store.issue(iid)
    assert LABEL("rejected") in issue["labels"]
    assert any("raw token" in n["body"] for n in factory.store.notes("Issue", iid))


def test_pickup_noop_without_ready_issue(factory, capsys):
    assert stages.pickup(factory.cfg, factory.gl, None, start_pipeline=False) is None
    assert "nothing to do" in capsys.readouterr().out


def test_pickup_blocks_an_intent_that_does_not_lint(factory):
    factory.gl.ensure_labels({n: c for n, c in config.LABELS.values()})
    bad = factory.gl.create_issue("Vague", "# Vague\n\n## Problem\nTODO\n", [LABEL("ready")])
    assert stages.pickup(factory.cfg, factory.gl, None, start_pipeline=False) is None
    assert LABEL("blocked") in factory.store.issue(bad["iid"])["labels"]


def test_pickup_starts_pipeline_with_issue_variable(factory):
    issue = factory.ticket()
    bare = factory.root.parent / "remote.git"
    subprocess.run(["git", "init", "-q", "--bare", str(bare)], check=True)
    subprocess.run(["git", "-C", str(bare), "config", "receive.advertisePushOptions", "true"], check=True)
    started = stages.pickup(factory.cfg, factory.gl, str(bare), start_pipeline=True)
    p = factory.store.data["pipelines"][0]
    assert p["ref"] == started["branch"]
    assert p["variables"] == [{"key": "ADLC_ISSUE_IID", "value": str(issue["iid"])}]
    heads = subprocess.run(["git", "ls-remote", "--heads", str(bare)], capture_output=True, text=True).stdout
    assert started["branch"] in heads


def test_review_revise_loops_then_fails(factory, monkeypatch):
    issue = factory.ticket()
    started = stages.pickup(factory.cfg, factory.gl, None, start_pipeline=False)
    job = factory.job(issue["iid"], started["branch"])
    stages.specs(job)
    stages.plan(job)
    rec = factory.root / "recordings/NIM-1/review/review.md"
    rec.write_text(rec.read_text().replace("Verdict: approve", "Verdict: revise"))
    with pytest.raises(stages.StageFailed, match="revise after 2 revise loop"):
        stages.review(job)
    last = ledger.read(factory.root, issue["iid"])[-1]
    assert last["stage"] == "review" and last["verdict"] == "fail" and last["loops"] == 2
    assert LABEL("blocked") in factory.store.issue(issue["iid"])["labels"]


def test_specs_lint_failure_stops_the_line(factory):
    issue = factory.ticket()
    started = stages.pickup(factory.cfg, factory.gl, None, start_pipeline=False)
    job = factory.job(issue["iid"], started["branch"])
    rec = factory.root / "recordings/NIM-1/specs/specs.md"
    rec.write_text(rec.read_text().replace("- covers: R5", "- covers: R99"))
    with pytest.raises(stages.StageFailed, match="specs lint"):
        stages.specs(job)
    assert json.loads((factory.root / f"adlc/{issue['iid']}/ledger.jsonl").read_text().splitlines()[-1])[
        "verdict"] == "fail"
