"""Replay lifecycle against the GitHub fake: issue, stages, pull request, and approval."""

import json
import subprocess

import pytest

from factory import config, evidence, ledger, lint, metrics, repo, stages
from factory.github import GitHubError

LABEL = config.label


def run_to_pr(factory, monkeypatch):
    issue = factory.ticket()
    started = stages.pickup(factory.cfg, factory.gh, None, start_workflow=False)
    assert started["branch"].startswith(f"adlc/{issue['number']}-")
    job = factory.job(issue["number"], started["branch"])

    def fake_shots(base, paths, out_dir, names=None):
        out_dir.mkdir(parents=True, exist_ok=True)
        shots = []
        for index, page in enumerate(paths, 1):
            png = out_dir / evidence.screenshot_name(index, page, names[index - 1] if names else None)
            png.write_bytes(b"\x89PNG\r\n\x1a\n")
            shots.append((page, png, "page"))
        return shots

    monkeypatch.setattr(evidence, "screenshots", fake_shots)
    for name in stages.STAGES:
        if name == "pr":
            job.remote = "unused"
            monkeypatch.setattr(repo, "push", lambda *args: None)
        stages.RUNNERS[name](job)
    return issue["number"], job


def test_pipeline_end_to_end_and_approval(factory, monkeypatch):
    number, job = run_to_pr(factory, monkeypatch)
    root, store = factory.root, factory.store
    for name in ("intent.md", "specs.md", "architecture.md", "plan.md", "review.md", "gates.md",
                 "test.md", "evidence.md", "code-review.md", "pr.md", "ledger.jsonl"):
        assert (root / f"adlc/{number}/{name}").exists(), name
    shots = sorted(path.name for path in (root / f"adlc/{number}/screenshots").glob("*.png"))
    rows = json.loads((root / f"adlc/{number}/evidence.json").read_text())
    assert shots and len(shots) == len(rows) and shots[0].startswith("01-")
    assert all(row["look_for"] for row in rows)
    stage_names = [record["stage"] for record in ledger.read(root, number)]
    assert stage_names[:4] == ["pickup", "specs", "plan", "review"]
    assert stage_names.count("build") == 6 and stage_names[-3:] == ["test", "evidence", "pr"]
    issue = store.issue(number)
    assert LABEL("in-review") in issue["labels"] and LABEL("in-progress") not in issue["labels"]
    pull = store.data["pulls"][0]
    assert pull["head"]["ref"] == job.branch and f"Closes #{number}" in pull["body"]
    assert "/blob/" in pull["body"] and "gates.md" in pull["body"]
    assert any("Code review" in comment["body"] for comment in store.comments(pull["number"]))
    comments = [comment["body"] for comment in store.comments(number)]
    for stage in ("pickup", "specs", "plan", "review", "build", "test", "evidence", "pr"):
        assert any(f"ADLC · {stage}" in body for body in comments), stage
    log = subprocess.run(["git", "log", "--format=%s"], cwd=root, capture_output=True, text=True).stdout
    assert "adlc(specs)" in log and "adlc(pr)" in log
    check = store.data["runs"][-1]
    assert check["name"] == "exact-head.yml"
    assert check["inputs"]["expected_sha"] == repo.head(root)
    store.set_pr_state(pull["number"], "merged")
    assert stages.reconcile(factory.cfg, factory.gh) == [f"#{number} done"]
    issue = store.issue(number)
    assert LABEL("done") in issue["labels"] and issue["state"] == "closed"
    result = metrics.compute([issue], {number: store.pr(pull["number"])},
                             {number: ledger.read(root, number)})
    assert result["merged"] == 1 and result["stages"]["build"]["built"] == 6
    assert result["cost_total"] == 0.0
    assert "Lead time issue → merge" in metrics.render(result)


def test_rejected_pr_records_reason(factory, monkeypatch):
    number, _ = run_to_pr(factory, monkeypatch)
    pull = factory.store.data["pulls"][0]
    factory.store.set_pr_state(pull["number"], "closed",
                               comment="Bill export shows the raw token in one place.")
    assert stages.reconcile(factory.cfg, factory.gh) == [f"#{number} rejected"]
    issue = factory.store.issue(number)
    assert LABEL("rejected") in issue["labels"]
    assert any("raw token" in comment["body"] for comment in factory.store.comments(number))

def test_reconcile_leaves_open_pull_request_unchanged(factory, monkeypatch):
    number, _ = run_to_pr(factory, monkeypatch)
    assert stages.reconcile(factory.cfg, factory.gh) == []
    issue = factory.store.issue(number)
    assert issue["state"] == "open" and LABEL("in-review") in issue["labels"]


def test_pickup_noop_without_ready_issue(factory, capsys):
    assert stages.pickup(factory.cfg, factory.gh, None, start_workflow=False) is None
    assert "nothing to do" in capsys.readouterr().out


def test_pickup_blocks_an_intent_that_does_not_lint(factory):
    factory.gh.ensure_labels({name: color for name, color in config.LABELS.values()})
    bad = factory.gh.create_issue("Vague", "# Vague\n\n## Problem\nTODO\n", [LABEL("ready")])
    assert stages.pickup(factory.cfg, factory.gh, None, start_workflow=False) is None
    assert LABEL("blocked") in factory.store.issue(bad["number"])["labels"]

def test_explicit_pickup_ignores_nonready_and_missing_issues(factory):
    draft = factory.gh.create_issue("Draft", "not ready", [LABEL("draft")])
    assert stages.pickup(factory.cfg, factory.gh, None, start_workflow=False,
                         number=draft["number"]) is None
    assert stages.pickup(factory.cfg, factory.gh, None, start_workflow=False, number=999) is None
    assert not repo.git(factory.root, "branch", "--list", f"adlc/{draft['number']}-*").strip()


def test_pickup_dispatches_workflow_with_issue_input(factory):
    issue = factory.ticket()
    bare = factory.root.parent / "remote.git"
    subprocess.run(["git", "init", "-q", "--bare", str(bare)], check=True)
    started = stages.pickup(factory.cfg, factory.gh, str(bare), start_workflow=True)
    assert len(factory.store.data["runs"]) == 1  # the branch push itself triggered no workflow
    run = factory.store.data["runs"][0]
    assert run["head_branch"] == started["branch"]
    assert run["inputs"] == {"issue": str(issue["number"]), "branch": started["branch"]}
    heads = subprocess.run(["git", "ls-remote", "--heads", str(bare)],
                           capture_output=True, text=True).stdout
    assert started["branch"] in heads


def test_pickup_dispatch_failure_commits_failure_and_blocks_issue(factory, monkeypatch):
    issue = factory.ticket()
    bare = factory.root.parent / "rejected-dispatch.git"
    subprocess.run(["git", "init", "-q", "--bare", str(bare)], check=True)

    def reject_dispatch(*args, **kwargs):
        raise GitHubError(403, "dispatch denied")

    monkeypatch.setattr(factory.gh, "dispatch_workflow", reject_dispatch)
    with pytest.raises(stages.StageFailed, match="dispatch denied"):
        stages.pickup(factory.cfg, factory.gh, str(bare), start_workflow=True)
    branch = repo.git(factory.root, "branch", "--list", "--format=%(refname:short)",
                      f"adlc/{issue['number']}-*").strip()
    remote_ledger = subprocess.run(
        ["git", f"--git-dir={bare}", "show", f"{branch}:adlc/{issue['number']}/ledger.jsonl"],
        check=True, capture_output=True, text=True,
    ).stdout
    assert json.loads(remote_ledger.splitlines()[-1])["verdict"] == "fail"
    assert LABEL("blocked") in factory.store.issue(issue["number"])["labels"]
    assert any("dispatch denied" in item["body"] for item in factory.store.comments(issue["number"]))


def test_pr_api_failure_commits_failure_and_blocks_issue(factory, monkeypatch):
    issue = factory.ticket()
    started = stages.pickup(factory.cfg, factory.gh, None, start_workflow=False)
    job = factory.job(issue["number"], started["branch"])

    def reject_pull(*args, **kwargs):
        raise GitHubError(403, "pull denied")

    monkeypatch.setattr(job.gh, "find_pr", reject_pull)
    with pytest.raises(stages.StageFailed, match="pull denied"):
        stages.pr(job)
    last = ledger.read(factory.root, issue["number"])[-1]
    assert last["stage"] == "pr" and last["verdict"] == "fail"
    labels = factory.store.issue(issue["number"])["labels"]
    assert LABEL("blocked") in labels and LABEL("in-review") not in labels


def test_exact_head_dispatch_failure_blocks_instead_of_reviewing(factory, monkeypatch):
    issue = factory.ticket()
    started = stages.pickup(factory.cfg, factory.gh, None, start_workflow=False)
    job = factory.job(issue["number"], started["branch"])
    job.remote = "unused"
    monkeypatch.setattr(repo, "push", lambda *args: None)

    def reject_dispatch(*args, **kwargs):
        raise GitHubError(403, "head check denied")

    monkeypatch.setattr(job.gh, "dispatch_workflow", reject_dispatch)
    with pytest.raises(stages.StageFailed, match="head check denied"):
        stages.pr(job)
    last = ledger.read(factory.root, issue["number"])[-1]
    assert last["stage"] == "pr" and last["verdict"] == "fail"
    labels = factory.store.issue(issue["number"])["labels"]
    assert LABEL("blocked") in labels and LABEL("in-review") not in labels


def test_review_revise_loops_then_fails(factory, monkeypatch):
    issue = factory.ticket()
    started = stages.pickup(factory.cfg, factory.gh, None, start_workflow=False)
    job = factory.job(issue["number"], started["branch"])
    stages.specs(job)
    stages.plan(job)
    for name in ("review-2.md", "review.md"):
        recording = factory.root / f"recordings/NIM-1/review/{name}"
        recording.write_text(recording.read_text().replace("Verdict: approve", "Verdict: revise"))
    with pytest.raises(stages.StageFailed, match="revise after 2 revise loop"):
        stages.review(job)
    last = ledger.read(factory.root, issue["number"])[-1]
    assert last["stage"] == "review" and last["verdict"] == "fail" and last["loops"] == 2
    assert LABEL("blocked") in factory.store.issue(issue["number"])["labels"]


def test_specs_lint_failure_stops_the_line(factory):
    issue = factory.ticket()
    started = stages.pickup(factory.cfg, factory.gh, None, start_workflow=False)
    job = factory.job(issue["number"], started["branch"])
    recording = factory.root / "recordings/NIM-1/specs/specs.md"
    recording.write_text(recording.read_text().replace("- covers: R4", "- covers: R99"))
    with pytest.raises(stages.StageFailed, match="specs lint"):
        stages.specs(job)
    path = factory.root / f"adlc/{issue['number']}/ledger.jsonl"
    assert json.loads(path.read_text().splitlines()[-1])["verdict"] == "fail"
    assert any("ADLC · specs" in item["body"] for item in factory.store.comments(issue["number"]))
    assert LABEL("blocked") in factory.store.issue(issue["number"])["labels"]
    committed = repo.git(factory.root, "show", f"{started['branch']}:adlc/{issue['number']}/ledger.jsonl")
    assert '"stage": "specs"' in committed and '"verdict": "fail"' in committed


def test_ticket_is_a_draft_until_the_requester_signs(factory, tmp_path):
    import argparse

    from factory.__main__ import cmd_ready, cmd_ticket

    intent = tmp_path / "intent.md"
    intent.write_text((factory.root / "recordings/NIM-1/intake/intent.md").read_text())
    assert cmd_ticket(factory.cfg, argparse.Namespace(path=str(intent))) == 0
    number = factory.store.data["issues"][-1]["number"]
    assert factory.store.issue(number)["labels"] == [LABEL("draft")]
    assert stages.pickup(factory.cfg, factory.gh, None, start_workflow=False) is None
    assert cmd_ready(factory.cfg, argparse.Namespace(issue=number)) == 0
    assert factory.store.issue(number)["labels"] == [LABEL("ready")]
    factory.gh.update_issue(number, add=[LABEL("draft")])
    started = stages.pickup(factory.cfg, factory.gh, None, start_workflow=False)
    assert started["number"] == number
    assert factory.store.issue(number)["labels"] == [LABEL("in-progress")]


def test_specs_lint_fix_round_replays_the_recorded_draft(factory):
    recording = factory.root / "recordings/NIM-1/specs"
    draft = (recording / "specs.md").read_text()
    match = __import__("re").search(r"/subscribers/(sub_[0-9a-f]+)", draft)
    if not match:
        pytest.skip("recording has no subscriber scenario")
    (recording / "specs-draft.md").write_text(draft.replace(match.group(1), match.group(1)[:-1]))
    issue = factory.ticket()
    started = stages.pickup(factory.cfg, factory.gh, None, start_workflow=False)
    job = factory.job(issue["number"], started["branch"])
    stages.specs(job)
    record = ledger.read(factory.root, issue["number"])[-1]
    assert record["verdict"] == "pass"
    assert any("not in the sample data" in problem for problem in record["lint_fixed"])
    assert (factory.root / f"adlc/{issue['number']}/specs-draft-1.md").exists()
    assert (factory.root / f"adlc/{issue['number']}/prompts/specs-fix-1.md").exists()
    assert any("specs lint found" in item["body"] for item in factory.store.comments(issue["number"]))


def test_metrics_collect_every_run_of_an_issue(factory, monkeypatch):
    from factory.__main__ import _collect

    number, _ = run_to_pr(factory, monkeypatch)
    pull = factory.store.data["pulls"][0]
    factory.store.set_pr_state(pull["number"], "closed", comment="Bill shows a raw token.")
    stages.reconcile(factory.cfg, factory.gh)
    factory.gh.update_issue(number, add=[LABEL("ready")], remove=[LABEL("rejected")])
    subprocess.run(["git", "checkout", "-q", "-f", "main"], cwd=factory.root, check=True)
    started = stages.pickup(factory.cfg, factory.gh, None, start_workflow=False)
    assert started["branch"].endswith("-r2")
    recording = factory.root / "recordings/NIM-1/specs/specs.md"
    recording.write_text(recording.read_text().replace("- covers: R4", "- covers: R99"))
    with pytest.raises(stages.StageFailed):
        stages.specs(factory.job(number, started["branch"]))
    subprocess.run(["git", "checkout", "-q", "-f", "main"], cwd=factory.root, check=True)
    _, _, ledgers, rejections = _collect(factory.cfg, factory.gh)
    runs = ledgers[number]
    assert [record["stage"] for record in runs].count("pickup") == 2
    assert any(record["stage"] == "specs" and record["verdict"] == "fail" for record in runs)
    assert any(record["stage"] == "pr" for record in runs)
    assert len(runs) == len({json.dumps(record, sort_keys=True) for record in runs})
    assert rejections == [{"issue": number, "pr": pull["number"], "reason": "Bill shows a raw token."}]


def test_review_warns_when_the_reviewer_shares_the_plan_model(factory):
    issue = factory.ticket()
    started = stages.pickup(factory.cfg, factory.gh, None, start_workflow=False)
    same = factory.with_env(ADLC_MODEL_REVIEW="z-ai/glm-5.3")
    job = factory.job(issue["number"], started["branch"], same)
    for name in ("specs", "plan", "review"):
        stages.RUNNERS[name](job)
    records = ledger.read(factory.root, issue["number"])
    review = [record for record in records if record["stage"] == "review"][-1]
    assert review["verdict"] == "pass" and "not independent" in review["warnings"][0]
    assert not any("warnings" in record for record in records if record["stage"] != "review")
    assert any("⚠️ ADLC · review" in item["body"] for item in factory.store.comments(issue["number"]))
    stages.build(job)
    assert "warnings" not in ledger.read(factory.root, issue["number"])[-1]


def test_specs_lint_command(factory, capsys):
    import argparse

    from factory.__main__ import cmd_specs_lint

    issue = factory.ticket()
    started = stages.pickup(factory.cfg, factory.gh, None, start_workflow=False)
    job = factory.job(issue["number"], started["branch"])
    stages.specs(job)
    assert cmd_specs_lint(factory.cfg, argparse.Namespace(issue=issue["number"])) == 0
    assert capsys.readouterr().out.strip().endswith("specs.md: OK")
    spec = factory.root / f"adlc/{issue['number']}/specs.md"
    first_test = lint.stories(spec.read_text())[0].test
    (factory.root / first_test).unlink()
    assert cmd_specs_lint(factory.cfg, argparse.Namespace(issue=issue["number"])) == 1
    output = capsys.readouterr().out
    assert f"  - story 1.1: acceptance test {first_test} not found" in output
    assert "specs.md: 1 problem(s)" in output


def test_a_retried_stage_puts_a_blocked_issue_back_in_progress(factory):
    issue = factory.ticket()
    started = stages.pickup(factory.cfg, factory.gh, None, start_workflow=False)
    factory.gh.update_issue(issue["number"], add=[LABEL("blocked")], remove=[LABEL("in-progress")])
    job = factory.job(issue["number"], started["branch"])
    stages.run(job, "specs")
    labels = factory.store.issue(issue["number"])["labels"]
    assert LABEL("in-progress") in labels and LABEL("blocked") not in labels


def test_a_retried_plan_job_keeps_finished_work(factory, monkeypatch):
    """Real mode with a stubbed agent keeps completed architecture and plan work."""
    import shutil

    issue = factory.ticket()
    started = stages.pickup(factory.cfg, factory.gh, None, start_workflow=False)
    stages.specs(factory.job(issue["number"], started["branch"]))
    job = factory.job(issue["number"], started["branch"], factory.with_env(ADLC_AGENT="claude"))
    recording = factory.root / "recordings/NIM-1/plan"
    shutil.copyfile(recording / "architecture.md",
                    factory.root / f"adlc/{issue['number']}/architecture.md")
    items = stages.specs_stories(job)
    calls = []
    monkeypatch.setattr(stages, "_bmad_plan_ready", lambda current, story: story == items[0].id)
    monkeypatch.setattr(stages, "call_agent",
                        lambda current, stage, prompt, name=None, **kwargs: calls.append(name or prompt))

    def export(current, stories):
        for story in stories:
            destination = current.art(f"plans/{story.id}.md")
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(recording / f"plans/{story.id}.md", destination)

    monkeypatch.setattr(stages, "_export_plans", export)
    stages.plan(job)
    assert calls == [f"plan-{story.id}" for story in items[1:]]
    assert ledger.read(factory.root, issue["number"])[-1]["kept"] == ["architecture", items[0].id]
