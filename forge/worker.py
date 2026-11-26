"""Worker contract: one task -> one git worktree -> one agent run -> one committed diff.

    task file in      tasks/<task>.md (+ its spec and an AGENTS.md pointer form the prompt)
    workspace         .forge/worktrees/<run_id> on branch forge/<run_id>, from the base branch
    agent             replay:<candidate> applies replays/<task>/<candidate>.patch;
                      any other command runs headless with the prompt as its final argument
    limits            timeout_s kills the agent; max_turns / max_cost_usd checked when reported
    outputs           .forge/transcripts/<run_id>.log, a commit on forge/<run_id>, a ledger record
"""

from __future__ import annotations

import os
import re
import shlex
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from forge import gates, git, ledger, report, specs
from forge.config import Config

TURNS_RE = re.compile(r'"?(?:num_turns|turns)"?\s*[:=]\s*(\d+)')
COST_RE = re.compile(r'"?(?:total_cost_usd|cost_usd)"?\s*[:=]\s*([0-9]+(?:\.[0-9]+)?)')
HIDDEN_FROM_AGENTS = "tests/holdout"
REPLAY_BASE_RE = re.compile(r"forge-replay-base:\s*([0-9a-f]{7,40})")


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def new_run_id(task: str) -> str:
    return f"{task}-{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%f')[:-3]}"


def resolve_agent(cfg: Config, agent: str | None) -> str:
    agent = agent or os.environ.get("FORGE_AGENT") or cfg.agent_command
    return "replay:good" if agent == "replay" else agent


def agent_name(agent: str) -> str:
    if agent.startswith("replay:"):
        return agent
    return Path(shlex.split(agent)[0]).name


def task_path(cfg: Config, task: str) -> Path:
    path = cfg.root / "tasks" / f"{task}.md"
    if not path.exists():
        spec_id = specs.spec_of_task(task)
        raise FileNotFoundError(
            f"{path.relative_to(cfg.root)} not found; create it with make plan SPEC={spec_id}")
    return path


def build_prompt(cfg: Config, task: str) -> str:
    spec_id = specs.spec_of_task(task)
    spec_file = specs.spec_path(cfg.root, spec_id)
    spec_text = spec_file.read_text(encoding="utf-8") if spec_file.exists() else "(spec missing)"
    return (
        f"You are a coding agent in a software factory. Implement task {task} in this repository.\n"
        "Read AGENTS.md first: it lists the commands, conventions, and the paths you must not "
        "change. Work only in this directory. Do not commit; the factory commits your diff.\n"
        f"When done, `make test` and `make acceptance SPEC={spec_id}` should pass.\n\n"
        f"=== TASK tasks/{task}.md ===\n{task_path(cfg, task).read_text(encoding='utf-8')}\n"
        f"=== SPEC specs/{spec_id}.md ===\n{spec_text}\n"
    )


def worktree_path(cfg: Config, run_id: str) -> Path:
    return cfg.worktrees / run_id


def ensure_worktree(cfg: Config, run_id: str) -> Path:
    """Recreate a pruned worktree from its branch (for re-gating)."""
    path = worktree_path(cfg, run_id)
    if not path.exists():
        git.git(cfg.root, "worktree", "add", str(path), f"forge/{run_id}")
    return path


def _hide_holdout(workdir: Path) -> None:
    files = git.git(workdir, "ls-files", HIDDEN_FROM_AGENTS).split()
    if files:
        git.git(workdir, "update-index", "--skip-worktree", *files)
        shutil.rmtree(workdir / HIDDEN_FROM_AGENTS)


def _create_worktree(cfg: Config, run_id: str, base: str) -> Path:
    workdir = worktree_path(cfg, run_id)
    git.git(cfg.root, "worktree", "add", "-q", "-b", f"forge/{run_id}", str(workdir), base)
    _hide_holdout(workdir)
    return workdir


def _apply(patch: Path, workdir: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", "apply", "--whitespace=nowarn", str(patch)], cwd=workdir,
                          capture_output=True, text=True)


def _replay(cfg: Config, task: str, candidate: str, run_id: str, base: str) -> tuple[int, str, str]:
    """Apply a recorded patch. Returns (exit code, transcript, base commit used).

    Patches are recorded against a fixed commit (forge-replay-base in the header). When a
    patch no longer applies to the current main (the feature was merged), the run's worktree
    is recreated from that commit so the same candidate can still be run and gated.
    """
    patch = cfg.root / "replays" / task / f"{candidate}.patch"
    if not patch.exists():
        available = sorted(p.stem for p in (cfg.root / "replays" / task).glob("*.patch"))
        listing = ", ".join(available) or "none"
        return 1, f"no replay {patch.relative_to(cfg.root)}; available: {listing}", base
    header = patch.read_text(encoding="utf-8").split("\ndiff --git", 1)[0]
    workdir = worktree_path(cfg, run_id)
    proc = _apply(patch, workdir)
    log = f"$ git apply {patch.relative_to(cfg.root)}\n{proc.stdout}{proc.stderr}"
    recorded = REPLAY_BASE_RE.search(header)
    if proc.returncode != 0 and recorded and git.ref_exists(cfg.root, f"{recorded.group(1)}^{{commit}}"):
        remove_worktree(cfg, run_id)
        git.git(cfg.root, "branch", "-D", f"forge/{run_id}")
        base = git.git(cfg.root, "rev-parse", recorded.group(1)).strip()
        workdir = _create_worktree(cfg, run_id, base)
        proc = _apply(patch, workdir)
        log += (f"patch does not apply to main; worktree recreated from recorded base {base[:10]}\n"
                f"$ git apply {patch.relative_to(cfg.root)}\n{proc.stdout}{proc.stderr}")
    return proc.returncode, f"{log}\n{header}\n", base


def _run_command(cfg: Config, agent: str, prompt: str, workdir: Path) -> tuple[int, str, bool]:
    cmd = [*shlex.split(agent), prompt]
    try:
        proc = subprocess.run(cmd, cwd=workdir, capture_output=True, text=True,
                              timeout=cfg.timeout_s, stdin=subprocess.DEVNULL)
        return proc.returncode, f"$ {agent} <prompt>\n{proc.stdout}\n{proc.stderr}", False
    except subprocess.TimeoutExpired as exc:
        out = (exc.stdout or b"").decode() if isinstance(exc.stdout, bytes) else (exc.stdout or "")
        return -1, f"$ {agent} <prompt>\n{out}\nKILLED after timeout_s={cfg.timeout_s}", True
    except FileNotFoundError:
        return 127, f"agent command not found: {cmd[0]}", False


def _last_number(pattern: re.Pattern[str], text: str) -> float | None:
    found = pattern.findall(text)
    return float(found[-1]) if found else None


def run_task(cfg: Config, task: str, agent: str | None = None, gate: bool = True) -> dict[str, Any]:
    agent = resolve_agent(cfg, agent)
    prompt = build_prompt(cfg, task)
    run_id = new_run_id(task)
    workdir = worktree_path(cfg, run_id)
    base = git.head(cfg.root)
    for d in (cfg.worktrees, cfg.transcripts, cfg.prompts):
        d.mkdir(parents=True, exist_ok=True)
    _create_worktree(cfg, run_id, base)
    (cfg.prompts / f"{run_id}.md").write_text(prompt, encoding="utf-8")

    record: dict[str, Any] = {
        "run_id": run_id, "task": task, "spec": specs.spec_of_task(task),
        "agent": agent_name(agent), "started_at": now(), "ended_at": None,
        "turns": None, "cost_usd": None, "diff_lines": 0, "gates": {},
        "verdict": "error", "merged": None, "base": base, "branch": f"forge/{run_id}",
    }
    timed_out = False
    if agent.startswith("replay:"):
        code, transcript, base = _replay(cfg, task, agent.split(":", 1)[1], run_id, base)
        record["base"] = base
    else:
        code, transcript, timed_out = _run_command(cfg, agent, prompt, workdir)
    (cfg.transcripts / f"{run_id}.log").write_text(transcript, encoding="utf-8")
    record["ended_at"] = now()
    turns, cost = _last_number(TURNS_RE, transcript), _last_number(COST_RE, transcript)
    record["turns"] = int(turns) if turns is not None else None
    record["cost_usd"] = cost

    git.git(workdir, "add", "-A")
    if git.git(workdir, "status", "--porcelain").strip():
        git.git(workdir, "commit", "-q", "-m", f"forge: {run_id} ({record['agent']})")
    record["diff_lines"] = git.numstat_lines(workdir, base)

    over_budget = []
    if timed_out:
        over_budget.append(f"timeout {cfg.timeout_s}s")
    if record["turns"] is not None and record["turns"] > cfg.max_turns:
        over_budget.append(f"turns {record['turns']} > {cfg.max_turns}")
    if record["cost_usd"] is not None and record["cost_usd"] > cfg.max_cost_usd:
        over_budget.append(f"cost ${record['cost_usd']} > ${cfg.max_cost_usd}")

    if over_budget:
        record["verdict"] = "budget"
        record["error"] = "; ".join(over_budget)
    elif code != 0:
        record["error"] = f"agent exited with code {code}"
    elif record["diff_lines"] == 0:
        record["error"] = "agent produced no changes"
    ledger.upsert(cfg.ledger_path, record)
    if gate and not over_budget and code == 0 and record["diff_lines"]:
        record = gate_run(cfg, record)
    return record


def gate_run(cfg: Config, record: dict[str, Any]) -> dict[str, Any]:
    workdir = ensure_worktree(cfg, record["run_id"])
    ctx = gates.GateContext(cfg=cfg, workdir=workdir, base=record["base"],
                            head=f"forge/{record['run_id']}", spec=record["spec"],
                            task=record["task"])
    results = gates.run_gates(ctx)
    record = dict(record, gates={r.name: {"status": r.status, "reason": r.reason} for r in results},
                  verdict=gates.verdict(results))
    record.pop("error", None)
    report.write(cfg.reports, record, [r.to_dict() for r in results])
    ledger.upsert(cfg.ledger_path, record)
    return record


def remove_worktree(cfg: Config, run_id: str) -> None:
    path = worktree_path(cfg, run_id)
    if path.exists():
        git.git(cfg.root, "worktree", "remove", "--force", str(path))
