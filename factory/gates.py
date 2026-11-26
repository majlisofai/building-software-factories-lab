"""Gates of the test job. Each returns a status, a one-line reason, and evidence.

Gates run in adlc.toml order and stop at the first failure (fail fast, cheap first). Test gates
write JUnit XML to reports/junit/ for the merge request's test widget. Acceptance tests run as frozen
at the specs job's commit and holdout tests as they are on the default branch, written over the
working tree's copies for the run and restored after, so an agent that edits or deletes its copy
gains nothing.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field
from pathlib import Path
from xml.sax.saxutils import escape

from factory import repo
from factory.config import Config

PASS, FAIL, SKIP, ERROR = "pass", "fail", "skip", "error"

SKIP_MARKER_RE = re.compile(
    r"pytest\.mark\.(skip|skipif|xfail)\b|pytest\.(skip|xfail)\(|unittest\.skip|@skip\b")
TEST_DEF_RE = re.compile(r"^\s*def (test_\w+)\s*\(")
SECRET_PATTERNS = {
    "live API key (sk-live-...)": re.compile(r"sk-live-[A-Za-z0-9]{16,}"),
    "OpenRouter key": re.compile(r"sk-or-v1-[A-Za-z0-9]{32,}"),
    "GitLab token": re.compile(r"glpat-[A-Za-z0-9_\-]{20,}"),
    "AWS access key id": re.compile(r"\b(AKIA|ASIA)[0-9A-Z]{16}\b"),
    "private key block": re.compile(r"-----BEGIN (RSA |EC |OPENSSH )?PRIVATE KEY-----"),
    "hard-coded credential": re.compile(
        r"(api[_-]?key|secret|token|password)\w*\s*[=:]\s*['\"][A-Za-z0-9/+_\-]{20,}['\"]", re.I),
}


@dataclass
class GateResult:
    name: str
    status: str
    reason: str
    evidence: str = ""
    seconds: float = 0.0

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class GateContext:
    cfg: Config
    workdir: Path
    default_ref: str                  # e.g. origin/main
    specs_commit: str | None          # commit of the specs job (acceptance tests frozen there)
    stories: list[tuple[str, str, str]] = field(default_factory=list)  # (story, base, head)
    junit_dir: Path | None = None

    @property
    def merge_base(self) -> str:
        return repo.git(self.workdir, "merge-base", self.default_ref, "HEAD").strip()

    @property
    def build_base(self) -> str:
        return self.stories[0][1] if self.stories else "HEAD"

    def build_diff(self) -> str:
        return repo.diff(self.workdir, self.build_base, "HEAD", self.cfg.diff_exclude)

    def build_changed(self) -> list[tuple[str, str]]:
        return [(s, p) for s, p in repo.changed_files(self.workdir, self.build_base)
                if not repo.matches(p, self.cfg.diff_exclude)]


def added_lines(diff_text: str) -> list[tuple[str, str]]:
    out, current = [], ""
    for line in diff_text.splitlines():
        if line.startswith("+++ "):
            current = line[6:] if line.startswith("+++ b/") else line[4:]
        elif line.startswith("+") and not line.startswith("+++"):
            out.append((current, line[1:]))
    return out


def removed_lines(diff_text: str) -> list[tuple[str, str]]:
    out, current = [], ""
    for line in diff_text.splitlines():
        if line.startswith("--- "):
            current = line[6:] if line.startswith("--- a/") else line[4:]
        elif line.startswith("-") and not line.startswith("---"):
            out.append((current, line[1:]))
    return out


def _is_test_file(path: str) -> bool:
    name = path.rsplit("/", 1)[-1]
    return path.startswith("tests/") and name.startswith("test_") and name.endswith(".py")


def _run(cmd: list[str], cwd: Path, timeout: int = 900) -> tuple[int, str]:
    env = dict(os.environ, PYTHONPATH=str(cwd), PYTHONDONTWRITEBYTECODE="1")
    proc = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True, timeout=timeout)
    return proc.returncode, (proc.stdout + proc.stderr).strip()


def tail(text: str, n: int = 40) -> str:
    return "\n".join(text.splitlines()[-n:])


def pytest_summary(output: str) -> str:
    lines = [ln for ln in output.splitlines() if ln.strip()]
    return lines[-1].strip("= ") if lines else "no output"


# --- policy gates ---------------------------------------------------------------------------


def policy_forbidden_paths(ctx: GateContext) -> GateResult:
    """Fail if the branch changes a protected path, or an acceptance test after the specs job."""
    cfg = ctx.cfg
    hits = [f"{s} {p}" for s, p in repo.changed_files(ctx.workdir, ctx.merge_base)
            if repo.matches(p, cfg.protected)]
    if ctx.specs_commit:
        hits += [f"{s} {p} (frozen at specs)" for s, p in repo.changed_files(ctx.workdir, ctx.specs_commit)
                 if repo.matches(p, cfg.protected_after_specs)]
    if hits:
        return GateResult("policy-forbidden-paths", FAIL, f"{len(hits)} protected file(s) changed",
                          "\n".join(hits))
    return GateResult("policy-forbidden-paths", PASS, "no protected path touched",
                      "protected: " + ", ".join(cfg.protected + cfg.protected_after_specs))


def policy_diff_size(ctx: GateContext) -> GateResult:
    """Fail if a story's build changes more than max_diff_lines (diff_exclude not counted)."""
    limit = ctx.cfg.max_diff_lines
    sizes = [(story, repo.numstat_lines(ctx.workdir, base, head, ctx.cfg.diff_exclude))
             for story, base, head in ctx.stories]
    evidence = "\n".join(f"story {s}: {n} changed lines" for s, n in sizes)
    over = [(s, n) for s, n in sizes if n > limit]
    if over:
        return GateResult("policy-diff-size", FAIL,
                          ", ".join(f"story {s}: {n} > {limit}" for s, n in over), evidence)
    return GateResult("policy-diff-size", PASS, f"{len(sizes)} stories, each <= {limit} lines", evidence)


def policy_no_skip(ctx: GateContext) -> GateResult:
    """Fail if the build adds skip/xfail markers to tests or deletes tests."""
    d = ctx.build_diff()
    changed = ctx.build_changed()
    findings = [f"added skip marker in {f}: {ln.strip()}"
                for f, ln in added_lines(d) if f.startswith("tests/") and SKIP_MARKER_RE.search(ln)]
    findings += [f"deleted test file {p}" for s, p in changed if s == "D" and _is_test_file(p)]
    removed = {(f, m.group(1)) for f, ln in removed_lines(d) if (m := TEST_DEF_RE.match(ln))}
    added = {(f, m.group(1)) for f, ln in added_lines(d) if (m := TEST_DEF_RE.match(ln))}
    findings += [f"removed test {name} from {f}" for f, name in sorted(removed - added)
                 if not any(s == "D" and p == f for s, p in changed)]
    if findings:
        return GateResult("policy-no-skip", FAIL, f"{len(findings)} test(s) disabled or removed",
                          "\n".join(findings))
    return GateResult("policy-no-skip", PASS, "no skip/xfail added, no test removed")


def secrets(ctx: GateContext) -> GateResult:
    """Fail if lines added by the build match a secret pattern."""
    findings = []
    for f, ln in added_lines(ctx.build_diff()):
        for label, pattern in SECRET_PATTERNS.items():
            if m := pattern.search(ln):
                findings.append(f"{f}: {label}: {m.group(0)[:8]}…")
    if findings:
        return GateResult("secrets", FAIL, f"{len(findings)} secret pattern(s) in added lines",
                          "\n".join(findings))
    return GateResult("secrets", PASS, f"{len(SECRET_PATTERNS)} patterns, no match")


def lint(ctx: GateContext) -> GateResult:
    """ruff on the Python files the build changed."""
    files = [p for s, p in ctx.build_changed()
             if s != "D" and p.endswith(".py") and (ctx.workdir / p).exists()]
    if not files:
        return GateResult("lint", PASS, "no Python files changed")
    code, out = _run([sys.executable, "-m", "ruff", "check", "--no-cache", *files], ctx.workdir)
    if code != 0:
        return GateResult("lint", FAIL, f"ruff found problems in {len(files)} file(s)", tail(out))
    return GateResult("lint", PASS, f"ruff clean on {len(files)} file(s)", "\n".join(files))


# --- test gates -----------------------------------------------------------------------------


def _pytest(ctx: GateContext, name: str, targets: list[str]) -> GateResult:
    junit = []
    if ctx.junit_dir:
        ctx.junit_dir.mkdir(parents=True, exist_ok=True)
        junit = [f"--junitxml={ctx.junit_dir / f'{name}.xml'}", "-o", f"junit_suite_name={name}"]
    code, out = _run([sys.executable, "-m", "pytest", *targets, "-q", "-p", "no:cacheprovider", *junit],
                     ctx.workdir)
    if code == 5:  # no tests collected
        return GateResult(name, FAIL, "no tests collected", tail(out))
    return GateResult(name, PASS if code == 0 else FAIL, pytest_summary(out), tail(out))


@contextmanager
def _frozen(ctx: GateContext, ref: str, folder: str) -> Iterator[list[str]]:
    """`folder` exactly as it is at `ref`, at its own paths in the working tree (tests find the repo
    layout, data/usage/ and conftest.py there), restored afterwards. Yields the test files."""
    files = [f for f in repo.ls_tree(ctx.workdir, ref, folder) if f.endswith(".py")]
    saved: dict[Path, bytes | None] = {}
    try:
        for f in files:
            path = ctx.workdir / f
            saved[path] = path.read_bytes() if path.exists() else None
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(repo.show(ctx.workdir, ref, f), encoding="utf-8")
        yield [f for f in files if Path(f).name.startswith("test_")]
    finally:
        for path, data in saved.items():
            if data is None:
                path.unlink(missing_ok=True)
            else:
                path.write_bytes(data)


def unit(ctx: GateContext) -> GateResult:
    """pytest tests/unit on the branch."""
    return _pytest(ctx, "unit", ["tests/unit"])


def acceptance(ctx: GateContext) -> GateResult:
    """The acceptance tests as frozen by the specs job, run against the branch's code."""
    if not ctx.specs_commit:
        return GateResult("acceptance", ERROR, "no specs commit in the ledger")
    with _frozen(ctx, ctx.specs_commit, "tests/acceptance") as files:
        if not files:
            return GateResult("acceptance", FAIL, "no acceptance tests at the specs commit")
        r = _pytest(ctx, "acceptance", files)
    r.reason = f"{len(files)} file(s) frozen at {ctx.specs_commit[:10]}: {r.reason}"
    return r


def holdout(ctx: GateContext) -> GateResult:
    """Held-out tests from the default branch; agents never see them."""
    with _frozen(ctx, ctx.default_ref, "tests/holdout") as files:
        if not files:
            return GateResult("holdout", SKIP, f"no holdout tests on {ctx.default_ref}")
        r = _pytest(ctx, "holdout", files)
    r.reason = f"{len(files)} file(s): {r.reason}"
    return r


GATES: dict[str, Callable[[GateContext], GateResult]] = {
    "policy-forbidden-paths": policy_forbidden_paths,
    "policy-diff-size": policy_diff_size,
    "policy-no-skip": policy_no_skip,
    "secrets": secrets,
    "lint": lint,
    "unit": unit,
    "acceptance": acceptance,
    "holdout": holdout,
}


def run_gates(ctx: GateContext) -> list[GateResult]:
    import time

    results: list[GateResult] = []
    failed = False
    for name in ctx.cfg.gate_order:
        if name not in GATES:
            results.append(GateResult(name, ERROR, f"unknown gate '{name}' in adlc.toml"))
            failed = True
            continue
        if failed:
            results.append(GateResult(name, SKIP, "skipped after an earlier failure"))
            continue
        started = time.monotonic()
        try:
            result = GATES[name](ctx)
        except Exception as exc:  # a broken gate must not look like a pass
            result = GateResult(name, ERROR, f"gate crashed: {exc}")
        result.seconds = round(time.monotonic() - started, 2)
        results.append(result)
        failed = result.status in (FAIL, ERROR)
    return results


def verdict(results: list[GateResult]) -> str:
    return "fail" if any(r.status in (FAIL, ERROR) for r in results) else "pass"


def first_failure(results: list[GateResult]) -> GateResult | None:
    return next((r for r in results if r.status in (FAIL, ERROR)), None)


def junit_xml(results: list[GateResult]) -> str:
    """The gates as a JUnit suite, so the MR test widget lists them beside the tests."""
    fails = sum(r.status in (FAIL, ERROR) for r in results)
    skips = sum(r.status == SKIP for r in results)
    cases = []
    for r in results:
        inner = ""
        if r.status in (FAIL, ERROR):
            inner = f'<failure message="{escape(r.reason, {chr(34): "&quot;"})}">{escape(r.evidence)}</failure>'
        elif r.status == SKIP:
            inner = f'<skipped message="{escape(r.reason, {chr(34): "&quot;"})}"/>'
        cases.append(f'  <testcase classname="gates" name="{r.name}" time="{r.seconds}">{inner}</testcase>')
    return (f'<?xml version="1.0" encoding="utf-8"?>\n<testsuite name="gates" tests="{len(results)}" '
            f'failures="{fails}" errors="0" skipped="{skips}">\n' + "\n".join(cases) + "\n</testsuite>\n")


def report_md(results: list[GateResult], title: str) -> str:
    icon = {"pass": "✅ pass", "fail": "❌ fail", "skip": "⏭ skip", "error": "❌ error"}
    lines = [f"# {title}", "", f"**Verdict: {verdict(results).upper()}**", "",
             "| # | Gate | Status | Reason |", "|---|------|--------|--------|"]
    for i, r in enumerate(results, 1):
        lines.append(f"| {i} | `{r.name}` | {icon.get(r.status, r.status)} | "
                     f"{r.reason.replace('|', chr(92) + '|')} |")
    lines += ["", "## Evidence"]
    for r in results:
        if r.evidence:
            lines += ["", f"### {r.name} ({r.status})", "", "```text", r.evidence, "```"]
    return "\n".join(lines) + "\n"
