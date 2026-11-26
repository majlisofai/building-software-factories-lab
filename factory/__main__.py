"""ADLC factory CLI: the commands make targets and CI jobs call.

    python -m factory <command> [options]      (python -m factory --help lists them)
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from factory import agent, ledger, lint, metrics, replay, repo, stages
from factory.config import LABELS, Config, label, load
from factory.gitlab import GitLab, GitLabError

INTAKE_DIR = "intake"


# --- GitLab connection ----------------------------------------------------------------------


def connect(cfg: Config) -> GitLab:
    """The project's GitLab, or the fake in offline mode (ADLC_OFFLINE=1)."""
    if cfg.offline:
        from factory import fakegitlab

        store = fakegitlab.Store(cfg.state_dir / "offline" / "gitlab.json", repo=cfg.root)
        url, _ = fakegitlab.serve(store)
        return GitLab(url, fakegitlab.TOKEN, str(fakegitlab.PROJECT_ID))
    return GitLab(cfg.gitlab_url, cfg.gitlab_token, cfg.project)


def push_remote(cfg: Config, gl: GitLab, no_push: bool) -> str | None:
    if cfg.offline or no_push:
        return None
    return gl.git_push_url()


# --- Lab 01: intake -------------------------------------------------------------------------


def cmd_intake(cfg: Config, args: argparse.Namespace) -> int:
    out = cfg.root / INTAKE_DIR
    out.mkdir(exist_ok=True)
    if cfg.agent_mode != "replay":
        prompt = agent.render(cfg, "intake", brief=cfg.brief, out=INTAKE_DIR)
        print(f"Starting Mary (bmad-agent-analyst) in an interactive Claude Code session.\n"
              f"She writes {INTAKE_DIR}/intent.md and {INTAKE_DIR}/interview.md. Type /exit when done.\n")
        code = agent.run_interactive(cfg, prompt, cfg.root)
        print(f"\nnext: review {INTAKE_DIR}/intent.md, then make intent-lint and make ticket")
        return code
    qs = replay.questions(cfg)
    info = replay.stage_info(cfg, "intake")
    interactive = sys.stdin.isatty() and not args.recorded
    print(f"Intake (replay of {cfg.scenario}, {info['provenance']} recording). Mary, the Business Analyst "
          f"(bmad-agent-analyst), interviews you from {cfg.brief}.")
    print("Answer each question; press Enter to use the requester's recorded answer.\n")
    lines = [f"# Interview: {cfg.scenario}", "",
             f"Mary (bmad-agent-analyst, replay) with the requester, starting from `{cfg.brief}`.", ""]
    for n, item in enumerate(qs, 1):
        print(f"Mary ({n}/{len(qs)}): {item['q']}")
        answer = ""
        if interactive:
            try:
                answer = input("you> ").strip()
            except EOFError:
                interactive = False
        if not answer:
            answer = item["a"]
            print(f"  (recorded answer) {answer}")
        print()
        lines += [f"**Q{n} (Mary):** {item['q']}", "", f"**A{n} (requester):** {answer}", ""]
    (out / "interview.md").write_text("\n".join(lines), encoding="utf-8")
    replay.copy(cfg, "intake/intent.md", out / "intent.md")
    print(f"Mary wrote {INTAKE_DIR}/intent.md (the recorded intent) and {INTAKE_DIR}/interview.md "
          "(your answers).\nReview and edit intent.md so it says what you want, then: make intent-lint, "
          "make ticket")
    return 0


def _intent_path(cfg: Config, path: str | None) -> Path:
    return Path(path) if path else cfg.root / INTAKE_DIR / "intent.md"


def cmd_intent_lint(cfg: Config, args: argparse.Namespace) -> int:
    path = _intent_path(cfg, args.path)
    if not path.exists():
        print(f"{path} not found: run make intake first")
        return 1
    problems = lint.intent(path.read_text(encoding="utf-8"))
    for p in problems:
        print(f"  - {p}")
    print(f"{path.name}: OK" if not problems else f"{path.name}: {len(problems)} problem(s)")
    return 1 if problems else 0


def cmd_ticket(cfg: Config, args: argparse.Namespace) -> int:
    path = _intent_path(cfg, args.path)
    if cmd_intent_lint(cfg, args):
        print("fix intent.md first: the requester signs the issue made from it")
        return 1
    gl = connect(cfg)
    text = path.read_text(encoding="utf-8")
    gl.ensure_labels({name: color for name, color in LABELS.values()})
    issue = gl.create_issue(lint.title_of(text), text, [label("draft")])
    interview = path.parent / "interview.md"
    if interview.exists():
        gl.comment_issue(issue["iid"], "Interview transcript (intake):\n\n" + interview.read_text(encoding="utf-8"))
    print(f"issue #{issue['iid']} created with label {label('draft')}: {issue['web_url']}")
    print(f"The requester reads it on GitLab and signs it by adding the label {label('ready')} (in the "
          f"GitLab UI, or: make ready ISSUE={issue['iid']}). Pickup ignores drafts.")
    return 0


def cmd_ready(cfg: Config, args: argparse.Namespace) -> int:
    """The requester's sign-off: adlc::draft (or adlc::blocked after a fix) -> adlc::ready."""
    gl = connect(cfg)
    gl.ensure_labels({name: color for name, color in LABELS.values()})
    issue = gl.issue(args.issue)
    problems = lint.intent(issue.get("description") or "")
    if problems:
        for p in problems:
            print(f"  - {p}")
        print(f"#{args.issue}: the description does not lint as intent.md; fix it before signing")
        return 1
    # adlc:: labels are one state; GitLab CE does not make scoped labels exclusive, so swap explicitly
    others = [label(n) for n in LABELS if n != "ready" and label(n) in issue["labels"]]
    gl.update_issue(args.issue, add=[label("ready")], remove=others)
    print(f"#{args.issue} labelled {label('ready')}: the next pickup takes it (or now: make trigger "
          f"ISSUE={args.issue})")
    return 0


def cmd_specs_lint(cfg: Config, args: argparse.Namespace) -> int:
    """The specs job's lint on adlc/<iid>/specs.md in this checkout: acceptance test files exist and
    evidence scenarios name subscribers of the seed-42 sample data."""
    iid = args.issue or repo.iid_from_branch(repo.current_branch(cfg.root))
    if not iid:
        print("which issue? pass ISSUE=<iid> (or check out its adlc/<iid>-... branch)")
        return 1
    path = cfg.root / f"adlc/{iid}/specs.md"
    if not path.exists():
        print(f"{path.relative_to(cfg.root)} not found: check out the issue branch after the specs job")
        return 1
    text = path.read_text(encoding="utf-8")
    problems = lint.specs(text, cfg.root, stages.sample_subscribers(stages.sample_data(cfg.root)))
    items = lint.open_items(text)
    for p in problems:
        print(f"  - {p}")
    for q in items.blocking:
        print(f"  open question (blocking) {q}")
    for q in items.questions:
        print(f"  open question: {q}")
    print(f"{path.name}: OK" if not problems else f"{path.name}: {len(problems)} problem(s)")
    return 1 if problems else 0


def cmd_tickets(cfg: Config, args: argparse.Namespace) -> int:
    gl = connect(cfg)
    issues = [i for i in gl.issues(state="all") if any(lb.startswith("adlc::") for lb in i["labels"])]
    if not issues:
        print("no issues with an adlc:: label yet: make ticket")
    for i in issues:
        lbs = ",".join(lb for lb in i["labels"] if lb.startswith("adlc::"))
        print(f"#{i['iid']:<4} {lbs:<20} {i['state']:<7} {i['title'][:60]}")
    return 0


# --- Lab 02: pipeline -----------------------------------------------------------------------


def cmd_ci_lint(cfg: Config, args: argparse.Namespace) -> int:
    content = (cfg.root / ".gitlab-ci.yml").read_text(encoding="utf-8")
    res = connect(cfg).ci_lint(content)
    for e in res.get("errors", []):
        print(f"  error: {e}")
    for w in res.get("warnings", []):
        print(f"  warning: {w}")
    print(".gitlab-ci.yml: " + ("valid" if res.get("valid") else "INVALID")
          + " (local includes resolve from the project's default branch: push them first)")
    return 0 if res.get("valid") else 1


def cmd_trigger(cfg: Config, args: argparse.Namespace) -> int:
    gl = connect(cfg)
    p = gl.create_pipeline(cfg.default_branch, {"ADLC_ISSUE_IID": str(args.issue)})
    print(f"pipeline {p['id']} on {cfg.default_branch} for issue #{args.issue}: {p.get('web_url', '')}")
    return 0


def cmd_pipeline(cfg: Config, args: argparse.Namespace) -> int:
    gl = connect(cfg)
    pipes = gl.pipelines()
    if args.issue:
        pipes = [p for p in pipes if repo.iid_from_branch(p["ref"]) == args.issue]
    if not pipes:
        print("no pipelines yet")
        return 0
    p = pipes[0]
    print(f"pipeline {p['id']} on {p['ref']}: {p['status']}  {p.get('web_url', '')}")
    for j in sorted(gl.pipeline_jobs(p["id"]), key=lambda j: j["id"]):
        print(f"  {j['stage']:<10} {j['name']:<12} {j['status']:<9} {j.get('web_url', '')}")
    return 0


def cmd_schedule(cfg: Config, args: argparse.Namespace) -> int:
    gl = connect(cfg)
    for s in gl.schedules():
        if s.get("description") == "ADLC pickup":
            print(f"schedule {s['id']} already exists: {s.get('cron')} on {s.get('ref')}")
            return 0
    s = gl.create_schedule("ADLC pickup", cfg.default_branch, args.cron)
    print(f"schedule {s['id']} created: '{args.cron}' (UTC) on {cfg.default_branch} runs the pickup job")
    return 0


DEVELOPER, MAINTAINER = 30, 40


def cmd_project_setup(cfg: Config, args: argparse.Namespace) -> int:
    """Labels, protected branches, the factory's Developer token, CI/CD variables, the schedule."""
    gl = connect(cfg)
    gl.ensure_labels({name: color for name, color in LABELS.values()})
    print("labels      " + ", ".join(name for name, _ in LABELS.values()))
    # Human merge: only Maintainers merge into the default branch; the factory token is a Developer.
    gl.protect_branch(cfg.default_branch, push=MAINTAINER, merge=MAINTAINER)
    # Protected variables reach only protected refs, so issue branches are protected too.
    gl.protect_branch("adlc/*", push=DEVELOPER, merge=DEVELOPER)
    print(f"protected   {cfg.default_branch} (push, merge: Maintainers; no force push), "
          "adlc/* (push, merge: Developers; no force push)")
    existing = set() if args.force else gl.variable_keys()
    keep = "kept (exists; FORCE=1 overwrites)"
    variables: list[tuple[str, str, bool, bool]] = []
    if "ADLC_GITLAB_TOKEN" in existing:
        print(f"token       ADLC_GITLAB_TOKEN {keep}")
    elif args.reuse_token:
        variables.append(("ADLC_GITLAB_TOKEN", cfg.gitlab_token, True, True))
        print("token       ADLC_GITLAB_TOKEN = your token (--reuse-token); it can merge if you are a Maintainer")
    else:
        from datetime import date, timedelta

        t = gl.create_project_token("adlc-factory", ["api", "write_repository"], DEVELOPER,
                                    (date.today() + timedelta(days=360)).isoformat())
        variables.append(("ADLC_GITLAB_TOKEN", t["token"], True, True))
        print("token       project access token adlc-factory (Developer, api + write_repository)")
    image_from = "env ADLC_IMAGE" if cfg.env.get("ADLC_IMAGE") else "adlc.toml [ci] image"
    variables += [("ADLC_AGENT", cfg.env.get("ADLC_AGENT") or "replay", False, False),
                  ("ADLC_IMAGE", cfg.image, False, False)]
    variables += [(k, v, False, False) for k, v in sorted(cfg.env.items()) if k.startswith("ADLC_MODEL") and v]
    if args.ci_gitlab_url:
        variables.append(("ADLC_GITLAB_URL", args.ci_gitlab_url, False, False))
    if cfg.env.get("OPENROUTER_API_KEY"):
        variables.append(("OPENROUTER_API_KEY", cfg.env["OPENROUTER_API_KEY"], True, True))
    for key, value, masked, protected in variables:
        if key in existing:
            print(f"variable    {key} {keep}")
            continue
        gl.set_variable(key, value, masked=masked, protected=protected)
        note = f" (from {image_from}; set ADLC_IMAGE to the class registry image)" if key == "ADLC_IMAGE" else ""
        print(f"variable    {key}" + (" (masked, protected)" if masked else f" = {value}{note}"))
    if not args.no_schedule:
        cmd_schedule(cfg, argparse.Namespace(cron=args.cron))
    return 0


# --- pipeline jobs --------------------------------------------------------------------------


def cmd_pickup(cfg: Config, args: argparse.Namespace) -> int:
    gl = connect(cfg)
    iid = args.issue or (int(cfg.env["ADLC_ISSUE_IID"]) if cfg.env.get("ADLC_ISSUE_IID") else None)
    stages.pickup(cfg, gl, push_remote(cfg, gl, args.no_push), start_pipeline=not args.no_pipeline, iid=iid)
    return 0


def _issue_and_branch(cfg: Config, gl: GitLab, issue_arg: int | None) -> tuple[int, str]:
    branch_env = cfg.env.get("CI_COMMIT_BRANCH", "")
    iid = issue_arg or (int(cfg.env["ADLC_ISSUE_IID"]) if cfg.env.get("ADLC_ISSUE_IID") else None) \
        or repo.iid_from_branch(branch_env) or repo.iid_from_branch(repo.current_branch(cfg.root))
    if not iid:
        raise ValueError("which issue? pass ISSUE=<iid> (or run on an adlc/<iid>-... branch)")
    if repo.iid_from_branch(branch_env) == iid:
        return iid, branch_env
    if repo.iid_from_branch(repo.current_branch(cfg.root)) == iid:
        return iid, repo.current_branch(cfg.root)
    remote = None if cfg.offline else gl.git_push_url()
    out = (repo.git(cfg.root, "ls-remote", "--heads", remote, f"adlc/{iid}-*") if remote else
           repo.git(cfg.root, "branch", "--list", "--format=%(refname)", f"adlc/{iid}-*"))
    names = sorted(line.split()[-1].removeprefix("refs/heads/") for line in out.splitlines() if line.strip())
    if not names:
        raise ValueError(f"no branch adlc/{iid}-* yet: the pickup job creates it")
    return iid, names[-1]


def cmd_checkout(cfg: Config, args: argparse.Namespace) -> int:
    """CI before_script of stage jobs: check out the issue branch at its latest commit."""
    gl = connect(cfg)
    iid, branch = _issue_and_branch(cfg, gl, args.issue)
    _checkout(cfg, gl, branch)
    print(f"issue #{iid}: {branch} at {repo.head(cfg.root)[:10]}")
    return 0


def _checkout(cfg: Config, gl: GitLab, branch: str) -> None:
    if cfg.offline:
        if repo.current_branch(cfg.root) != branch:
            repo.git(cfg.root, "checkout", "-q", branch)
        return
    remote = gl.git_push_url()
    d = cfg.default_branch
    repo.git(cfg.root, "fetch", "-q", remote, f"+refs/heads/{branch}:refs/remotes/origin/{branch}",
             f"+refs/heads/{d}:refs/remotes/origin/{d}")
    # -f: files from earlier jobs' artifacts may sit untracked where the branch has them committed
    repo.git(cfg.root, "checkout", "-f", "-q", "-B", branch, f"refs/remotes/origin/{branch}")


def cmd_stage(cfg: Config, args: argparse.Namespace) -> int:
    if args.name == "pickup":
        return cmd_pickup(cfg, args)
    gl = connect(cfg)
    iid, branch = _issue_and_branch(cfg, gl, args.issue)
    if repo.current_branch(cfg.root) != branch:
        _checkout(cfg, gl, branch)
    job = stages.Job(cfg, gl, iid, gl.issue(iid), branch, push_remote(cfg, gl, args.no_push))
    mode = cfg.mode(args.name)
    print(f"stage {args.name} for issue #{iid} on {branch} (agent: {mode}"
          + (f", model {cfg.model(args.name)}" if mode != "replay" else
             f", recording {cfg.scenario}") + ")", flush=True)
    if mode != "replay" and not cfg.env.get("OPENROUTER_API_KEY"):
        raise ValueError(f"stage {args.name} runs a real agent but OPENROUTER_API_KEY is not set in this job "
                         "(protected variables reach only protected branches: make project-setup protects adlc/*)")
    stages.run(job, args.name)
    print(f"stage {args.name}: done")
    return 0


def cmd_reconcile(cfg: Config, args: argparse.Namespace) -> int:
    for line in stages.reconcile(cfg, connect(cfg)) or ["nothing to reconcile"]:
        print(line)
    return 0


# --- Lab 06 ---------------------------------------------------------------------------------


def _collect(cfg: Config, gl: GitLab) -> tuple[list, dict, dict, list]:
    """Issues, the latest MR per issue, every run's ledger records per issue, and rejected MRs.

    A re-run works on a new branch (adlc/<iid>-<slug>-r2, ...), so each issue's ledger is read from
    every adlc/<iid>-* branch and the default branch (merged runs), and records seen twice are kept once."""
    issues = [i for i in gl.issues(state="all") if any(lb.startswith("adlc::") for lb in i["labels"])]
    all_mrs = sorted(gl.merge_requests("all"), key=lambda m: m["iid"])
    mrs: dict[int, dict] = {}
    for m in all_mrs:
        iid = repo.iid_from_branch(m["source_branch"])
        if iid:
            mrs[iid] = m
    ledgers: dict[int, list] = {}
    rejections = []
    for i in issues:
        iid = i["iid"]
        seen: dict[str, dict] = {}
        for ref in [*gl.branches(f"^adlc/{iid}-"), cfg.default_branch]:
            try:
                text = gl.raw_file(f"adlc/{iid}/ledger.jsonl", ref).decode()
            except GitLabError:
                continue
            for rec in ledger.read_text(text):
                seen.setdefault(json.dumps(rec, sort_keys=True), rec)
        if seen:
            ledgers[iid] = sorted(seen.values(), key=lambda r: r.get("started_at") or "")
        notes = None
        for m in all_mrs:
            if m["state"] != "closed" or repo.iid_from_branch(m["source_branch"]) != iid:
                continue
            notes = notes if notes is not None else [n["body"] for n in gl.issue_notes(iid)
                                                     if "ADLC · rejected" in n["body"]]
            reason = next((n.split("Reason:", 1)[-1].strip() for n in reversed(notes) if m["web_url"] in n), "")
            rejections.append({"issue": iid, "mr": m["iid"], "reason": reason or "no reason recorded"})
    return issues, mrs, ledgers, rejections


def cmd_metrics(cfg: Config, args: argparse.Namespace) -> int:
    issues, mrs, ledgers, _ = _collect(cfg, connect(cfg))
    text = metrics.render(metrics.compute(issues, mrs, ledgers))
    cfg.reports.mkdir(exist_ok=True)
    (cfg.reports / "metrics.md").write_text(text, encoding="utf-8")
    print(text + "\nwritten to reports/metrics.md")
    return 0


def cmd_failures(cfg: Config, args: argparse.Namespace) -> int:
    issues, mrs, ledgers, rejections = _collect(cfg, connect(cfg))
    text = metrics.render_failures(metrics.compute(issues, mrs, ledgers), rejections)
    cfg.reports.mkdir(exist_ok=True)
    (cfg.reports / "failures.md").write_text(text, encoding="utf-8")
    print(text + "\nwritten to reports/failures.md")
    return 0


def cmd_status(cfg: Config, args: argparse.Namespace) -> int:
    print(f"agent       {cfg.agent_mode}" + ("" if cfg.agent_mode == "replay" else
                                             f" (claude -p on OpenRouter, default model {cfg.models['default']})"))
    try:
        prov = replay.manifest(cfg)["recording"]["provenance"]
    except FileNotFoundError:
        prov = "missing"
    print(f"recording   {cfg.scenario} ({prov})")
    print(f"gitlab      {'offline fake (ADLC_OFFLINE=1)' if cfg.offline else (cfg.gitlab_url or 'not set')}"
          f"  project {cfg.project or '-'}  token {'set' if cfg.gitlab_token else 'not set'}")
    print(f"branch      {repo.current_branch(cfg.root)} @ {repo.head(cfg.root)[:10]}")
    print(f"prompts     {', '.join(sorted(p.stem for p in cfg.prompts.glob('*.md'))) or 'none'}")
    ci = (cfg.root / ".gitlab-ci.yml").read_text(encoding="utf-8") if (cfg.root / ".gitlab-ci.yml").exists() else ""
    jobs = [j for j in ("factory-check", "pickup", *stages.STAGES, "close-out") if f"\n{j}:" in "\n" + ci]
    print(f"ci jobs     {', '.join(jobs) or 'none'}")
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m factory", description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True, metavar="<command>")

    def add(name: str, fn, help_: str, *opts: tuple) -> None:
        sp = sub.add_parser(name, help=help_)
        for flags, kw in opts:
            sp.add_argument(*flags, **kw)
        sp.set_defaults(fn=fn)

    issue_opt = (("--issue",), {"type": int, "default": None, "help": "issue iid"})
    no_push = (("--no-push",), {"action": "store_true", "help": "commit locally, do not push"})
    add("intake", cmd_intake, "interview with Mary; writes intake/intent.md and interview.md",
        (("--recorded",), {"action": "store_true", "help": "replay: use the recorded answers"}))
    add("intent-lint", cmd_intent_lint, "check intent.md", (("path",), {"nargs": "?"}))
    add("ticket", cmd_ticket, "create the GitLab issue from intent.md (label adlc::draft)",
        (("path",), {"nargs": "?"}))
    add("ready", cmd_ready, "the requester signs an issue: label adlc::ready (removes adlc::draft)",
        (("--issue",), {"type": int, "required": True}))
    add("tickets", cmd_tickets, "list issues by adlc:: label")
    add("ci-lint", cmd_ci_lint, "validate .gitlab-ci.yml with the GitLab CI lint API")
    add("trigger", cmd_trigger, "run the pickup pipeline now for one issue",
        (("--issue",), {"type": int, "required": True}))
    add("pipeline", cmd_pipeline, "status of the latest pipeline", issue_opt)
    add("schedule", cmd_schedule, "create the pickup pipeline schedule",
        (("--cron",), {"default": "*/10 * * * *"}))
    add("project-setup", cmd_project_setup, "labels, protected branches, factory token, CI/CD variables, schedule",
        (("--ci-gitlab-url",), {"default": None, "help": "GitLab URL as CI jobs reach it"}),
        (("--reuse-token",), {"action": "store_true", "help": "use your token instead of a Developer bot token"}),
        (("--no-schedule",), {"action": "store_true"}), (("--cron",), {"default": "*/10 * * * *"}),
        (("--force",), {"action": "store_true", "help": "overwrite CI/CD variables that already exist"}))
    add("specs-lint", cmd_specs_lint, "check adlc/<iid>/specs.md in this checkout (as the specs job does)",
        issue_opt)
    add("pickup", cmd_pickup, "take the oldest adlc::ready issue and start its pipeline", issue_opt, no_push,
        (("--no-pipeline",), {"action": "store_true"}))
    add("checkout", cmd_checkout, "check out an issue branch at its latest commit (CI)", issue_opt)
    add("stage", cmd_stage, "run one stage for an issue",
        (("name",), {"choices": ["pickup", *stages.STAGES]}), issue_opt, no_push,
        (("--no-pipeline",), {"action": "store_true", "help": argparse.SUPPRESS}))
    add("reconcile", cmd_reconcile, "label issues done/rejected after the approver acts on the MR")
    add("metrics", cmd_metrics, "reports/metrics.md from ledgers and the GitLab API")
    add("failures", cmd_failures, "reports/failures.md: failed stage runs to classify")
    add("status", cmd_status, "factory mode, GitLab target, prompts, CI jobs")
    args = p.parse_args(argv)
    try:
        cfg = load()
        return args.fn(cfg, args)
    except stages.StageFailed as exc:
        print(f"factory: {exc}", file=sys.stderr)
        return 1
    except (GitLabError, FileNotFoundError, ValueError, repo.GitError, LookupError) as exc:
        print(f"factory: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    os.environ.setdefault("PYTHONUNBUFFERED", "1")
    raise SystemExit(main())
