"""forge: a small teaching software factory.  Usage: python -m forge <command> [options]"""

from __future__ import annotations

import argparse
import importlib.util
import os
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from forge import config, gates, git, ledger, metrics, report, specs, worker
from forge.config import Config


def _rel(cfg: Config, path: Path) -> str:
    try:
        return str(path.relative_to(cfg.root))
    except ValueError:
        return str(path)


def _summary_row(r: dict) -> tuple[str, ...]:
    failed = metrics.first_failed_gate(r) if r["verdict"] != "accepted" else "-"
    reason = metrics.failure_reason(r) if r["verdict"] != "accepted" else "all gates passed"
    return (r["run_id"], r["agent"], r["verdict"], failed, reason)


def _print_table(header: tuple[str, ...], rows: list[tuple[str, ...]]) -> None:
    widths = [max(len(str(x)) for x in col) for col in zip(header, *rows, strict=False)]
    widths[-1] = min(widths[-1], 60)
    fmt = "  ".join(f"{{:<{w}}}" for w in widths)
    print(fmt.format(*header))
    print(fmt.format(*("-" * w for w in widths)))
    for row in rows:
        print(fmt.format(*(str(x)[:60] for x in row)))


def _tasks_for(cfg: Config, task_or_spec: str) -> list[str]:
    if specs.SPEC_ID_RE.match(task_or_spec):
        return sorted(p.name for p in (cfg.root / "replays").glob(f"{task_or_spec}-T*") if p.is_dir())
    return [task_or_spec]


def _candidates(cfg: Config, task: str) -> list[str]:
    order = ["good"]  # good first, then alphabetical
    found = sorted(p.stem for p in (cfg.root / "replays" / task).glob("*.patch"))
    return [c for c in order if c in found] + [c for c in found if c not in order]


# --- Lab 01 ------------------------------------------------------------------------------


def cmd_gate_all(cfg: Config, args: argparse.Namespace) -> int:
    tasks = _tasks_for(cfg, args.task)
    if not tasks:
        print(f"no replays for {args.task} under replays/")
        return 1
    rows = []
    for task in tasks:
        for cand in _candidates(cfg, task):
            print(f"running {task} with replay:{cand} ...", flush=True)
            rows.append(_summary_row(worker.run_task(cfg, task, f"replay:{cand}")))
    print()
    _print_table(("run_id", "agent", "verdict", "failed gate", "reason"), rows)
    accepted = sum(1 for r in rows if r[2] == "accepted")
    print(f"\n{accepted} accepted, {len(rows) - accepted} rejected. "
          f"Reports in {_rel(cfg, cfg.reports)}/, ledger in {_rel(cfg, cfg.ledger_path)}")
    return 0


def cmd_report(cfg: Config, args: argparse.Namespace) -> int:
    run = ledger.get(cfg.ledger_path, args.run)
    print(report.render(report.load(cfg.reports, run["run_id"])), end="")
    return 0


def cmd_ledger(cfg: Config, args: argparse.Namespace) -> int:
    runs = sorted(ledger.read(cfg.ledger_path), key=lambda r: r["started_at"])
    if not runs:
        print("ledger is empty: run make demo")
        return 0
    rows = [(r["run_id"], r["task"], r["agent"], r["verdict"], str(r["diff_lines"]),
             "-" if r.get("cost_usd") is None else f"{r['cost_usd']:.2f}",
             "yes" if r.get("merged") else "") for r in runs]
    _print_table(("run_id", "task", "agent", "verdict", "lines", "cost", "merged"), rows)
    print(f"\n{len(runs)} runs in {_rel(cfg, cfg.ledger_path)}")
    return 0


# --- Lab 02 ------------------------------------------------------------------------------


def _lint(cfg: Config, ids: list[str]) -> bool:
    ok = True
    for spec_id in ids:
        res = specs.lint(cfg.root, spec_id)
        print(f"{spec_id}: {'OK' if res.ok else f'{len(res.errors)} problem(s)'}")
        for e in res.errors:
            print(f"  - {e}")
        ok &= res.ok
    return ok


def cmd_spec_lint(cfg: Config, args: argparse.Namespace) -> int:
    return 0 if _lint(cfg, [args.spec] if args.spec else specs.spec_ids(cfg.root)) else 1


def cmd_acceptance(cfg: Config, args: argparse.Namespace) -> int:
    files = specs.acceptance_tests(cfg.root, args.spec)
    if not files:
        print(f"no tests/acceptance/{specs.acceptance_test_name(args.spec)} found")
        return 1
    return subprocess.call([sys.executable, "-m", "pytest", *map(str, files), "-q", "-p",
                            "no:cacheprovider"], cwd=cfg.root)


def cmd_plan(cfg: Config, args: argparse.Namespace) -> int:
    for path, written in specs.plan(cfg.root, args.spec, force=args.force):
        print(f"{'wrote ' if written else 'kept  '} {_rel(cfg, path)}"
              f"{'' if written else ' (exists; --force to overwrite)'}")
    return 0


def cmd_context_check(cfg: Config, args: argparse.Namespace) -> int:
    errors = specs.context_check(cfg.root, cfg.forbidden_paths)
    for e in errors:
        print(f"  - {e}")
    print("AGENTS.md: OK" if not errors else f"AGENTS.md: {len(errors)} problem(s)")
    return 1 if errors else 0


# --- Lab 03 ------------------------------------------------------------------------------


def _warn_dirty(cfg: Config) -> None:
    dirty = git.git(cfg.root, "status", "--porcelain", "--", "specs", "tasks", "AGENTS.md",
                    "docs", "rating", "tests").strip()
    if dirty:
        print("warning: uncommitted changes in the main repo are NOT visible to the agent "
              "(worktrees start from the last commit):\n" + dirty, file=sys.stderr)


def _print_run(cfg: Config, r: dict) -> None:
    print(f"run {r['run_id']}: {r['verdict'].upper()}"
          + (f" ({r['error']})" if r.get("error") else ""))
    print(f"  worktree   {_rel(cfg, worker.worktree_path(cfg, r['run_id']))}  (branch {r['branch']})")
    print(f"  transcript {_rel(cfg, cfg.transcripts / (r['run_id'] + '.log'))}")
    for name, g in r.get("gates", {}).items():
        print(f"  gate {name:<24} {g['status']:<5} {g['reason']}")
    if r.get("gates"):
        print(f"  report     {_rel(cfg, cfg.reports / (r['run_id'] + '.md'))}")


def cmd_run(cfg: Config, args: argparse.Namespace) -> int:
    _warn_dirty(cfg)
    r = worker.run_task(cfg, args.task, args.agent, gate=not args.no_gate)
    _print_run(cfg, r)
    if args.no_gate:
        return 1 if r.get("error") else 0
    return 0 if r["verdict"] == "accepted" else 1


def cmd_run_parallel(cfg: Config, args: argparse.Namespace) -> int:
    _warn_dirty(cfg)
    tasks = args.tasks.split()
    with ThreadPoolExecutor(max_workers=len(tasks)) as pool:
        records = list(pool.map(lambda t: worker.run_task(cfg, t, args.agent), tasks))
    for r in records:
        _print_run(cfg, r)
    return 0 if all(r["verdict"] == "accepted" for r in records) else 1


def cmd_worktrees(cfg: Config, args: argparse.Namespace) -> int:
    runs = {r["run_id"]: r for r in ledger.read(cfg.ledger_path)}
    paths = sorted(cfg.worktrees.glob("*")) if cfg.worktrees.exists() else []
    if not paths:
        print("no run worktrees (.forge/worktrees is empty)")
    for p in paths:
        r = runs.get(p.name, {})
        print(f"{_rel(cfg, p)}  branch forge/{p.name}  {r.get('agent', '?')}  {r.get('verdict', '?')}")
    return 0


def cmd_transcript(cfg: Config, args: argparse.Namespace) -> int:
    run = ledger.get(cfg.ledger_path, args.run)
    print((cfg.transcripts / f"{run['run_id']}.log").read_text(encoding="utf-8"), end="")
    return 0


def cmd_prune(cfg: Config, args: argparse.Namespace) -> int:
    runs = {r["run_id"]: r for r in ledger.read(cfg.ledger_path)}
    removed = 0
    for p in sorted(cfg.worktrees.glob("*")) if cfg.worktrees.exists() else []:
        worker.remove_worktree(cfg, p.name)
        removed += 1
    git.git(cfg.root, "worktree", "prune")
    deleted = 0
    for branch in git.git(cfg.root, "branch", "--list", "forge/*", "--format=%(refname:short)").split():
        r = runs.get(branch.removeprefix("forge/"), {})
        if r.get("verdict") != "accepted" or r.get("merged"):
            git.git(cfg.root, "branch", "-D", branch)
            deleted += 1
    print(f"removed {removed} worktree(s), deleted {deleted} branch(es); "
          "kept branches of accepted, unmerged runs")
    return 0


# --- Lab 04 ------------------------------------------------------------------------------


def cmd_gate(cfg: Config, args: argparse.Namespace) -> int:
    r = worker.gate_run(cfg, ledger.get(cfg.ledger_path, args.run))
    _print_run(cfg, r)
    return 0 if r["verdict"] == "accepted" else 1


def cmd_gates(cfg: Config, args: argparse.Namespace) -> int:
    print("Configured gates (forge.toml [gates] order, fail fast):")
    for i, name in enumerate(cfg.gate_order, 1):
        doc = (gates.GATES[name].__doc__ or "").strip() if name in gates.GATES else "UNKNOWN"
        print(f"  {i}. {name}{'  - ' + doc if doc else ''}")
    unused = [g for g in gates.GATES if g not in cfg.gate_order]
    if unused:
        print("Available, not enabled: " + ", ".join(unused))
    print(f"max_diff_lines={cfg.max_diff_lines}  forbidden_paths={', '.join(cfg.forbidden_paths)}")
    return 0


# --- Lab 05 ------------------------------------------------------------------------------


def _ci_base(cfg: Config, head: str) -> str | None:
    for ref in (cfg.base_branch, f"origin/{cfg.base_branch}"):
        if git.ref_exists(cfg.root, ref):
            return git.git(cfg.root, "merge-base", ref, head).strip()
    return None


def _ci_spec(cfg: Config, branch: str, changed: list[tuple[str, str]]) -> str | None:

    if os.environ.get("FORGE_SPEC"):
        return os.environ["FORGE_SPEC"]
    if m := re.search(r"(FEAT-\d{3})", branch):
        return m.group(1)
    touched = {m.group(1) for _, p in changed if (m := re.search(r"(FEAT-\d{3})", p))}
    return touched.pop() if len(touched) == 1 else None


def cmd_ci(cfg: Config, args: argparse.Namespace) -> int:
    """CI checks on the current checkout, or on a run's branch (--run) as its PR would see them.

    Code under test (specs, tests, gates) comes from `workdir`; acceptance tests always come
    from the main repo's protected copy.
    """
    if args.run:
        record = ledger.get(cfg.ledger_path, args.run)
        workdir = worker.ensure_worktree(cfg, record["run_id"])
        head = branch = record["branch"]
    else:
        workdir, head = cfg.root, "HEAD"
        branch = os.environ.get("FORGE_BRANCH") or git.current_branch(cfg.root)

    steps: list[gates.GateResult] = []
    ready = [s for s in specs.spec_ids(workdir) if specs.status(workdir, s) != "draft"]
    print(f"== spec-lint ({', '.join(ready) or 'no ready specs'})")
    lint_results = [specs.lint(workdir, s) for s in ready]
    for res in lint_results:
        print(f"{res.spec_id}: {'OK' if res.ok else ''}" + "".join(f"\n  - {e}" for e in res.errors))
    ok = all(r.ok for r in lint_results)
    steps.append(gates.GateResult("ci:spec-lint", "pass" if ok else "fail",
                                  f"{len(ready)} non-draft spec(s) linted"))

    test_dirs = [d for d in ("tests/unit", "tests/factory") if (workdir / d).is_dir()]
    print(f"== tests ({', '.join(test_dirs)})")
    code = subprocess.call([sys.executable, "-m", "pytest", *test_dirs, "-q",
                            "-p", "no:cacheprovider"], cwd=workdir,
                           env=dict(os.environ, PYTHONPATH=str(workdir)))
    steps.append(gates.GateResult("ci:tests", "pass" if code == 0 else "fail", ", ".join(test_dirs)))

    done = [s for s in specs.spec_ids(workdir) if specs.status(workdir, s) == "done"]
    files = [f for s in done for f in specs.acceptance_tests(cfg.root, s) if f.exists()]
    print(f"== acceptance regression ({', '.join(done) or 'no done specs'})")
    if files:
        code, out = gates.run_protected_tests(files, workdir)
        print(out)
        steps.append(gates.GateResult("ci:acceptance-regression", "pass" if code == 0 else "fail",
                                      f"{len(files)} done spec(s)", gates._tail(out)))
    else:
        steps.append(gates.GateResult("ci:acceptance-regression", "skip", "no done specs"))

    base = _ci_base(cfg, head)
    run = {"run_id": "ci", "task": None, "agent": f"ci ({branch})", "base": base or "?",
           "spec": None, "diff_lines": 0}
    print(f"== gates on {branch} vs {cfg.base_branch}")
    if base is None:
        steps.append(gates.GateResult("ci:gates", "error", f"base branch {cfg.base_branch} not found"))
    elif base == git.git(cfg.root, "rev-parse", head).strip():
        steps.append(gates.GateResult("ci:gates", "skip", f"no commits ahead of {cfg.base_branch}"))
    else:
        changed = git.changed_files(workdir, base, head)
        run["spec"] = _ci_spec(cfg, branch, changed)
        task = re.search(r"(FEAT-\d{3}-T\d+)", branch)
        run["task"] = task.group(1) if task else None
        run["diff_lines"] = git.numstat_lines(workdir, base, head)
        ctx = gates.GateContext(cfg=cfg, workdir=workdir, base=base, head=head,
                                spec=run["spec"], task=run["task"])
        steps += gates.run_gates(ctx)
    run["verdict"] = gates.verdict(steps)
    md = report.write(cfg.reports, run, [s.to_dict() for s in steps])
    print()
    for s in steps:
        print(f"  {s.name:<26} {s.status:<5} {s.reason}")
    print(f"\nCI {run['verdict'].upper()}  report: {_rel(cfg, md)}  (make pr-report RUN=ci)")
    return 0 if run["verdict"] == "accepted" else 1


def cmd_pr_report(cfg: Config, args: argparse.Namespace) -> int:
    run_id = args.run or ledger.get(cfg.ledger_path, None)["run_id"]
    print(report.render_pr_comment(report.load(cfg.reports, run_id)), end="")
    return 0


def cmd_merge(cfg: Config, args: argparse.Namespace) -> int:
    run = ledger.get(cfg.ledger_path, args.run)
    if run["verdict"] != "accepted":
        print(f"refusing to merge {run['run_id']}: verdict is {run['verdict']}")
        return 1
    if run.get("merged"):
        print(f"{run['run_id']} is already merged")
        return 0
    if git.current_branch(cfg.root) != cfg.base_branch:
        print(f"check out {cfg.base_branch} first")
        return 1
    git.git(cfg.root, "merge", "--no-ff", "-m", f"Merge {run['run_id']} ({run['task']}, "
            f"{run['agent']})", run["branch"])
    run = dict(run, merged=True, merged_at=worker.now())
    ledger.upsert(cfg.ledger_path, run)
    print(f"merged {run['branch']} into {cfg.base_branch}; ledger marked merged=true")

    spec_file = specs.spec_path(cfg.root, run["spec"])
    task_ids = [t for t, _ in specs.TASK_LINE_RE.findall(
        specs.sections(spec_file.read_text(encoding="utf-8")).get("tasks", ""))]
    merged_tasks = {r["task"] for r in ledger.read(cfg.ledger_path) if r.get("merged")}
    if task_ids and set(task_ids) <= merged_tasks and specs.status(cfg.root, run["spec"]) != "done":
        specs.set_status(cfg.root, run["spec"], "done")
        git.git(cfg.root, "commit", "-q", "-m", f"{run['spec']}: status done", "--",
                _rel(cfg, spec_file))
        print(f"all tasks of {run['spec']} merged: spec status set to done "
              "(its acceptance tests now run as regression in make ci)")
    return 0


# --- Lab 06 ------------------------------------------------------------------------------


def cmd_metrics(cfg: Config, args: argparse.Namespace) -> int:
    text = metrics.render_metrics(metrics.compute(ledger.read(cfg.ledger_path)))
    cfg.reports.mkdir(exist_ok=True)
    (cfg.reports / "metrics.md").write_text(text, encoding="utf-8")
    print(text + f"\nwritten to {_rel(cfg, cfg.reports / 'metrics.md')}")
    return 0


def cmd_failures(cfg: Config, args: argparse.Namespace) -> int:
    text = metrics.render_failures(ledger.read(cfg.ledger_path))
    cfg.reports.mkdir(exist_ok=True)
    (cfg.reports / "failures.md").write_text(text, encoding="utf-8")
    print(text + f"\nwritten to {_rel(cfg, cfg.reports / 'failures.md')}")
    return 0


def cmd_holdout(cfg: Config, args: argparse.Namespace) -> int:
    test = cfg.root / "tests" / "holdout" / specs.acceptance_test_name(args.spec).replace(
        ".py", "_holdout.py")
    if not test.exists():
        print(f"{_rel(cfg, test)} not found")
        return 1
    run = ledger.get(cfg.ledger_path, args.run) if args.run else None
    workdir = worker.ensure_worktree(cfg, run["run_id"]) if run else cfg.root
    print(f"holdout {_rel(cfg, test)} against {_rel(cfg, workdir)}")
    code, out = gates.run_protected_tests([test], workdir)
    print(out)
    if run:
        ledger.upsert(cfg.ledger_path, dict(run, holdout="pass" if code == 0 else "fail"))
        if code and run["verdict"] == "accepted":
            print(f"\nESCAPED DEFECT: {run['run_id']} passed every gate but fails held-out cases.")
    return code


def cmd_rerun(cfg: Config, args: argparse.Namespace) -> int:
    previous = [r for r in ledger.read(cfg.ledger_path) if r["task"] == args.task]
    r = worker.run_task(cfg, args.task, args.agent)
    if previous:
        last = max(previous, key=lambda x: x["started_at"])
        print(f"previous run {last['run_id']}: {last['verdict']} "
              f"(failed gate: {metrics.first_failed_gate(last)})")
    _print_run(cfg, r)
    return 0 if r["verdict"] == "accepted" else 1


# --- environment -------------------------------------------------------------------------


def cmd_check_env(cfg: Config, args: argparse.Namespace) -> int:
    checks = [("python >= 3.11", sys.version_info >= (3, 11), sys.version.split()[0])]
    for mod in ("pytest", "ruff", "coverage"):
        checks.append((f"module {mod}", importlib.util.find_spec(mod) is not None, ""))
    gv = git.git(cfg.root, "--version").strip()
    parts = tuple(int(x) for x in gv.split()[2].split(".")[:2])
    checks.append(("git >= 2.30 (worktrees)", parts >= (2, 30), gv))
    checks.append((f"branch {cfg.base_branch} exists", git.ref_exists(cfg.root, cfg.base_branch), ""))
    for name, ok, detail in checks:
        print(f"  [{' OK ' if ok else 'FAIL'}] {name} {detail}")
    return 0 if all(ok for _, ok, _ in checks) else 1


def cmd_urls(cfg: Config, args: argparse.Namespace) -> int:
    runs = ledger.read(cfg.ledger_path)
    last = max(runs, key=lambda r: r["started_at"])["run_id"] if runs else None
    print("No services: the factory is files and git. Open these paths:")
    print(f"  gate reports  {_rel(cfg, cfg.reports)}/<run_id>.md")
    if last:
        print(f"  last report   {_rel(cfg, cfg.reports / (last + '.md'))}")
    print(f"  run ledger    {_rel(cfg, cfg.ledger_path)}")
    print(f"  metrics       {_rel(cfg, cfg.reports / 'metrics.md')}")
    print(f"  transcripts   {_rel(cfg, cfg.transcripts)}/<run_id>.log")
    print(f"  worktrees     {_rel(cfg, cfg.worktrees)}/<run_id>/")
    print("  usage data    data/usage/")
    return 0


def cmd_status(cfg: Config, args: argparse.Namespace) -> int:
    runs = ledger.read(cfg.ledger_path)
    trees = list(cfg.worktrees.glob("*")) if cfg.worktrees.exists() else []
    data = sorted((cfg.root / "data" / "usage").glob("usage-*.jsonl"))
    print(f"python      {sys.version.split()[0]} ({sys.executable})")
    print(f"branch      {git.current_branch(cfg.root)} @ {git.head(cfg.root)[:10]}")
    print(f"agent       {worker.resolve_agent(cfg, None)}")
    print(f"usage data  {len(data)} day file(s) in data/usage/")
    print(f"runs        {len(runs)} in ledger, {len(trees)} worktree(s)")
    for s in specs.spec_ids(cfg.root):
        print(f"spec        {s}: {specs.status(cfg.root, s)}")
    if runs:
        last = max(runs, key=lambda r: r["started_at"])
        print(f"last run    {last['run_id']} {last['agent']} {last['verdict']}")
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m forge", description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True, metavar="<command>")

    def add(name: str, fn, help_: str, *opts: tuple) -> None:
        sp = sub.add_parser(name, help=help_)
        for flags, kw in opts:
            sp.add_argument(*flags, **kw)
        sp.set_defaults(fn=fn)

    run_opt = (("--run",), {"default": None, "help": "run id (default: last run)"})
    spec_req = (("--spec",), {"required": True, "help": "spec id, e.g. FEAT-102"})
    agent_opt = (("--agent",), {"default": None, "help": "replay:<candidate> or an agent command"})
    add("demo", cmd_gate_all, "run and gate every FEAT-101 replay candidate",
        (("--task",), {"default": "FEAT-101-T1"}))
    add("gate-all", cmd_gate_all, "run and gate every replay candidate of a task or spec",
        (("--task",), {"required": True}))
    add("report", cmd_report, "print a gate report", run_opt)
    add("ledger", cmd_ledger, "list runs in the ledger")
    add("spec-lint", cmd_spec_lint, "lint one spec (or all)", (("--spec",), {"default": None}))
    add("acceptance", cmd_acceptance, "run a spec's acceptance tests on the main repo", spec_req)
    add("plan", cmd_plan, "write task files from a spec's Tasks section", spec_req,
        (("--force",), {"action": "store_true"}))
    add("context-check", cmd_context_check, "check AGENTS.md has the required sections")
    add("run", cmd_run, "run one task in a new worktree, then gate it",
        (("--task",), {"required": True}), agent_opt, (("--no-gate",), {"action": "store_true"}))
    add("run-parallel", cmd_run_parallel, "run several tasks at once, one worktree each",
        (("--tasks",), {"required": True, "help": "space-separated task ids"}), agent_opt)
    add("worktrees", cmd_worktrees, "list run worktrees")
    add("transcript", cmd_transcript, "print a run's agent transcript", run_opt)
    add("prune", cmd_prune, "remove worktrees and branches of rejected runs")
    add("gate", cmd_gate, "(re)gate a run", run_opt)
    add("gates", cmd_gates, "list configured gates")
    add("ci", cmd_ci, "spec-lint, tests, acceptance regression, gates on branch vs main",
        (("--run",), {"default": None, "help": "gate this run's branch as its PR would be"}))
    add("pr-report", cmd_pr_report, "gate report as PR comment markdown", run_opt)
    add("merge", cmd_merge, "merge an accepted run branch into main", run_opt)
    add("metrics", cmd_metrics, "write reports/metrics.md from the ledger")
    add("failures", cmd_failures, "failure taxonomy table by gate, task, agent")
    add("holdout", cmd_holdout, "run held-out cases agents never see", spec_req, run_opt)
    add("rerun", cmd_rerun, "run a task again and compare with its last run",
        (("--task",), {"required": True}), agent_opt)
    add("check-env", cmd_check_env, "check python, git, and tools")
    add("urls", cmd_urls, "print report, ledger, and metrics paths")
    add("status", cmd_status, "show factory status")

    args = p.parse_args(argv)
    try:
        cfg = config.load()
        return args.fn(cfg, args)
    except (LookupError, FileNotFoundError, ValueError, git.GitError) as exc:
        print(f"forge: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
