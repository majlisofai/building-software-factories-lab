"""JUnit XML summaries for the test stage, the issue comment, and the merge request."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from pathlib import Path


def summarize(folder: Path) -> dict[str, dict[str, int]]:
    """{suite: {tests, failures, errors, skipped}} for every *.xml in folder."""
    out: dict[str, dict[str, int]] = {}
    for f in sorted(folder.glob("*.xml")) if folder.exists() else []:
        root = ET.parse(f).getroot()
        suites = [root] if root.tag == "testsuite" else list(root.iter("testsuite"))
        total = {"tests": 0, "failures": 0, "errors": 0, "skipped": 0}
        for s in suites:
            for k in total:
                total[k] += int(s.get(k, 0) or 0)
        out[f.stem] = total
    return out


def one_line(summary: dict[str, dict[str, int]]) -> str:
    parts = []
    for name, t in summary.items():
        bad = t["failures"] + t["errors"]
        parts.append(f"{name} {t['tests'] - bad - t['skipped']}/{t['tests']} passed"
                     + (f", {bad} failed" if bad else "") + (f", {t['skipped']} skipped" if t["skipped"] else ""))
    return "; ".join(parts) or "no test results"


def summary_md(summary: dict[str, dict[str, int]], title: str) -> str:
    rows = [f"| {name} | {t['tests']} | {t['tests'] - t['failures'] - t['errors'] - t['skipped']} | "
            f"{t['failures'] + t['errors']} | {t['skipped']} |" for name, t in summary.items()]
    return (f"# {title}\n\nJUnit XML in the job's `reports/junit/` artifacts (shown in the merge "
            "request's test widget).\n\n| Suite | Tests | Passed | Failed | Skipped |\n|---|---|---|---|---|\n"
            + "\n".join(rows) + "\n")
