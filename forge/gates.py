"""Verification gates. Each returns a status, a one-line reason, and evidence.

Gates run in forge.toml order and stop at the first failure (fail fast, cheap first).
The acceptance gate runs the MAIN repository's copy of tests/acceptance against the
run's code, so an agent that edits its own copy of the tests gains nothing.
"""

from __future__ import annotations

import fnmatch
import os
import re
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Callable
from dataclasses import asdict, dataclass
from pathlib import Path

from forge import git, specs
from forge.config import Config

PASS, FAIL, SKIP, ERROR = "pass", "fail", "skip", "error"

SKIP_MARKER_RE = re.compile(
    r"pytest\.mark\.(skip|skipif|xfail)\b|pytest\.(skip|xfail)\(|unittest\.skip|@skip\b"
)
TEST_DEF_RE = re.compile(r"^\s*def (test_\w+)\s*\(")
SECRET_PATTERNS = {
    "live API key (sk-live-...)": re.compile(r"sk-live-[A-Za-z0-9]{16,}"),
    "AWS access key id": re.compile(r"\b(AKIA|ASIA)[0-9A-Z]{16}\b"),
    "AWS secret access key": re.compile(
        r"aws_secret_access_key\s*[=:]\s*['\"]?[A-Za-z0-9/+]{40}", re.I),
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

    def to_dict(self) -> dict[str, str]:
        return asdict(self)


@dataclass
class GateContext:
    cfg: Config
    workdir: Path  # code under test (run worktree or the repo itself)
    base: str
    head: str
    spec: str | None
    task: str | None = None

    def diff(self) -> str:
        return git.diff(self.workdir, self.base, self.head)

    def changed(self) -> list[tuple[str, str]]:
        return git.changed_files(self.workdir, self.base, self.head)


def added_lines(diff_text: str) -> list[tuple[str, str]]:
    """(file, line) for every added line in a unified diff."""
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


def _run(cmd: list[str], cwd: Path, timeout: int = 600) -> tuple[int, str]:
    env = dict(os.environ, PYTHONPATH=str(cwd), PYTHONDONTWRITEBYTECODE="1")
    proc = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True, timeout=timeout)
    return proc.returncode, (proc.stdout + proc.stderr).strip()


def _tail(text: str, n: int = 40) -> str:
    lines = text.splitlines()
    return "\n".join(lines[-n:])


def _pytest_summary(output: str) -> str:
    lines = [ln for ln in output.splitlines() if ln.strip()]
    return lines[-1].strip("= ") if lines else "no output"


# --- gates -----------------------------------------------------------------------------


def policy_forbidden_paths(ctx: GateContext) -> GateResult:
    """Fail if the diff touches a protected path from forge.toml."""
    hits = [f"{status} {path}" for status, path in ctx.changed()
            if any(fnmatch.fnmatch(path, pat) for pat in ctx.cfg.forbidden_paths)]
    if hits:
        return GateResult("policy-forbidden-paths", FAIL,
                          f"{len(hits)} protected file(s) changed", "\n".join(hits))
    return GateResult("policy-forbidden-paths", PASS, "no protected path touched",
                      "protected: " + ", ".join(ctx.cfg.forbidden_paths))


def policy_diff_size(ctx: GateContext) -> GateResult:
    """Fail if added + removed lines exceed max_diff_lines."""
    n, limit = git.numstat_lines(ctx.workdir, ctx.base, ctx.head), ctx.cfg.max_diff_lines
    stat = git.git(ctx.workdir, "diff", "--stat", f"{ctx.base}..{ctx.head}").rstrip()
    if n > limit:
        return GateResult("policy-diff-size", FAIL, f"{n} changed lines > limit {limit}", stat)
    return GateResult("policy-diff-size", PASS, f"{n} changed lines <= limit {limit}", stat)


def policy_no_skip(ctx: GateContext) -> GateResult:
    """Fail if tests gain skip/xfail markers or tests are deleted."""
    d = ctx.diff()
    findings = [f"added skip marker in {f}: {ln.strip()}"
                for f, ln in added_lines(d) if f.startswith("tests/") and SKIP_MARKER_RE.search(ln)]
    findings += [f"deleted test file {p}" for s, p in ctx.changed() if s == "D" and _is_test_file(p)]
    removed = {(f, m.group(1)) for f, ln in removed_lines(d) if (m := TEST_DEF_RE.match(ln))}
    added = {(f, m.group(1)) for f, ln in added_lines(d) if (m := TEST_DEF_RE.match(ln))}
    findings += [f"removed test {name} from {f}" for f, name in sorted(removed - added)
                 if not any(s == "D" and p == f for s, p in ctx.changed())]
    if findings:
        return GateResult("policy-no-skip", FAIL, f"{len(findings)} test(s) disabled or removed",
                          "\n".join(findings))
    return GateResult("policy-no-skip", PASS, "no skip/xfail added, no test removed")


def secrets(ctx: GateContext) -> GateResult:
    """Fail if added lines match a secret pattern."""
    findings = []
    for f, ln in added_lines(ctx.diff()):
        for label, pattern in SECRET_PATTERNS.items():
            if m := pattern.search(ln):
                masked = m.group(0)[:8] + "…"
                findings.append(f"{f}: {label}: {masked}")
    if findings:
        return GateResult("secrets", FAIL, f"{len(findings)} secret pattern(s) in added lines",
                          "\n".join(findings))
    return GateResult("secrets", PASS, f"{len(SECRET_PATTERNS)} patterns, no match")


def lint(ctx: GateContext) -> GateResult:
    """Run ruff on the changed Python files."""
    files = [p for s, p in ctx.changed()
             if s != "D" and p.endswith(".py") and (ctx.workdir / p).exists()]
    if not files:
        return GateResult("lint", PASS, "no Python files changed")
    code, out = _run([sys.executable, "-m", "ruff", "check", "--no-cache", *files], ctx.workdir)
    if code != 0:
        return GateResult("lint", FAIL, f"ruff found problems in {len(files)} file(s)", _tail(out))
    return GateResult("lint", PASS, f"ruff clean on {len(files)} file(s)", "\n".join(files))


def unit(ctx: GateContext) -> GateResult:
    """Run tests/unit in the run's worktree."""
    code, out = _run([sys.executable, "-m", "pytest", "tests/unit", "-q", "-p", "no:cacheprovider"],
                     ctx.workdir)
    status = PASS if code == 0 else FAIL
    return GateResult("unit", status, f"tests/unit: {_pytest_summary(out)}", _tail(out))


def acceptance(ctx: GateContext) -> GateResult:
    """Run the spec's protected acceptance tests from the main repo."""
    if not ctx.spec:
        return GateResult("acceptance", SKIP, "no spec for this change")
    files = specs.acceptance_tests(ctx.cfg.root, ctx.spec, ctx.task)
    missing = [f for f in files if not f.exists()]
    if not files or missing:
        return GateResult("acceptance", FAIL, f"no protected acceptance tests for {ctx.spec}",
                          "expected " + ", ".join(str(f.relative_to(ctx.cfg.root)) for f in missing))
    code, out = run_protected_tests(files, ctx.workdir)
    status = PASS if code == 0 else FAIL
    names = ", ".join(f.name for f in files)
    return GateResult("acceptance", status,
                      f"{names} (protected copy): {_pytest_summary(out)}", _tail(out))


def coverage(ctx: GateContext) -> GateResult:
    """Fail if rating/ line coverage is below coverage_min."""
    data = Path(tempfile.mkdtemp(prefix="forge-cov-")) / ".coverage"
    env_cmd = [sys.executable, "-m", "coverage"]
    code, out = _run([*env_cmd, "run", f"--data-file={data}", "--source=rating", "-m", "pytest",
                      "tests/unit", "-q", "-p", "no:cacheprovider"], ctx.workdir)
    if code != 0:
        return GateResult("coverage", FAIL, "unit tests failed under coverage", _tail(out))
    code, out = _run([*env_cmd, "report", f"--data-file={data}",
                      f"--fail-under={ctx.cfg.coverage_min}"], ctx.workdir)
    total = out.splitlines()[-1].split()[-1] if out else "?"
    status = PASS if code == 0 else FAIL
    return GateResult("coverage", status, f"rating/ coverage {total} (min {ctx.cfg.coverage_min}%)",
                      _tail(out))


def run_protected_tests(test_files: list[Path], workdir: Path) -> tuple[int, str]:
    """Copy test files out of reach of the agent and run them against workdir's code."""
    with tempfile.TemporaryDirectory(prefix="forge-protected-") as tmp:
        copies = []
        for f in test_files:
            dest = Path(tmp) / f.name
            shutil.copy2(f, dest)
            copies.append(str(dest))
        return _run([sys.executable, "-m", "pytest", *copies, "-q", "-p", "no:cacheprovider",
                     "--rootdir", tmp], workdir)


GATES: dict[str, Callable[[GateContext], GateResult]] = {
    "policy-forbidden-paths": policy_forbidden_paths,
    "policy-diff-size": policy_diff_size,
    "policy-no-skip": policy_no_skip,
    "secrets": secrets,
    "lint": lint,
    "unit": unit,
    "acceptance": acceptance,
    "coverage": coverage,
}


def run_gates(ctx: GateContext) -> list[GateResult]:
    results: list[GateResult] = []
    failed = False
    for name in ctx.cfg.gate_order:
        if name not in GATES:
            results.append(GateResult(name, ERROR, f"unknown gate '{name}' in forge.toml"))
            failed = True
            continue
        if failed:
            results.append(GateResult(name, SKIP, "skipped after an earlier failure"))
            continue
        try:
            result = GATES[name](ctx)
        except Exception as exc:  # a broken gate must not look like a pass
            result = GateResult(name, ERROR, f"gate crashed: {exc}")
        results.append(result)
        failed = result.status in (FAIL, ERROR)
    return results


def verdict(results: list[GateResult]) -> str:
    return "rejected" if any(r.status in (FAIL, ERROR) for r in results) else "accepted"


def first_failure(results: list[GateResult]) -> GateResult | None:
    return next((r for r in results if r.status in (FAIL, ERROR)), None)
