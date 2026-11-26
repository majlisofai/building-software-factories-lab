"""The whole pipeline in replay mode against the fake GitLab: issue -> pickup -> stages -> MR -> approver."""

import json
import subprocess

import pytest

from factory import config, evidence, ledger, lint, metrics, stages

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
    assert stages_run.count("build") == 6 and stages_run[-3:] == ["test", "evidence", "mr"]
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
    assert m["merged"] == 1 and m["stages"]["build"]["built"] == 6 and m["cost_total"] == 0.0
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
    for name in ("review-2.md", "review.md"):  # loop 1 is recorded as revise; every later loop says revise too
        rec = factory.root / f"recordings/NIM-1/review/{name}"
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
    rec.write_text(rec.read_text().replace("- covers: R4", "- covers: R99"))
    with pytest.raises(stages.StageFailed, match="specs lint"):
        stages.specs(job)
    assert json.loads((factory.root / f"adlc/{issue['iid']}/ledger.jsonl").read_text().splitlines()[-1])[
        "verdict"] == "fail"


def test_ticket_is_a_draft_until_the_requester_signs(factory, tmp_path):
    import argparse

    from factory.__main__ import cmd_ready, cmd_ticket

    intent = tmp_path / "intent.md"
    intent.write_text((factory.root / "recordings/NIM-1/intake/intent.md").read_text())
    assert cmd_ticket(factory.cfg, argparse.Namespace(path=str(intent))) == 0
    iid = factory.store.data["issues"][-1]["iid"]
    assert factory.store.issue(iid)["labels"] == [LABEL("draft")]
    assert stages.pickup(factory.cfg, factory.gl, None, start_pipeline=False) is None  # drafts are ignored
    assert cmd_ready(factory.cfg, argparse.Namespace(issue=iid)) == 0
    assert factory.store.issue(iid)["labels"] == [LABEL("ready")]
    # signed in the GitLab UI instead: adlc::ready added, adlc::draft left on; pickup clears both
    factory.gl.update_issue(iid, add=[LABEL("draft")])
    started = stages.pickup(factory.cfg, factory.gl, None, start_pipeline=False)
    assert started["iid"] == iid and factory.store.issue(iid)["labels"] == [LABEL("in-progress")]


def test_specs_lint_fix_round_replays_the_recorded_draft(factory):
    rec = factory.root / "recordings/NIM-1/specs"
    draft = (rec / "specs.md").read_text()
    m = __import__("re").search(r"/subscribers/(sub_[0-9a-f]+)", draft)
    if not m:
        pytest.skip("recording has no subscriber scenario")
    (rec / "specs-draft.md").write_text(draft.replace(m.group(1), m.group(1)[:-1]))
    issue = factory.ticket()
    started = stages.pickup(factory.cfg, factory.gl, None, start_pipeline=False)
    job = factory.job(issue["iid"], started["branch"])
    stages.specs(job)
    rec_ = ledger.read(factory.root, issue["iid"])[-1]
    assert rec_["verdict"] == "pass" and any("not in the sample data" in p for p in rec_["lint_fixed"])
    assert (factory.root / f"adlc/{issue['iid']}/specs-draft-1.md").exists()
    assert (factory.root / f"adlc/{issue['iid']}/prompts/specs-fix-1.md").exists()
    assert any("specs lint found" in n["body"] for n in factory.store.notes("Issue", issue["iid"]))


def test_metrics_collect_every_run_of_an_issue(factory, monkeypatch):
    from factory.__main__ import _collect

    iid, _ = run_to_mr(factory, monkeypatch)
    mr = factory.store.data["mrs"][0]
    factory.store.set_mr_state(mr["iid"], "closed", note="Bill shows a raw token.")
    stages.reconcile(factory.cfg, factory.gl)
    # the requester fixes the description and signs again: a second run on adlc/<iid>-...-r2 fails at specs
    factory.gl.update_issue(iid, add=[LABEL("ready")], remove=[LABEL("rejected")])
    subprocess.run(["git", "checkout", "-q", "-f", "main"], cwd=factory.root, check=True)
    started = stages.pickup(factory.cfg, factory.gl, None, start_pipeline=False)
    assert started["branch"].endswith("-r2")
    rec = factory.root / "recordings/NIM-1/specs/specs.md"
    rec.write_text(rec.read_text().replace("- covers: R4", "- covers: R99"))
    with pytest.raises(stages.StageFailed):
        stages.specs(factory.job(iid, started["branch"]))
    subprocess.run(["git", "checkout", "-q", "-f", "main"], cwd=factory.root, check=True)
    _, _, ledgers, rejections = _collect(factory.cfg, factory.gl)
    runs = ledgers[iid]
    assert [r["stage"] for r in runs].count("pickup") == 2
    assert any(r["stage"] == "specs" and r["verdict"] == "fail" for r in runs)
    assert any(r["stage"] == "mr" for r in runs)
    assert len(runs) == len({json.dumps(r, sort_keys=True) for r in runs})
    assert rejections == [{"issue": iid, "mr": mr["iid"], "reason": "Bill shows a raw token."}]


def test_review_warns_when_the_reviewer_shares_the_plan_model(factory):
    issue = factory.ticket()
    started = stages.pickup(factory.cfg, factory.gl, None, start_pipeline=False)
    same = factory.with_env(ADLC_MODEL_REVIEW="z-ai/glm-5.3")
    job = factory.job(issue["iid"], started["branch"], same)
    for name in ("specs", "plan", "review"):
        stages.RUNNERS[name](job)
    recs = ledger.read(factory.root, issue["iid"])
    review = [r for r in recs if r["stage"] == "review"][-1]
    assert review["verdict"] == "pass" and "not independent" in review["warnings"][0]
    assert not any("warnings" in r for r in recs if r["stage"] != "review")
    assert any("⚠️ ADLC · review" in n["body"] for n in factory.store.notes("Issue", issue["iid"]))
    stages.build(job)
    assert "warnings" not in ledger.read(factory.root, issue["iid"])[-1]


def test_specs_lint_command(factory, capsys):
    import argparse

    from factory.__main__ import cmd_specs_lint

    issue = factory.ticket()
    started = stages.pickup(factory.cfg, factory.gl, None, start_pipeline=False)
    job = factory.job(issue["iid"], started["branch"])
    stages.specs(job)
    assert cmd_specs_lint(factory.cfg, argparse.Namespace(issue=issue["iid"])) == 0
    assert capsys.readouterr().out.strip().endswith("specs.md: OK")
    spec = factory.root / f"adlc/{issue['iid']}/specs.md"
    first_test = lint.stories(spec.read_text())[0].test
    (factory.root / first_test).unlink()
    assert cmd_specs_lint(factory.cfg, argparse.Namespace(issue=issue["iid"])) == 1
    out = capsys.readouterr().out
    assert f"  - story 1.1: acceptance test {first_test} not found" in out and "specs.md: 1 problem(s)" in out


def test_a_retried_stage_puts_a_blocked_issue_back_in_progress(factory):
    issue = factory.ticket()
    started = stages.pickup(factory.cfg, factory.gl, None, start_pipeline=False)
    factory.gl.update_issue(issue["iid"], add=[LABEL("blocked")], remove=[LABEL("in-progress")])
    job = factory.job(issue["iid"], started["branch"])
    stages.run(job, "specs")
    labels = factory.store.issue(issue["iid"])["labels"]
    assert LABEL("in-progress") in labels and LABEL("blocked") not in labels


def test_a_retried_plan_job_keeps_finished_work(factory, monkeypatch):
    """Real mode, with the agent stubbed: architecture and the first plan survive a failed run."""
    import shutil

    issue = factory.ticket()
    started = stages.pickup(factory.cfg, factory.gl, None, start_pipeline=False)
    stages.specs(factory.job(issue["iid"], started["branch"]))
    job = factory.job(issue["iid"], started["branch"], factory.with_env(ADLC_AGENT="claude"))
    rec = factory.root / "recordings/NIM-1/plan"
    shutil.copyfile(rec / "architecture.md", factory.root / f"adlc/{issue['iid']}/architecture.md")
    items = stages.specs_stories(job)
    calls = []
    monkeypatch.setattr(stages, "_bmad_plan_ready", lambda j, story: story == items[0].id)
    monkeypatch.setattr(stages, "call_agent", lambda j, stage, prompt, name=None, **kw: calls.append(name or prompt))

    def export(j, its):
        for s in its:
            dest = j.art(f"plans/{s.id}.md")
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(rec / f"plans/{s.id}.md", dest)

    monkeypatch.setattr(stages, "_export_plans", export)
    stages.plan(job)
    assert calls == [f"plan-{s.id}" for s in items[1:]]
    assert ledger.read(factory.root, issue["iid"])[-1]["kept"] == ["architecture", items[0].id]
