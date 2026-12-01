"""Factory metrics and failure classes from stage ledgers and the GitHub API.

Lead times come from GitHub issue and pull-request timestamps; stage outcomes, revise loops,
blocked reasons, and cost come from each issue's adlc/<number>/ledger.jsonl.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from datetime import datetime
from statistics import median
from typing import Any

from factory.config import label

CLASSES = "intent / spec / plan / gate / model"


def _ts(value: str | None) -> datetime | None:
    return datetime.fromisoformat(value.replace("Z", "+00:00")) if value else None


def _hours(a: str | None, b: str | None) -> float | None:
    ta, tb = _ts(a), _ts(b)
    return (tb - ta).total_seconds() / 3600 if ta and tb else None


def _fmt_h(h: float | None) -> str:
    if h is None:
        return "n/a"
    return f"{h * 60:.0f} min" if h < 1 else f"{h:.1f} h"


def compute(issues: list[dict], prs: dict[int, dict], ledgers: dict[int, list[dict]]) -> dict[str, Any]:
    stage_counts: dict[str, Counter] = defaultdict(Counter)
    cost_by_stage: dict[str, float] = defaultdict(float)
    loops, blocked = [], []
    lead = {"issue_to_pr": [], "pr_to_merge": [], "issue_to_merge": []}
    for issue in issues:
        number = issue["number"]
        for record in ledgers.get(number, []):
            stage_counts[record["stage"]][record["verdict"]] += 1
            cost_by_stage[record["stage"]] += record.get("cost_usd") or 0.0
            if record["stage"] == "review" and record["verdict"] == "pass":
                loops.append(record.get("loops", 0))
            if record["verdict"] in ("fail", "blocked"):
                blocked.append({"issue": number, "stage": record["stage"],
                                "story": record.get("story"), "verdict": record["verdict"],
                                "reason": record.get("reason", "")})
        pull = prs.get(number)
        if pull:
            lead["issue_to_pr"].append(_hours(issue["created_at"], pull["created_at"]))
            if pull.get("merged_at"):
                lead["pr_to_merge"].append(_hours(pull["created_at"], pull["merged_at"]))
                lead["issue_to_merge"].append(_hours(issue["created_at"], pull["merged_at"]))
    states = Counter()
    for issue in issues:
        for name in ("ready", "in-progress", "blocked", "in-review", "done", "rejected"):
            if label(name) in issue.get("labels", []):
                states[name] += 1
    merged = sum(1 for pull in prs.values() if pull.get("merged_at"))
    total_cost = sum(cost_by_stage.values())
    return {
        "issues": len(issues),
        "states": dict(states),
        "merged": merged,
        "stages": {s: dict(c) for s, c in stage_counts.items()},
        "lead_median_h": {k: (median([x for x in v if x is not None]) if any(x is not None for x in v) else None)
                          for k, v in lead.items()},
        "revise_loops": {"reviews": len(loops), "total": sum(loops), "max": max(loops) if loops else 0},
        "blocked": blocked,
        "cost_by_stage": dict(cost_by_stage),
        "cost_total": total_cost,
        "cost_per_merge": total_cost / merged if merged else None,
    }


ORDER = ("pickup", "specs", "plan", "review", "build", "test", "evidence", "pr")


def render(m: dict[str, Any]) -> str:
    lm = m["lead_median_h"]
    lines = [
        "# Factory metrics", "",
        "| Metric | Value | Definition |", "|---|---|---|",
        f"| Issues | {m['issues']} | issues with an adlc:: label |",
        f"| Merged | {m['merged']} | pull requests merged by the approver |",
        f"| Lead time issue → PR | {_fmt_h(lm['issue_to_pr'])} | median, issue created to PR opened |",
        f"| Lead time PR → merge | {_fmt_h(lm['pr_to_merge'])} | median, PR opened to merged (approver time) |",
        f"| Lead time issue → merge | {_fmt_h(lm['issue_to_merge'])} | median |",
        f"| Revise loops | {m['revise_loops']['total']} in {m['revise_loops']['reviews']} reviews "
        f"(max {m['revise_loops']['max']}) | plan re-runs asked by the reviewer |",
        f"| Cost | ${m['cost_total']:.4f} | OpenRouter usage recorded in the ledgers (replay: 0) |",
        f"| Cost per merge | {'n/a' if m['cost_per_merge'] is None else '$' + format(m['cost_per_merge'], '.4f')} | |",
        "", "## Issues by label", "", "| Label | Issues |", "|---|---|",
        *[f"| adlc::{k} | {v} |" for k, v in sorted(m["states"].items())],
        "", "## Stages", "", "| Stage | Pass | Fail | Blocked | Cost |", "|---|---|---|---|---|",
    ]
    stages = sorted(m["stages"], key=lambda s: ORDER.index(s) if s in ORDER else 99)
    for s in stages:
        c = m["stages"][s]
        ok = c.get("pass", 0) + c.get("built", 0)
        lines.append(f"| {s} | {ok} | {c.get('fail', 0)} | {c.get('blocked', 0)} | "
                     f"${m['cost_by_stage'].get(s, 0):.4f} |")
    lines += ["", "## Blocked and failed stage runs", "", "| Issue | Stage | Story | Reason |", "|---|---|---|---|"]
    lines += [f"| #{b['issue']} | {b['stage']} | {b['story'] or ''} | {b['reason'][:100]} |" for b in m["blocked"]]
    if not m["blocked"]:
        lines.append("| - | - | - | none |")
    return "\n".join(lines) + "\n"


def render_failures(m: dict[str, Any], rejections: list[dict]) -> str:
    lines = [
        "# Failure classes", "",
        f"Give each row one class: {CLASSES}. Fix it where it was born: the intent (requester), "
        "the spec (specs prompt, acceptance tests), the plan (plan prompt, review), a gate (adlc.toml, "
        "factory/gates.py), or the model (ADLC_MODEL_<STAGE>).", "",
        "| Issue | Stage | Story | Verdict | Reason | Class |", "|---|---|---|---|---|---|",
    ]
    lines += [f"| #{b['issue']} | {b['stage']} | {b['story'] or ''} | {b['verdict']} | "
              f"{b['reason'][:100].replace('|', '/')} | ? |" for b in m["blocked"]]
    lines += [f"| #{r['issue']} | approver |{' #' + str(r['pr']) if r.get('pr') else ''} | rejected | "
              f"{r['reason'][:100].replace('|', '/')} | ? |"
              for r in rejections]
    if not m["blocked"] and not rejections:
        lines.append("| - | - | - | - | no failures yet | |")
    by_stage = Counter(b["stage"] for b in m["blocked"])
    lines += ["", "## By stage", "", "| Stage | Failures |", "|---|---|",
              *[f"| {s} | {n} |" for s, n in by_stage.most_common()]]
    return "\n".join(lines) + "\n"
