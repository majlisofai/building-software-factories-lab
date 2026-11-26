"""Pipeline stages. Each CI job calls one of these through `python -m factory stage <name>`.

Every stage reads the issue branch, does its work (an agent call, or the recorded run in replay
mode), writes its artefact under adlc/<iid>/, appends a ledger record, commits and pushes (with
`ci.skip`), and comments on the issue. A failing stage records why, labels the issue
adlc::blocked, comments, and exits non-zero so the pipeline stops there.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from factory import agent, evidence, gates, junit, ledger, lint, replay, repo
from factory.config import LABELS, Config, label
from factory.gitlab import GitLab, GitLabError

MARK = "<!-- adlc -->"
STAGES = ("specs", "plan", "review", "build", "test", "evidence", "mr")
TICKETS_PY = "_bmad/method/scripts/tickets.py"


class StageFailed(RuntimeError):
    pass


@dataclass
class Job:
    cfg: Config
    gl: GitLab
    iid: int
    issue: dict
    branch: str
    remote: str | None              # push URL; None = do not push (offline or --no-push)
    costs: list[float] = field(default_factory=list)
    models: list[str] = field(default_factory=list)
    turns: int = 0
    stage: str = ""
    warnings: list[str] = field(default_factory=list)  # added to every ledger record of this job

    @property
    def root(self) -> Path:
        return self.cfg.root

    def rel(self, name: str = "") -> str:
        return f"adlc/{self.iid}" + (f"/{name}" if name else "")

    def art(self, name: str) -> Path:
        return self.root / self.rel(name)

    def link(self, name: str, text: str | None = None) -> str:
        return f"[{text or name}]({self.gl.blob_url(self.branch, self.rel(name))})"

    @property
    def mode(self) -> str:
        """claude or replay; ADLC_AGENT_<STAGE> overrides ADLC_AGENT for one stage."""
        return self.cfg.mode(self.stage)

    @property
    def replay(self) -> bool:
        return self.mode == "replay"


# --- shared helpers -----------------------------------------------------------------------------


def job_links(cfg: Config) -> str:
    url = cfg.env.get("CI_JOB_URL")
    return f" · [job]({url})" if url else ""


def comment(job: Job, stage: str, icon: str, text: str) -> None:
    job.gl.comment_issue(job.iid, f"{MARK}\n**{icon} ADLC · {stage}** — {text}{job_links(job.cfg)}")


def record(job: Job, stage: str, verdict: str, started: float, **extra: Any) -> dict:
    seconds = round(time.monotonic() - started, 1)
    ended = datetime.now(timezone.utc)
    rec = {"issue": job.iid, "stage": stage, "verdict": verdict, "agent": job.mode,
           "started_at": (ended - timedelta(seconds=seconds)).isoformat(timespec="seconds"),
           "ended_at": ended.isoformat(timespec="seconds"), "seconds": seconds,
           "pipeline": job.cfg.env.get("CI_PIPELINE_ID"), "job": job.cfg.env.get("CI_JOB_ID"),
           "cost_usd": round(sum(job.costs), 6) if job.costs else (0.0 if job.replay else None),
           "models": sorted(set(job.models)), "turns": job.turns or None, **extra}
    if job.warnings:
        rec["warnings"] = list(job.warnings)
    if job.replay:
        rec["recording"] = job.cfg.scenario
    return ledger.append(job.root, job.iid, rec)


def save(job: Job, message: str) -> str | None:
    sha = repo.commit(job.root, message)
    if job.remote:
        repo.push(job.root, job.remote, job.branch)
    return sha


def fail(job: Job, stage: str, reason: str, started: float, **extra: Any) -> None:
    record(job, stage, extra.pop("verdict", "fail"), started, reason=reason, **extra)
    save(job, f"adlc({stage}): #{job.iid} failed: {reason[:60]}")
    comment(job, stage, "❌", f"failed: {reason}")
    job.gl.update_issue(job.iid, add=[label("blocked")], remove=[label("in-progress")])
    raise StageFailed(f"{stage}: {reason}")


def call_agent(job: Job, stage: str, prompt_name: str, name: str | None = None,
               model: str | None = None, **values: Any) -> agent.AgentResult:
    """Render prompts/<prompt_name>.md, run the agent, keep prompt and transcript on the branch."""
    prompt = agent.render(job.cfg, prompt_name, iid=job.iid, title=job.issue["title"],
                          dir=job.rel(), brief=job.cfg.brief, **values)
    tag = name or prompt_name
    out = job.art(f"prompts/{tag}.md")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(prompt, encoding="utf-8")
    res = agent.run(job.cfg, prompt, stage, job.root, model=model)
    tr = job.art(f"transcripts/{tag}.jsonl")
    tr.parent.mkdir(parents=True, exist_ok=True)
    tr.write_text(res.transcript, encoding="utf-8")
    if res.cost_usd is not None:
        job.costs.append(res.cost_usd)
    job.models.append(res.model)
    job.turns += res.turns or 0
    if res.code != 0:
        why = "timeout" if res.timed_out else f"exit code {res.code}"
        raise StageFailed(f"agent ({prompt_name}) failed: {why}: {res.result[:200] or res.transcript[-300:]}")
    return res


def write_prompt_preview(job: Job, prompt_name: str, name: str | None = None, **values: Any) -> None:
    """Replay still renders the stage prompt, so learners see what the real run would send."""
    prompt = agent.render(job.cfg, prompt_name, iid=job.iid, title=job.issue["title"],
                          dir=job.rel(), brief=job.cfg.brief, **values)
    out = job.art(f"prompts/{name or prompt_name}.md")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(prompt, encoding="utf-8")


def tickets_py(job: Job, *args: str) -> dict:
    proc = subprocess.run([sys.executable, TICKETS_PY, "--project-root", str(job.root), *args],
                          cwd=job.root, capture_output=True, text=True)
    if proc.returncode != 0:
        raise StageFailed(f"tickets.py {' '.join(args)}: {proc.stderr.strip() or proc.stdout.strip()}")
    return json.loads(proc.stdout)


def bmad_plan(job: Job, story: str) -> Path:
    found = tickets_py(job, "find", story)
    plan = found.get("plan") or (found.get("ticket") or {}).get("plan")
    if not plan:
        raise StageFailed(f"tickets.py find {story}: no plan path")
    p = Path(plan)
    return p if p.is_absolute() else job.root / p


def share_active_initiative(root: Path) -> None:
    """Sofia records the active initiative in the personal, gitignored config.user.toml; CI jobs
    run in fresh clones, so copy it to the team file _bmad/custom/config.toml."""
    user = root / "_bmad/custom/config.user.toml"
    if not user.exists():
        return
    m = re.search(r'^active_initiative\s*=\s*"([^"]+)"', user.read_text(), re.M)
    if not m:
        return
    team = root / "_bmad/custom/config.toml"
    text = team.read_text() if team.exists() else ""
    if "active_initiative" in text:
        text = re.sub(r'^active_initiative\s*=.*$', f'active_initiative = "{m.group(1)}"', text, flags=re.M)
    else:
        text = (text.rstrip() + "\n\n" if text.strip() else "") + f'[core]\nactive_initiative = "{m.group(1)}"\n'
    team.write_text(text)


def specs_stories(job: Job) -> list[lint.Story]:
    return lint.build_order(lint.stories(job.art("specs.md").read_text(encoding="utf-8")))


def specs_commit(root: Path) -> str | None:
    sha = repo.git(root, "log", "-1", "--format=%H", "-E", "--grep", r"^adlc\(specs\): #[0-9]+ specs").strip()
    return sha or None


# --- pickup and reconcile (on the default branch) ----------------------------------------------


def reconcile(cfg: Config, gl: GitLab) -> list[str]:
    """Close the loop after the approver: merged MR -> adlc::done, closed MR -> adlc::rejected."""
    done = []
    mrs = gl.merge_requests(state="all")
    for issue in gl.issues(labels=label("in-review"), state="all"):
        iid = issue["iid"]
        mr = next((m for m in sorted(mrs, key=lambda m: m["iid"], reverse=True)
                   if repo.iid_from_branch(m["source_branch"]) == iid), None)
        if not mr or mr["state"] == "opened":
            continue
        if mr["state"] == "merged":
            gl.update_issue(iid, add=[label("done")], remove=[label("in-review")],
                            state_event="close" if issue["state"] == "opened" else None)
            gl.comment_issue(iid, f"{MARK}\n**✅ ADLC · approved** — {mr['web_url']} merged at "
                                  f"{mr.get('merged_at')}. Issue done.")
            done.append(f"#{iid} done")
        elif mr["state"] == "closed":
            notes = [n for n in gl.mr_notes(mr["iid"]) if not n.get("system") and MARK not in n["body"]]
            reason = notes[-1]["body"].strip() if notes else "no reason given on the merge request"
            gl.update_issue(iid, add=[label("rejected")], remove=[label("in-review")])
            gl.comment_issue(iid, f"{MARK}\n**🛑 ADLC · rejected** — {mr['web_url']} closed without merge. "
                                  f"Reason: {reason}")
            done.append(f"#{iid} rejected")
    return done


def pickup(cfg: Config, gl: GitLab, remote: str | None, start_pipeline: bool = True,
           iid: int | None = None) -> dict | None:
    """Take the oldest adlc::ready issue (or `iid`), branch it, and start its stage pipeline."""
    started = time.monotonic()
    for line in reconcile(cfg, gl):
        print(f"reconciled {line}")
    gl.ensure_labels({name: color for name, color in LABELS.values()})
    ready = gl.issues(labels=label("ready"))
    if iid is not None:
        ready = [i for i in ready if i["iid"] == iid]
    for issue in ready:
        problems = lint.intent(issue.get("description") or "")
        if problems:
            gl.update_issue(issue["iid"], add=[label("blocked")], remove=[label("ready"), label("draft")])
            gl.comment_issue(issue["iid"], f"{MARK}\n**❌ ADLC · pickup** — intent.md does not lint; fix "
                             "the issue description and label it adlc::ready again:\n\n"
                             + "\n".join(f"- {p}" for p in problems))
            print(f"#{issue['iid']}: intent does not lint ({len(problems)} problem(s)); labelled blocked")
            continue
        return _start_issue(cfg, gl, issue, remote, start_pipeline, started)
    print("no issue labelled " + label("ready") + (f" with iid {iid}" if iid else "") + ": nothing to do")
    return None


def _branch_free(cfg: Config, remote: str | None, name: str) -> bool:
    if remote:
        return not repo.git(cfg.root, "ls-remote", "--heads", remote, name).strip()
    return not repo.git(cfg.root, "branch", "--list", name).strip()


def _start_issue(cfg: Config, gl: GitLab, issue: dict, remote: str | None, start_pipeline: bool,
                 started: float) -> dict:
    iid = issue["iid"]
    base = repo.issue_branch(iid, issue["title"])
    branch, n = base, 2
    while not _branch_free(cfg, remote, branch):
        branch, n = f"{base}-r{n}", n + 1
    previous = repo.current_branch(cfg.root)
    repo.git(cfg.root, "checkout", "-q", "-B", branch)
    job = Job(cfg, gl, iid, issue, branch, remote)
    job.art("intent.md").parent.mkdir(parents=True, exist_ok=True)
    job.art("intent.md").write_text(issue["description"].rstrip() + "\n", encoding="utf-8")
    job.art("issue.json").write_text(json.dumps({k: issue.get(k) for k in
                                                 ("iid", "title", "web_url", "created_at")}, indent=2) + "\n")
    record(job, "pickup", "pass", started, branch=branch, issue_created_at=issue.get("created_at"))
    save(job, f"adlc(pickup): #{iid} intent from the issue")
    gl.update_issue(iid, add=[label("in-progress")], remove=[label("ready"), label("blocked"), label("draft")])
    pipeline, where = None, "no pipeline started (local run)"
    if start_pipeline and remote:
        try:
            pipeline = gl.create_pipeline(branch, {"ADLC_ISSUE_IID": str(iid)})
            where = f"pipeline {pipeline['web_url']}"
        except GitLabError as exc:  # e.g. no stage jobs in .gitlab-ci.yml yet (labs 02-03)
            where = f"no stage pipeline: GitLab refused it ({exc}); add the stage jobs to .gitlab-ci.yml"
    comment(job, "pickup", "🏭", f"picked up. Branch `{branch}`, {where}. Stages: "
            + " → ".join(STAGES) + f". Intent: {job.link('intent.md')}")
    if previous != branch and previous != "HEAD":
        repo.git(cfg.root, "checkout", "-q", previous)
    print(f"picked up #{iid} on {branch}" + (f"; pipeline {pipeline['id']}" if pipeline else ""))
    return {"iid": iid, "branch": branch, "pipeline": pipeline}


# --- stage jobs ---------------------------------------------------------------------------------


def sample_data(root: Path) -> Path:
    """The sample feed every stage looks at: seed 42, 3 days, in data/usage/ (not committed)."""
    from generator.__main__ import main as generate

    data = root / "data" / "usage"
    generate(["--seed", "42", "--days", "3", "--out", str(data)])
    return data


def sample_subscribers(data: Path) -> set[str]:
    subs: set[str] = set()
    for f in data.glob("usage-*.jsonl"):
        for line in f.read_text(encoding="utf-8").splitlines():
            if line.strip():
                subs.add(json.loads(line)["subscriber"])
    return subs


def _specs_fix(job: Job, subscribers: set[str]) -> list[str]:
    """Lint the specs agent's specs.md before acceptance tests exist. On problems, keep the draft as
    adlc/<iid>/specs-draft-<n>.md and give the agent the lint report, up to [specs] lint_fix_rounds
    times. A question that blocks a story is the requester's to answer: no fix round for it.
    Returns the problems of the first draft (empty when it linted clean)."""
    first: list[str] = []
    for n in range(1, job.cfg.specs_fix_rounds + 1):
        problems = lint.specs(job.art("specs.md").read_text(encoding="utf-8"), None, subscribers)
        if not problems or any(p.startswith("open question blocks") for p in problems):
            break
        first = first or problems
        shutil.copyfile(job.art("specs.md"), job.art(f"specs-draft-{n}.md"))
        listing = "\n".join(f"- {p}" for p in problems)
        comment(job, "specs", "🔁", f"specs lint found {len(problems)} problem(s) in the draft "
                f"({job.link(f'specs-draft-{n}.md')}); the specs agent fixes them (round {n}):\n\n{listing}")
        if job.replay:
            write_prompt_preview(job, "specs-fix", f"specs-fix-{n}", problems=listing)
            break
        call_agent(job, "specs", "specs-fix", f"specs-fix-{n}", problems=listing)
    return first


def specs(job: Job) -> None:
    started = time.monotonic()
    subscribers = sample_subscribers(sample_data(job.root))
    fixed: list[str] = []
    if job.replay:
        write_prompt_preview(job, "specs")
        if (job.cfg.recordings / "specs/specs-draft.md").exists():
            replay.copy(job.cfg, "specs/specs-draft.md", job.art("specs.md"))
            fixed = _specs_fix(job, subscribers)
        write_prompt_preview(job, "acceptance")
        replay.copy(job.cfg, "specs/specs.md", job.art("specs.md"))
        replay.copy_tree(job.cfg, "specs/files", job.root)
    else:
        try:
            call_agent(job, "specs", "specs")
            share_active_initiative(job.root)
            if job.art("specs.md").exists():
                fixed = _specs_fix(job, subscribers)
            call_agent(job, "specs", "acceptance")
        except StageFailed as exc:
            fail(job, "specs", str(exc), started)
    if not job.art("specs.md").exists():
        fail(job, "specs", f"{job.rel('specs.md')} was not written", started)
    text = job.art("specs.md").read_text(encoding="utf-8")
    problems = lint.specs(text, job.root, subscribers)
    items_open = lint.open_items(text)
    if problems:
        if items_open.blocking or items_open.questions:
            comment(job, "specs", "❓", "open questions for the requester (answer them in the issue, update "
                    "intent.md, and label the issue adlc::ready again):\n\n"
                    + "\n".join(f"- **blocking** {q}" for q in items_open.blocking)
                    + ("\n" if items_open.blocking else "")
                    + "\n".join(f"- {q}" for q in items_open.questions))
        fail(job, "specs", "specs lint: " + "; ".join(problems[:5]), started, problems=problems,
             open_questions=items_open.blocking + items_open.questions)
    items = specs_stories(job)
    record(job, "specs", "pass", started, stories=[s.id for s in items],
           requirements=len(lint.requirement_ids(text)), open_questions=items_open.questions,
           assumptions=items_open.assumptions, lint_fixed=fixed)
    save(job, f"adlc(specs): #{job.iid} specs.md, {len(items)} stories, acceptance tests")
    table = "\n".join(f"| {s.id} | {s.title} | {', '.join(s.covers)} | `{s.test}` |" for s in items)
    notes = ""
    if items_open.questions or items_open.assumptions:
        notes = ("\n\nNon-blocking, for the requester to check:\n\n"
                 + "\n".join(f"- Open question: {q}" for q in items_open.questions)
                 + ("\n" if items_open.questions and items_open.assumptions else "")
                 + "\n".join(f"- Assumption: {a}" for a in items_open.assumptions))
    comment(job, "specs", "✅", f"{job.link('specs.md')}: {len(lint.requirement_ids(text))} requirements, "
            f"{len(items)} stories.\n\n| Story | Title | Covers | Acceptance test |\n|---|---|---|---|\n{table}"
            + notes)


def _export_plans(job: Job, items: list[lint.Story]) -> None:
    for s in items:
        src = bmad_plan(job, s.id)
        if not src.exists():
            raise StageFailed(f"no plan written for story {s.id} ({src.relative_to(job.root)})")
        dest = job.art(f"plans/{s.id}.md")
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dest)


def _plan_index(job: Job, items: list[lint.Story]) -> None:
    rows = []
    for s in items:
        fm = lint.frontmatter(job.art(f"plans/{s.id}.md").read_text(encoding="utf-8"))
        rows.append(f"| {s.id} | {s.title} | {fm.get('status', '?')} | [plans/{s.id}.md](plans/{s.id}.md) |")
    job.art("plan.md").write_text(
        f"# Plan: {job.issue['title']}\n\nArchitecture: [architecture.md](architecture.md)\n\n"
        "| Story | Title | Status | Plan |\n|---|---|---|---|\n" + "\n".join(rows) + "\n", encoding="utf-8")


def _bmad_plan_ready(job: Job, story: str) -> bool:
    """The story's BMad plan already exists and is ready-for-dev (an earlier run of this job wrote it)."""
    try:
        path = bmad_plan(job, story)
    except StageFailed:
        return False
    return path.exists() and not lint.plan(path.read_text(encoding="utf-8"), story)


def plan(job: Job) -> None:
    started = time.monotonic()
    items = specs_stories(job)
    kept: list[str] = []
    try:
        if job.replay:
            write_prompt_preview(job, "architecture")
            for s in items:
                write_prompt_preview(job, "plan", f"plan-{s.id}", story=s.id, test=s.test)
            replay.copy(job.cfg, "plan/architecture.md", job.art("architecture.md"))
            for s in items:
                replay.copy(job.cfg, f"plan/plans/{s.id}.md", job.art(f"plans/{s.id}.md"))
        else:
            # A retried job (after a timeout, a provider error, a spent budget) keeps what the failed
            # run already finished on the branch instead of paying for it again.
            arch = job.art("architecture.md")
            if arch.exists() and not lint.architecture(arch.read_text(encoding="utf-8")):
                kept.append("architecture")
            else:
                call_agent(job, "plan", "architecture")
            for s in items:
                if _bmad_plan_ready(job, s.id):
                    kept.append(s.id)
                    continue
                call_agent(job, "plan", "plan", f"plan-{s.id}", story=s.id, test=s.test)
            _export_plans(job, items)
    except (StageFailed, FileNotFoundError) as exc:
        fail(job, "plan", str(exc), started)
    problems = [] if job.art("architecture.md").exists() else ["architecture.md was not written"]
    if not problems:
        problems += lint.architecture(job.art("architecture.md").read_text(encoding="utf-8"))
    for s in items:
        problems += lint.plan(job.art(f"plans/{s.id}.md").read_text(encoding="utf-8"), s.id)
    _plan_index(job, items)
    if problems:
        fail(job, "plan", "; ".join(problems[:5]), started, problems=problems)
    record(job, "plan", "pass", started, stories=[s.id for s in items], kept=kept)
    save(job, f"adlc(plan): #{job.iid} architecture.md and {len(items)} plans")
    comment(job, "plan", "✅", f"{job.link('architecture.md')} and {job.link('plan.md')}: "
            f"{len(items)} plans ready-for-dev."
            + (f" Kept from the earlier failed run: {', '.join(kept)}." if kept else ""))


def _replan(job: Job, items: list[lint.Story], loop: int, findings: list[str]) -> None:
    """Re-run planning with the reviewer's findings (real mode)."""
    for s in items:
        src = bmad_plan(job, s.id)
        text = lint.set_status(src.read_text(encoding="utf-8"), "draft")
        text += (f"\n\n## Review findings to address (loop {loop})\n\n"
                 + "\n".join(f"- {f}" for f in findings) + "\n")
        src.write_text(text, encoding="utf-8")
        call_agent(job, "plan", "plan-revise", f"plan-revise-{s.id}-{loop}", story=s.id,
                   plan=src.relative_to(job.root), test=s.test)
    _export_plans(job, items)
    _plan_index(job, items)


def review(job: Job) -> None:
    started = time.monotonic()
    items = specs_stories(job)
    rids = lint.requirement_ids(job.art("specs.md").read_text(encoding="utf-8"))
    if job.cfg.model("review") == job.cfg.model("plan"):
        warning = (f"the reviewer runs on the plan's model ({job.cfg.model('plan')}): the review is not "
                   "independent; set ADLC_MODEL_REVIEW (or [models] review) to a different model")
        job.warnings.append(warning)
        comment(job, "review", "⚠️", warning)
    loop = 0
    while True:
        loop += 1
        out = job.art("review.md")
        try:
            if job.replay:
                write_prompt_preview(job, "review", f"review-{loop}")
                rec = f"review/review-{loop}.md"
                replay.copy(job.cfg, rec if (job.cfg.recordings / rec).exists() else "review/review.md", out)
            else:
                call_agent(job, "review", "review", f"review-{loop}", model=job.cfg.model("review"))
        except (StageFailed, FileNotFoundError) as exc:
            fail(job, "review", str(exc), started, loops=loop - 1)
        if not out.exists():
            fail(job, "review", "review.md was not written", started, loops=loop - 1)
        text = out.read_text(encoding="utf-8")
        job.art("reviews").mkdir(parents=True, exist_ok=True)
        shutil.copyfile(out, job.art(f"reviews/review-{loop}.md"))
        problems = lint.review(text, rids)
        if problems:
            fail(job, "review", "review lint: " + "; ".join(problems[:5]), started, loops=loop - 1)
        verdict, found = lint.verdict(text), lint.findings(text)
        if verdict == "approve":
            break
        if loop > job.cfg.max_revise_loops:
            fail(job, "review", f"verdict revise after {loop - 1} revise loop(s)", started,
                 loops=loop - 1, findings=found)
        comment(job, "review", "🔁", f"verdict **revise** (loop {loop}): {len(found)} finding(s); "
                "re-planning with the findings.\n\n" + "\n".join(f"- {f}" for f in found))
        try:
            if job.replay:
                rec = f"review/plans-{loop}"
                if (job.cfg.recordings / rec).exists():
                    replay.copy_tree(job.cfg, rec, job.art("plans"))
                    _plan_index(job, items)
            else:
                _replan(job, items, loop, found)
        except (StageFailed, FileNotFoundError) as exc:
            fail(job, "review", f"re-plan failed: {exc}", started, loops=loop)
    record(job, "review", "pass", started, loops=loop - 1, findings=len(found),
           model=job.cfg.model("review") if not job.replay else None)
    job.warnings.clear()
    save(job, f"adlc(review): #{job.iid} plan approved after {loop - 1} revise loop(s)")
    comment(job, "review", "✅", f"{job.link('review.md')}: verdict **approve** after {loop - 1} revise "
            f"loop(s), {len(found)} finding(s).\n\n" + "\n".join(f"- {f}" for f in found))


def _hide_holdout(root: Path) -> list[str]:
    files = repo.git(root, "ls-files", "tests/holdout").split()
    if files:
        repo.git(root, "update-index", "--skip-worktree", *files)
        for f in files:
            (root / f).unlink(missing_ok=True)
    return files


def _restore_holdout(root: Path, files: list[str]) -> None:
    if files:
        repo.git(root, "update-index", "--no-skip-worktree", *files)
        repo.git(root, "checkout", "--", *files)


def _build_story_real(job: Job, s: lint.Story) -> tuple[str, str]:
    """bmad-build-auto resumes the approved plan; returns (status, reason)."""
    tries = [job.cfg.model("build"), job.cfg.models["escalate"]]
    status, reason = "missing", ""
    for attempt, model in enumerate(tries, 1):
        call_agent(job, "build", "build", f"build-{s.id}" + (f"-retry{attempt - 1}" if attempt > 1 else ""),
                   model=model, story=s.id, test=s.test)
        fm = lint.frontmatter(bmad_plan(job, s.id).read_text(encoding="utf-8"))
        status, reason = fm.get("status", "missing"), fm.get("blocked_reason", "")
        if status in ("built", "done"):
            break
        if status != "blocked" or "intent gap" in reason or attempt == len(tries) or not model:
            break
        tickets_py(job, "mark", s.id, "ready-for-dev")  # clears the block; retry on the escalation model
    shutil.copyfile(bmad_plan(job, s.id), job.art(f"plans/{s.id}.md"))
    return status, reason


def build(job: Job) -> None:
    started = time.monotonic()
    items = specs_stories(job)
    hidden = _hide_holdout(job.root)
    built = []
    # stories an earlier, failed run of this job built and recorded: a retry keeps them
    done_before = set() if job.replay else {r["story"] for r in ledger.read(job.root, job.iid)
                                             if r["stage"] == "build" and r["verdict"] == "built"}
    try:
        for s in items:
            if s.id in done_before:
                built.append(s.id)
                continue
            base = repo.head(job.root)
            if job.replay:
                cand = job.cfg.candidate if s.id == job.cfg.candidate_story else "good"
                write_prompt_preview(job, "build", f"build-{s.id}", story=s.id, test=s.test)
                p = replay.patch(job.cfg, s.id, cand)
                if p.status == "blocked":
                    status, reason = "blocked", p.reason
                else:
                    code, out = replay.apply(p, job.root)
                    if code:
                        raise StageFailed(f"recorded build {cand} for story {s.id} does not apply: {out[:300]}")
                    status, reason = "built", ""
                    plan_file = job.art(f"plans/{s.id}.md")
                    plan_file.write_text(lint.set_status(plan_file.read_text(encoding="utf-8"), "built"))
            else:
                status, reason = _build_story_real(job, s)
            if status not in ("built", "done"):
                _restore_holdout(job.root, hidden)
                hidden = []
                fail(job, "build", f"story {s.id} {status}: {reason or 'no reason recorded'}", started,
                     verdict="blocked" if status == "blocked" else "fail", story=s.id, reason_code=reason)
            repo.commit(job.root, f"adlc(build): story {s.id} {s.title}\n\nADLC-Story: {s.id}")
            head = repo.head(job.root)
            built.append(s.id)
            record(job, "build", "built", started, story=s.id, base=base, head=head,
                   lines=repo.numstat_lines(job.root, base, head, job.cfg.diff_exclude))
    except StageFailed:
        raise
    except Exception as exc:
        _restore_holdout(job.root, hidden)
        fail(job, "build", str(exc), started)
    _restore_holdout(job.root, hidden)
    save(job, f"adlc(build): #{job.iid} {len(built)} stories built")
    comment(job, "build", "✅", f"{len(built)} stories built: {', '.join(built)}. Plans: {job.link('plan.md')}")


def test(job: Job) -> None:
    started = time.monotonic()
    sample_data(job.root)  # acceptance tests may read the seed-42 feed in data/usage/
    records = ledger.read(job.root, job.iid)
    stories = [(r["story"], r["base"], r["head"]) for r in records if r["stage"] == "build"
               and r["verdict"] == "built"]
    default_ref = default_branch_ref(job.cfg)
    junit_dir = job.cfg.reports / "junit"
    if junit_dir.exists():
        shutil.rmtree(junit_dir)
    ctx = gates.GateContext(job.cfg, job.root, default_ref, specs_commit(job.root), stories, junit_dir)
    results = gates.run_gates(ctx)
    junit_dir.mkdir(parents=True, exist_ok=True)
    (junit_dir / "gates.xml").write_text(gates.junit_xml(results), encoding="utf-8")
    job.art("gates.md").write_text(gates.report_md(results, f"Gate report: #{job.iid}"), encoding="utf-8")
    summary = junit.summarize(junit_dir)
    job.art("test.md").write_text(junit.summary_md(summary, f"Test summary: #{job.iid}"), encoding="utf-8")
    first = gates.first_failure(results)
    table = "\n".join(f"| `{r.name}` | {r.status} | {r.reason} |" for r in results)
    if first:
        comment(job, "test", "❌", f"gate **{first.name}** failed: {first.reason}. "
                f"{job.link('gates.md')}\n\n| Gate | Status | Reason |\n|---|---|---|\n{table}")
        record(job, "test", "fail", started, gate=first.name, reason=first.reason,
               gates={r.name: r.status for r in results}, tests=summary)
        save(job, f"adlc(test): #{job.iid} gate {first.name} failed")
        job.gl.update_issue(job.iid, add=[label("blocked")], remove=[label("in-progress")])
        raise StageFailed(f"test: gate {first.name} failed: {first.reason}")
    record(job, "test", "pass", started, gates={r.name: r.status for r in results}, tests=summary)
    save(job, f"adlc(test): #{job.iid} all gates passed")
    comment(job, "test", "✅", f"all {len(results)} gates passed; {junit.one_line(summary)}. "
            f"{job.link('gates.md')}, {job.link('test.md')}")


def evidence_scenarios(job: Job, base: str) -> list[lint.Scenario]:
    """Scenarios from specs.md `## Evidence scenarios`; else the adlc.toml pages as plain scenarios."""
    found, _ = lint.scenarios(job.art("specs.md").read_text(encoding="utf-8")) if job.art("specs.md").exists() \
        else ([], [])
    if found:
        return found
    return [lint.Scenario(f"P{i}", f"page {p}", [], p, "the page renders")
            for i, p in enumerate(evidence.pages(job.cfg.evidence_pages, base), 1)]


def evidence_stage(job: Job) -> None:
    started = time.monotonic()
    data = sample_data(job.root)
    port = job.cfg.evidence_port
    base = f"http://127.0.0.1:{port}"
    log = job.root / "reports" / "app.log"
    proc = evidence.start_app(job.root, port, data, log)
    shots_dir = job.art("screenshots")
    if shots_dir.exists():
        shutil.rmtree(shots_dir)
    try:
        evidence.wait_healthy(base, proc)
        items = evidence_scenarios(job, base)
        paths = [s.path.replace("{subscriber}", evidence.first_subscriber(base) or "") for s in items]
        shots = evidence.screenshots(base, paths, shots_dir, names=[s.id for s in items])
    except evidence.EvidenceError as exc:
        proc.terminate()
        log_tail = log.read_text()[-800:] if log.exists() else ""
        fail(job, "evidence", f"app does not start or a scenario page failed: {exc}", started, log=log_tail)
    finally:
        if proc.poll() is None:
            proc.terminate()
    rows = []
    for s, (page, png, title) in zip(items, shots, strict=True):
        rows.append({"file": str(png.relative_to(job.art(""))), "scenario": f"{s.id} {s.title}",
                     "requirements": s.requirements, "look_for": s.look_for, "path": page, "title": title})
    job.art("evidence.json").write_text(json.dumps(rows, indent=2) + "\n", encoding="utf-8")
    lines = [f"# Evidence: #{job.iid}", "",
             "The product's web view on generated data (seed 42), one Playwright (Chromium) screenshot per "
             "scenario from specs.md.", "",
             "| File | Scenario | Requirements | What to look for |", "|---|---|---|---|",
             *[f"| [{r['file']}]({r['file']}) | {r['scenario']} | {', '.join(r['requirements']) or '-'} | "
               f"{r['look_for']} |" for r in rows], ""]
    for r in rows:
        lines += [f"## {r['scenario']}", "", f"`{r['path']}` · {', '.join(r['requirements']) or '-'} · "
                  f"look for: {r['look_for']}", "", f"![{r['scenario']}]({r['file']})", ""]
    job.art("evidence.md").write_text("\n".join(lines), encoding="utf-8")
    record(job, "evidence", "pass", started, screenshots=[r["file"] for r in rows])
    save(job, f"adlc(evidence): #{job.iid} {len(shots)} screenshots")
    comment(job, "evidence", "✅", f"{len(shots)} scenario screenshots: {job.link('evidence.md')}")


def mr(job: Job) -> None:
    started = time.monotonic()
    try:
        if job.replay:
            write_prompt_preview(job, "code-review", base=default_branch_ref(job.cfg))
            replay.copy(job.cfg, "mr/code-review.md", job.art("code-review.md"))
        else:
            call_agent(job, "mr", "code-review", base=default_branch_ref(job.cfg))
    except (StageFailed, FileNotFoundError) as exc:
        fail(job, "mr", f"code review: {exc}", started)
    review_text = job.art("code-review.md").read_text(encoding="utf-8") if job.art("code-review.md").exists() \
        else "No code review was written."
    shots = []
    evidence_rows = json.loads(job.art("evidence.json").read_text()) if job.art("evidence.json").exists() else []
    for r in evidence_rows:
        shots.append((r, job.gl.upload(job.art(r["file"]))["markdown"]))
    description = mr_description(job, shots)
    job.art("mr.md").write_text(description, encoding="utf-8")
    # Commit before opening the MR: a push to a branch with an open MR makes GitLab record a skipped
    # MR pipeline at the head, which would hide the test report of the check pipeline below.
    record(job, "mr", "pass", started, source_branch=job.branch)
    save(job, f"adlc(mr): #{job.iid} merge request description and code review")
    title = f"{job.issue['title']} (#{job.iid})"
    existing = job.gl.find_mr(job.branch, state="opened")
    labels = [label("in-review")]
    if existing:
        m = job.gl.update_mr(existing["iid"], description=description, title=title)
    else:
        m = job.gl.create_mr(job.branch, job.cfg.default_branch, title, description, labels)
    job.gl.comment_mr(m["iid"], f"{MARK}\n### Code review (bmad-code-review, thorough, findings only)\n\n"
                      + review_text)
    check = ""
    if job.remote:
        # The stage pipeline ran at the pickup commit; the MR widget shows the pipeline of the MR's head
        # commit, so a short check pipeline re-runs the test job there (job mr-check, JUnit reports).
        try:
            p = job.gl.create_pipeline(job.branch, {"ADLC_ISSUE_IID": str(job.iid), "ADLC_MR_CHECK": "1"})
            check = f" Test report on the merge request head: {p['web_url']}"
        except GitLabError as exc:
            check = f" (no head check pipeline: {exc})"
    job.gl.update_issue(job.iid, add=[label("in-review")], remove=[label("in-progress")])
    comment(job, "mr", "📬", f"merge request ready for the approver: {m['web_url']}.{check}")
    print(f"merge request !{m['iid']}: {m['web_url']}")


def mr_description(job: Job, shots: list[tuple[dict, str]]) -> str:
    records = ledger.read(job.root, job.iid)
    links = " · ".join(job.link(n, n.removesuffix(".md")) for n in
                       ("intent.md", "specs.md", "architecture.md", "plan.md", "review.md", "gates.md",
                        "test.md", "evidence.md", "code-review.md") if job.art(n).exists())
    test_rec = ledger.last(records, "test")
    gates_rows = ""
    if test_rec:
        gates_rows = "\n".join(f"| `{g}` | {s} |" for g, s in test_rec.get("gates", {}).items())
    tests_line = junit.one_line(test_rec["tests"]) if test_rec and test_rec.get("tests") else "no test record"
    ledger_rows = "\n".join(
        f"| {r['stage']}{(' ' + r['story']) if r.get('story') else ''} | {r['verdict']} | "
        f"{r.get('seconds', '')} s | {'' if r.get('cost_usd') is None else '$' + format(r['cost_usd'], '.4f')} |"
        for r in records)
    review_rec = ledger.last(records, "review", "pass")
    if job.replay:
        rec = replay.manifest(job.cfg)["recording"]
        mode = (f"replay of the {rec.get('provenance', 'unknown')} run recorded as {job.cfg.scenario}"
                + (f" on {rec['recorded']}" if rec.get("recorded") else "")
                + (f" with {', '.join(rec['models'])}" if rec.get("models") else ""))
    else:
        mode = "claude -p on OpenRouter: " + ", ".join(sorted({m for r in records for m in r.get("models", [])}))
    parts = [
        f"{MARK}",
        f"Closes #{job.iid}",
        "",
        f"Built by the ADLC factory ({mode}). The approver merges or closes this merge request; "
        "closing it with a comment records the reason on the issue.",
        "",
        f"**Artefacts:** {links}",
        "",
        f"**Tests:** {tests_line}  ",
        f"**Plan review:** {review_rec.get('loops', 0) if review_rec else '?'} revise loop(s)",
        "",
        "| Gate | Status |", "|---|---|", gates_rows or "| - | - |",
        "",
        "## Screenshots",
        "",
        *([f"**{r['scenario']}** ({', '.join(r['requirements']) or '-'}) — look for: {r['look_for']}\n\n{md}\n"
           for r, md in shots] or ["No screenshots."]),
        "",
        "## Stage ledger",
        "",
        "| Stage | Verdict | Time | Cost |", "|---|---|---|---|", ledger_rows,
        "",
        "Code review findings are in the first comment.",
    ]
    return "\n".join(parts) + "\n"


def default_branch_ref(cfg: Config) -> str:
    remote_ref = f"origin/{cfg.default_branch}"
    if not cfg.offline and repo.git(cfg.root, "rev-parse", "--verify", "--quiet", remote_ref,
                                    check=False).strip():
        return remote_ref
    return cfg.default_branch


RUNNERS = {"specs": specs, "plan": plan, "review": review, "build": build, "test": test,
           "evidence": evidence_stage, "mr": mr}


def run(job: Job, name: str) -> None:
    job.stage = name
    if label("blocked") in job.issue.get("labels", []):
        # a failed stage retried (GitLab "Retry"): the issue is in progress again
        job.gl.update_issue(job.iid, add=[label("in-progress")], remove=[label("blocked")])
        job.issue["labels"] = [lb for lb in job.issue["labels"] if lb != label("blocked")] + [label("in-progress")]
    RUNNERS[name](job)
