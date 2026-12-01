"""ADLC factory CLI: commands used by make targets and GitHub Actions."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from factory import agent, gates, ledger, lint, metrics, replay, repo, stages
from factory.config import LABELS, Config, label, load
from factory.github import GitHub, GitHubError

INTAKE_DIR = "intake"


def connect(cfg: Config) -> GitHub:
    """Return the repository's GitHub client, or the persistent offline fake."""
    if cfg.offline:
        from factory import fakegithub

        store = fakegithub.Store(cfg.state_dir / "offline" / "github.json", repo=cfg.root)
        url, _ = fakegithub.serve(store)
        return GitHub(url, fakegithub.TOKEN, fakegithub.REPOSITORY)
    return GitHub(cfg.github_api_url, cfg.github_token, cfg.repository)


def push_remote(cfg: Config, no_push: bool) -> str | None:
    if cfg.offline or no_push:
        return None
    return "origin"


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
    questions = replay.questions(cfg)
    info = replay.stage_info(cfg, "intake")
    interactive = sys.stdin.isatty() and not args.recorded
    print(f"Intake (replay of {cfg.scenario}, {info['provenance']} recording). Mary, the Business Analyst "
          f"(bmad-agent-analyst), interviews you from {cfg.brief}.")
    print("Answer each question; press Enter to use the requester's recorded answer.\n")
    lines = [f"# Interview: {cfg.scenario}", "",
             f"Mary (bmad-agent-analyst, replay) with the requester, starting from `{cfg.brief}`.", ""]
    for number, item in enumerate(questions, 1):
        print(f"Mary ({number}/{len(questions)}): {item['q']}")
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
        lines += [f"**Q{number} (Mary):** {item['q']}", "",
                  f"**A{number} (requester):** {answer}", ""]
    (out / "interview.md").write_text("\n".join(lines), encoding="utf-8")
    replay.copy(cfg, "intake/intent.md", out / "intent.md")
    print(f"Mary wrote {INTAKE_DIR}/intent.md and {INTAKE_DIR}/interview.md. "
          "Review intent.md, then run: make intent-lint ticket")
    return 0


def _intent_path(cfg: Config, path: str | None) -> Path:
    return Path(path) if path else cfg.root / INTAKE_DIR / "intent.md"


def cmd_intent_lint(cfg: Config, args: argparse.Namespace) -> int:
    path = _intent_path(cfg, args.path)
    if not path.exists():
        print(f"{path} not found: run make intake first")
        return 1
    problems = lint.intent(path.read_text(encoding="utf-8"))
    for problem in problems:
        print(f"  - {problem}")
    print(f"{path.name}: OK" if not problems else f"{path.name}: {len(problems)} problem(s)")
    return 1 if problems else 0


def cmd_ticket(cfg: Config, args: argparse.Namespace) -> int:
    path = _intent_path(cfg, args.path)
    if cmd_intent_lint(cfg, args):
        print("fix intent.md first: the requester signs the issue made from it")
        return 1
    gh = connect(cfg)
    text = path.read_text(encoding="utf-8")
    gh.ensure_labels({name: color for name, color in LABELS.values()})
    issue = gh.create_issue(lint.title_of(text), text, [label("draft")])
    interview = path.parent / "interview.md"
    if interview.exists():
        gh.comment_issue(issue["number"], "Interview transcript (intake):\n\n"
                         + interview.read_text(encoding="utf-8"))
    print(f"issue #{issue['number']} created with label {label('draft')}: {issue['html_url']}")
    print(f"The requester reads it on GitHub and signs it by adding {label('ready')} "
          f"(or: make ready ISSUE={issue['number']}). Pickup ignores drafts.")
    return 0


def cmd_ready(cfg: Config, args: argparse.Namespace) -> int:
    gh = connect(cfg)
    gh.ensure_labels({name: color for name, color in LABELS.values()})
    issue = gh.issue(args.issue)
    problems = lint.intent(issue.get("body") or "")
    if problems:
        for problem in problems:
            print(f"  - {problem}")
        print(f"#{args.issue}: the body does not lint as intent.md; fix it before signing")
        return 1
    others = [label(name) for name in LABELS if name != "ready" and label(name) in issue["labels"]]
    gh.update_issue(args.issue, add=[label("ready")], remove=others)
    print(f"#{args.issue} labelled {label('ready')}: the next pickup takes it "
          f"(or now: make trigger ISSUE={args.issue})")
    return 0


def cmd_specs_lint(cfg: Config, args: argparse.Namespace) -> int:
    number = args.issue or repo.iid_from_branch(repo.current_branch(cfg.root))
    if not number:
        print("which issue? pass ISSUE=<number> (or check out its adlc/<number>-... branch)")
        return 1
    path = cfg.root / f"adlc/{number}/specs.md"
    if not path.exists():
        print(f"{path.relative_to(cfg.root)} not found: check out the issue branch after the specs job")
        return 1
    text = path.read_text(encoding="utf-8")
    problems = lint.specs(text, cfg.root, stages.sample_subscribers(stages.sample_data(cfg.root)))
    items = lint.open_items(text)
    for problem in problems:
        print(f"  - {problem}")
    for question in items.blocking:
        print(f"  open question (blocking) {question}")
    for question in items.questions:
        print(f"  open question: {question}")
    print(f"{path.name}: OK" if not problems else f"{path.name}: {len(problems)} problem(s)")
    return 1 if problems else 0


def cmd_tickets(cfg: Config, args: argparse.Namespace) -> int:
    issues = [item for item in connect(cfg).issues(state="all")
              if any(name.startswith("adlc::") for name in item["labels"])]
    if not issues:
        print("no issues with an adlc:: label yet: make ticket")
    for issue in issues:
        labels = ",".join(name for name in issue["labels"] if name.startswith("adlc::"))
        print(f"#{issue['number']:<4} {labels:<20} {issue['state']:<7} {issue['title'][:60]}")
    return 0


def cmd_actions_lint(cfg: Config, args: argparse.Namespace) -> int:
    import yaml

    paths = sorted((cfg.root / ".github/workflows").glob("*.yml"))
    for path in paths:
        yaml.safe_load(path.read_text(encoding="utf-8"))
        print(f"{path.relative_to(cfg.root)}: valid")
    if not paths:
        print("no workflows found")
        return 1
    return 0


def cmd_trigger(cfg: Config, args: argparse.Namespace) -> int:
    run = connect(cfg).dispatch_workflow("pickup.yml", cfg.default_branch,
                                         {"issue": str(args.issue)})
    print(f"pickup dispatched for issue #{args.issue}: {run.get('html_url', '')}")
    return 0


def cmd_runs(cfg: Config, args: argparse.Namespace) -> int:
    gh = connect(cfg)
    runs = gh.workflow_runs()
    if args.issue:
        prefix = f"adlc/{args.issue}-"
        runs = [run for run in runs if (run.get("head_branch") or "").startswith(prefix)
                or str(run.get("inputs", {}).get("issue")) == str(args.issue)]
    if not runs:
        print("no workflow runs yet")
        return 0
    run = runs[0]
    print(f"run {run['id']} on {run.get('head_branch')}: "
          f"{run.get('conclusion') or run.get('status')}  {run.get('html_url', '')}")
    for job in sorted(gh.workflow_jobs(run["id"]), key=lambda item: item["id"]):
        print(f"  {job['name']:<24} {job.get('conclusion') or job.get('status')}")
    return 0


def cmd_project_setup(cfg: Config, args: argparse.Namespace) -> int:
    """Create labels, required default-branch protection, and non-secret Actions variables."""
    gh = connect(cfg)
    gh.ensure_labels({name: color for name, color in LABELS.values()})
    print("labels      " + ", ".join(name for name, _ in LABELS.values()))
    gh.protect_branch(cfg.default_branch, required_check="ADLC exact head")
    print(f"protected   {cfg.default_branch}: pull request, one approval, "
          "ADLC exact head required, no force push")
    existing = set() if args.force else gh.variable_names()
    variables = {
        "ADLC_AGENT": cfg.env.get("ADLC_AGENT") or "replay",
        "ADLC_IMAGE": cfg.image,
        **{key: value for key, value in cfg.env.items()
           if key.startswith("ADLC_MODEL") and value},
    }
    for key, value in variables.items():
        if key in existing:
            print(f"variable    {key} kept (exists; FORCE=1 overwrites)")
            continue
        gh.set_variable(key, value)
        print(f"variable    {key} = {value}")
    print("secrets     add OPENROUTER_API_KEY in repository Actions secrets for real agent runs; "
          "GITHUB_TOKEN is supplied by Actions")
    return 0


def cmd_pickup(cfg: Config, args: argparse.Namespace) -> int:
    gh = connect(cfg)
    number = args.issue or (int(cfg.env["ADLC_ISSUE"]) if cfg.env.get("ADLC_ISSUE") else None)
    stages.pickup(cfg, gh, push_remote(cfg, args.no_push),
                  start_workflow=not args.no_workflow, number=number)
    return 0


def _issue_and_branch(cfg: Config, gh: GitHub, issue_arg: int | None) -> tuple[int, str]:
    branch_env = cfg.env.get("GITHUB_HEAD_REF") or cfg.env.get("GITHUB_REF_NAME", "")
    number = issue_arg or (int(cfg.env["ADLC_ISSUE"]) if cfg.env.get("ADLC_ISSUE") else None) \
        or repo.iid_from_branch(branch_env) or repo.iid_from_branch(repo.current_branch(cfg.root))
    if not number:
        raise ValueError("which issue? pass ISSUE=<number> (or run on an adlc/<number>-... branch)")
    if repo.iid_from_branch(branch_env) == number:
        return number, branch_env
    current = repo.current_branch(cfg.root)
    if repo.iid_from_branch(current) == number:
        return number, current
    names = gh.branches(f"adlc/{number}-") if not cfg.offline else [
        name for name in repo.git(cfg.root, "branch", "--list", "--format=%(refname:short)",
                                  f"adlc/{number}-*").splitlines() if name]
    if not names:
        raise ValueError(f"no branch adlc/{number}-* yet: the pickup workflow creates it")
    return number, sorted(names)[-1]


def cmd_checkout(cfg: Config, args: argparse.Namespace) -> int:
    gh = connect(cfg)
    number, branch = _issue_and_branch(cfg, gh, args.issue)
    _checkout(cfg, branch)
    print(f"issue #{number}: {branch} at {repo.head(cfg.root)[:10]}")
    return 0


def _checkout(cfg: Config, branch: str) -> None:
    if cfg.offline:
        if repo.current_branch(cfg.root) != branch:
            repo.git(cfg.root, "checkout", "-q", branch)
        return
    default = cfg.default_branch
    repo.git(cfg.root, "fetch", "-q", "origin",
             f"+refs/heads/{branch}:refs/remotes/origin/{branch}",
             f"+refs/heads/{default}:refs/remotes/origin/{default}")
    repo.git(cfg.root, "checkout", "-f", "-q", "-B", branch, f"refs/remotes/origin/{branch}")


def cmd_stage(cfg: Config, args: argparse.Namespace) -> int:
    if args.name == "pickup":
        return cmd_pickup(cfg, args)
    gh = connect(cfg)
    number, branch = _issue_and_branch(cfg, gh, args.issue)
    if repo.current_branch(cfg.root) != branch:
        _checkout(cfg, branch)
    job = stages.Job(cfg, gh, number, gh.issue(number), branch,
                     push_remote(cfg, args.no_push))
    mode = cfg.mode(args.name)
    print(f"stage {args.name} for issue #{number} on {branch} (agent: {mode}"
          + (f", model {cfg.model(args.name)}" if mode != "replay"
             else f", recording {cfg.scenario}") + ")", flush=True)
    if mode != "replay" and not cfg.env.get("OPENROUTER_API_KEY"):
        raise ValueError(f"stage {args.name} runs a real agent but OPENROUTER_API_KEY is not set")
    stages.run(job, args.name)
    print(f"stage {args.name}: done")
    return 0


def cmd_head_check(cfg: Config, args: argparse.Namespace) -> int:
    actual = repo.head(cfg.root)
    if actual != args.expected:
        print(f"head changed: expected {args.expected}, got {actual}")
        return 1
    number = args.issue or repo.iid_from_branch(repo.current_branch(cfg.root))
    if not number:
        raise ValueError("which issue? pass --issue")
    stages.sample_data(cfg.root)
    records = ledger.read(cfg.root, number)
    stories = [(item["story"], item["base"], item["head"]) for item in records
               if item["stage"] == "build" and item["verdict"] == "built"]
    junit_dir = cfg.reports / "junit"
    context = gates.GateContext(cfg, cfg.root, stages.default_branch_ref(cfg),
                                stages.specs_commit(cfg.root), stories, junit_dir)
    results = gates.run_gates(context)
    junit_dir.mkdir(parents=True, exist_ok=True)
    (junit_dir / "gates.xml").write_text(gates.junit_xml(results), encoding="utf-8")
    first = gates.first_failure(results)
    if first:
        print(f"{first.name}: {first.reason}")
        return 1
    print(f"exact head {actual}: all {len(results)} gates passed")
    return 0


def cmd_reconcile(cfg: Config, args: argparse.Namespace) -> int:
    for line in stages.reconcile(cfg, connect(cfg)) or ["nothing to reconcile"]:
        print(line)
    return 0


def _collect(cfg: Config, gh: GitHub) -> tuple[list, dict, dict, list]:
    issues = [item for item in gh.issues(state="all")
              if any(name.startswith("adlc::") for name in item["labels"])]
    pulls = sorted(gh.pull_requests("all"), key=lambda item: item["number"])
    prs: dict[int, dict] = {}
    for pull in pulls:
        number = repo.iid_from_branch(pull["head_branch"])
        if number:
            prs[number] = pull
    ledgers: dict[int, list] = {}
    rejections = []
    for issue in issues:
        number = issue["number"]
        seen: dict[str, dict] = {}
        for ref in [*gh.branches(f"adlc/{number}-"), cfg.default_branch]:
            try:
                text = gh.raw_file(f"adlc/{number}/ledger.jsonl", ref).decode()
            except GitHubError:
                continue
            for record in ledger.read_text(text):
                seen.setdefault(json.dumps(record, sort_keys=True), record)
        if seen:
            ledgers[number] = sorted(seen.values(), key=lambda item: item.get("started_at") or "")
        rejection_notes = None
        for pull in pulls:
            if pull["state"] != "closed" or repo.iid_from_branch(pull["head_branch"]) != number:
                continue
            rejection_notes = rejection_notes if rejection_notes is not None else [
                item["body"] for item in gh.issue_comments(number) if "ADLC · rejected" in item["body"]]
            reason = next((note.split("Reason:", 1)[-1].strip() for note in reversed(rejection_notes)
                           if pull["html_url"] in note), "")
            rejections.append({"issue": number, "pr": pull["number"],
                               "reason": reason or "no reason recorded"})
    return issues, prs, ledgers, rejections


def cmd_metrics(cfg: Config, args: argparse.Namespace) -> int:
    issues, prs, ledgers, _ = _collect(cfg, connect(cfg))
    text = metrics.render(metrics.compute(issues, prs, ledgers))
    cfg.reports.mkdir(exist_ok=True)
    (cfg.reports / "metrics.md").write_text(text, encoding="utf-8")
    print(text + "\nwritten to reports/metrics.md")
    return 0


def cmd_failures(cfg: Config, args: argparse.Namespace) -> int:
    issues, prs, ledgers, rejections = _collect(cfg, connect(cfg))
    text = metrics.render_failures(metrics.compute(issues, prs, ledgers), rejections)
    cfg.reports.mkdir(exist_ok=True)
    (cfg.reports / "failures.md").write_text(text, encoding="utf-8")
    print(text + "\nwritten to reports/failures.md")
    return 0


def cmd_status(cfg: Config, args: argparse.Namespace) -> int:
    print(f"agent       {cfg.agent_mode}" + ("" if cfg.agent_mode == "replay" else
          f" (claude -p on OpenRouter, default model {cfg.models['default']})"))
    try:
        provenance = replay.manifest(cfg)["recording"]["provenance"]
    except FileNotFoundError:
        provenance = "missing"
    print(f"recording   {cfg.scenario} ({provenance})")
    target = "offline fake (ADLC_OFFLINE=1)" if cfg.offline else cfg.repository or "not set"
    print(f"github      {target}  token {'set' if cfg.github_token else 'not set'}")
    print(f"branch      {repo.current_branch(cfg.root)} @ {repo.head(cfg.root)[:10]}")
    print(f"prompts     {', '.join(sorted(path.stem for path in cfg.prompts.glob('*.md'))) or 'none'}")
    workflows = sorted(path.stem for path in (cfg.root / ".github/workflows").glob("*.yml"))
    print(f"workflows   {', '.join(workflows) or 'none'}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m factory", description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True, metavar="<command>")

    def add(name: str, function, help_: str, *options: tuple) -> None:
        command = sub.add_parser(name, help=help_)
        for flags, kwargs in options:
            command.add_argument(*flags, **kwargs)
        command.set_defaults(fn=function)

    issue_opt = (("--issue",), {"type": int, "default": None, "help": "issue number"})
    no_push = (("--no-push",), {"action": "store_true", "help": "commit locally, do not push"})
    no_workflow = (("--no-workflow",), {"action": "store_true", "help": "do not dispatch stage workflow"})
    add("intake", cmd_intake, "interview with Mary; writes intake files",
        (("--recorded",), {"action": "store_true"}))
    add("intent-lint", cmd_intent_lint, "check intent.md", (("path",), {"nargs": "?"}))
    add("ticket", cmd_ticket, "create a draft GitHub issue", (("path",), {"nargs": "?"}))
    add("ready", cmd_ready, "sign an issue with adlc::ready",
        (("--issue",), {"type": int, "required": True}))
    add("tickets", cmd_tickets, "list issues by adlc:: label")
    add("actions-lint", cmd_actions_lint, "parse every GitHub Actions workflow")
    add("trigger", cmd_trigger, "dispatch pickup for one issue",
        (("--issue",), {"type": int, "required": True}))
    add("runs", cmd_runs, "status of the latest workflow run", issue_opt)
    add("project-setup", cmd_project_setup, "labels, branch protection, and Actions variables",
        (("--force",), {"action": "store_true"}))
    add("specs-lint", cmd_specs_lint, "check adlc/<number>/specs.md", issue_opt)
    add("pickup", cmd_pickup, "take the oldest ready issue", issue_opt, no_push, no_workflow)
    add("checkout", cmd_checkout, "check out an issue branch at its latest commit", issue_opt)
    add("stage", cmd_stage, "run one stage for an issue",
        (("name",), {"choices": ["pickup", *stages.STAGES]}), issue_opt, no_push, no_workflow)
    add("head-check", cmd_head_check, "run gates on the exact pull request head",
        (("--expected",), {"required": True}), issue_opt)
    add("reconcile", cmd_reconcile, "close out merged or rejected pull requests")
    add("metrics", cmd_metrics, "write reports/metrics.md")
    add("failures", cmd_failures, "write reports/failures.md")
    add("status", cmd_status, "factory mode, GitHub target, prompts, workflows")
    args = parser.parse_args(argv)
    try:
        cfg = load()
        return args.fn(cfg, args)
    except stages.StageFailed as exc:
        print(f"factory: {exc}", file=sys.stderr)
        return 1
    except (GitHubError, FileNotFoundError, ValueError, repo.GitError, LookupError) as exc:
        print(f"factory: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    os.environ.setdefault("PYTHONUNBUFFERED", "1")
    raise SystemExit(main())
