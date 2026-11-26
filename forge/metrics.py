"""Factory metrics and failure taxonomy from the run ledger."""

from __future__ import annotations

from collections import Counter, defaultdict
from datetime import datetime
from statistics import median
from typing import Any

TAXONOMY_HINT = "spec / context / gate / task-size / model"


def _ts(value: str) -> datetime:
    return datetime.fromisoformat(value)


def first_failed_gate(run: dict[str, Any]) -> str:
    for name, g in run.get("gates", {}).items():
        if g["status"] in ("fail", "error"):
            return name
    return {"budget": "(budget)", "error": "(run error)"}.get(run["verdict"], "-")


def failure_reason(run: dict[str, Any]) -> str:
    gate = run.get("gates", {}).get(first_failed_gate(run))
    return gate["reason"] if gate else run.get("error", "")


def _minutes(seconds: float) -> str:
    return f"{seconds / 60:.1f} min" if seconds >= 60 else f"{seconds:.0f} s"


def compute(runs: list[dict[str, Any]]) -> dict[str, Any]:
    total = len(runs)
    verdicts = Counter(r["verdict"] for r in runs)
    accepted = verdicts.get("accepted", 0)

    by_task: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for r in sorted(runs, key=lambda r: r["started_at"]):
        if r.get("gates"):
            by_task[r["task"]].append(r)
    first_pass = sum(1 for rs in by_task.values() if rs[0]["verdict"] == "accepted")

    durations = [(_ts(r["ended_at"]) - _ts(r["started_at"])).total_seconds()
                 for r in runs if r.get("ended_at")]
    lead = [(_ts(r["merged_at"]) - _ts(r["started_at"])).total_seconds()
            for r in runs if r.get("merged") and r.get("merged_at")]
    costs = [r["cost_usd"] for r in runs if r.get("cost_usd") is not None]

    per_agent: dict[str, Counter[str]] = defaultdict(Counter)
    for r in runs:
        per_agent[r["agent"]][r["verdict"]] += 1
    return {
        "runs": total,
        "verdicts": dict(verdicts),
        "acceptance_rate": accepted / total if total else None,
        "tasks_gated": len(by_task),
        "first_pass_rate": first_pass / len(by_task) if by_task else None,
        "gate_failures": dict(Counter(first_failed_gate(r) for r in runs
                                      if r["verdict"] != "accepted")),
        "median_run_s": median(durations) if durations else None,
        "median_lead_time_s": median(lead) if lead else None,
        "merged": sum(1 for r in runs if r.get("merged")),
        "cost_known_runs": len(costs),
        "cost_total_usd": sum(costs) if costs else None,
        "cost_per_accepted_usd": (sum(costs) / accepted) if costs and accepted else None,
        "per_agent": {a: dict(c) for a, c in per_agent.items()},
    }


def _pct(x: float | None) -> str:
    return "n/a" if x is None else f"{x:.0%}"


def render_metrics(m: dict[str, Any]) -> str:
    cpa = m["cost_per_accepted_usd"]
    lines = [
        "# Factory metrics",
        "",
        "| Metric | Value | Definition |",
        "|--------|-------|------------|",
        f"| Runs | {m['runs']} | Ledger records |",
        f"| Acceptance rate | {_pct(m['acceptance_rate'])} | accepted runs / all runs |",
        f"| First-pass gate rate | {_pct(m['first_pass_rate'])} | tasks whose first gated run "
        f"was accepted / tasks gated ({m['tasks_gated']}) |",
        f"| Median run time | {'n/a' if m['median_run_s'] is None else _minutes(m['median_run_s'])}"
        " | agent start to end |",
        f"| Median lead time | "
        f"{'n/a' if m['median_lead_time_s'] is None else _minutes(m['median_lead_time_s'])}"
        f" | run start to merge ({m['merged']} merged) |",
        f"| Cost per accepted change | {'n/a' if cpa is None else f'${cpa:.2f}'} | "
        f"known cost / accepted runs ({m['cost_known_runs']} of {m['runs']} runs report cost) |",
        "",
        "## Verdicts",
        "",
        "| Verdict | Runs |",
        "|---------|------|",
        *[f"| {v} | {n} |" for v, n in sorted(m["verdicts"].items())],
        "",
        "## Gate failures (first failing gate per rejected run)",
        "",
        "| Gate | Runs |",
        "|------|------|",
        *[f"| `{g}` | {n} |" for g, n in sorted(m["gate_failures"].items(), key=lambda x: -x[1])],
        "",
        "## Per agent",
        "",
        "| Agent | Runs | Accepted | Rate |",
        "|-------|------|----------|------|",
    ]
    for agent, c in sorted(m["per_agent"].items()):
        n = sum(c.values())
        lines.append(f"| `{agent}` | {n} | {c.get('accepted', 0)} | "
                     f"{_pct(c.get('accepted', 0) / n)} |")
    return "\n".join(lines) + "\n"


def render_failures(runs: list[dict[str, Any]]) -> str:
    failed = sorted((r for r in runs if r["verdict"] != "accepted"), key=lambda r: r["started_at"])
    lines = [
        "# Failure taxonomy",
        "",
        f"Fill the Class column with one of: {TAXONOMY_HINT}. "
        "Fix each failure at its class: a rule in AGENTS.md, a spec criterion, a gate, "
        "a smaller task, or a different model.",
        "",
        "| Run | Task | Agent | Failed gate | Reason | Class |",
        "|-----|------|-------|-------------|--------|-------|",
    ]
    for r in failed:
        reason = failure_reason(r).replace("|", "\\|")
        lines.append(f"| {r['run_id']} | {r['task']} | `{r['agent']}` | "
                     f"`{first_failed_gate(r)}` | {reason} | ? |")
    for title, key in (("gate", first_failed_gate), ("task", lambda r: r["task"]),
                       ("agent", lambda r: r["agent"])):
        counts = Counter(key(r) for r in failed)
        lines += ["", f"## By {title}", "", f"| {title.capitalize()} | Failures |", "|---|---|",
                  *[f"| `{k}` | {n} |" for k, n in counts.most_common()]]
    if not failed:
        lines += ["", "No failed runs yet."]
    return "\n".join(lines) + "\n"
