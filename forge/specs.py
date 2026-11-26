"""Specs, tasks, and the context pack: lint, plan, context-check."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

TITLE_RE = re.compile(r"^# (FEAT-\d{3}): (.+)$", re.M)
STATUS_RE = re.compile(r"^Status:\s*(\w+)\s*$", re.M)
TASK_LINE_RE = re.compile(r"^[-*]\s+(FEAT-\d{3}-T\d+):\s*(.+)$", re.M)
GWT_RE = re.compile(r"\bgiven\b.*\bwhen\b.*\bthen\b", re.I | re.S)
SPEC_ID_RE = re.compile(r"^FEAT-\d{3}$")

CONTEXT_SECTIONS = ("Commands", "Conventions", "Do not", "Forbidden paths")


def sections(text: str) -> dict[str, str]:
    """Level-2 headings to their body text."""
    out: dict[str, str] = {}
    parts = re.split(r"^## +(.+?)\s*$", text, flags=re.M)
    for i in range(1, len(parts), 2):
        out[parts[i].strip().lower()] = parts[i + 1].strip()
    return out


def list_items(body: str) -> list[str]:
    """Top-level bullet items, continuation lines folded in."""
    items: list[str] = []
    for line in body.splitlines():
        if re.match(r"^[-*]\s+", line):
            items.append(re.sub(r"^[-*]\s+", "", line))
        elif items and line.startswith((" ", "\t")) and line.strip():
            items[-1] += " " + line.strip()
    return items


def spec_path(root: Path, spec_id: str) -> Path:
    return root / "specs" / f"{spec_id}.md"


def spec_ids(root: Path) -> list[str]:
    return sorted(p.stem for p in (root / "specs").glob("FEAT-*.md"))


def status(root: Path, spec_id: str) -> str:
    m = STATUS_RE.search(spec_path(root, spec_id).read_text(encoding="utf-8"))
    return m.group(1).lower() if m else "draft"


def set_status(root: Path, spec_id: str, value: str) -> None:
    path = spec_path(root, spec_id)
    text = path.read_text(encoding="utf-8")
    path.write_text(STATUS_RE.sub(f"Status: {value}", text, count=1), encoding="utf-8")


def spec_of_task(task_id: str) -> str:
    return task_id.rsplit("-T", 1)[0]


def acceptance_test_name(spec_id: str) -> str:
    return f"test_{spec_id.lower().replace('-', '_')}.py"


def acceptance_tests(root: Path, spec_id: str, task_id: str | None = None) -> list[Path]:
    """Protected acceptance test files for a spec, or for one of its tasks.

    A task with its own file (test_feat_102_t2.py for FEAT-102-T2) is gated on that file
    only; every other task is gated on the spec file (test_feat_102.py).
    """
    folder = root / "tests" / "acceptance"
    stem = acceptance_test_name(spec_id).removesuffix(".py")
    if task_id:
        own = folder / f"{stem}_t{task_id.rsplit('-T', 1)[1]}.py"
        return [own] if own.exists() else [folder / f"{stem}.py"]
    return sorted(folder.glob(f"{stem}.py")) + sorted(folder.glob(f"{stem}_t*.py"))


@dataclass
class LintResult:
    spec_id: str
    errors: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors


def lint(root: Path, spec_id: str) -> LintResult:
    result = LintResult(spec_id)
    path = spec_path(root, spec_id)
    if not path.exists():
        result.errors.append(f"{path.relative_to(root)} not found")
        return result
    text = path.read_text(encoding="utf-8")
    err = result.errors.append

    title = TITLE_RE.search(text)
    if not title:
        err("missing title line '# FEAT-NNN: <title>'")
    elif title.group(1) != spec_id:
        err(f"title id {title.group(1)} does not match file name {spec_id}")
    if not STATUS_RE.search(text):
        err("missing 'Status: draft|ready|done' line")
    for n, line in enumerate(text.splitlines(), 1):
        if "TODO" in line:
            err(f"line {n}: unresolved TODO: {line.strip()[:70]}")

    secs = sections(text)
    if not secs.get("intent"):
        err("section '## Intent' missing or empty")

    criteria = list_items(secs.get("acceptance criteria", ""))
    if len(criteria) < 3:
        err(f"'## Acceptance criteria' needs at least 3 bullet criteria, found {len(criteria)}")
    for i, crit in enumerate(criteria, 1):
        if not GWT_RE.search(crit):
            err(f"criterion {i} is not Given/When/Then: {crit[:70]}")
        if not re.search(r"\d", crit):
            err(f"criterion {i} has no concrete number (amount, time, count): {crit[:70]}")

    for name in ("constraints", "out of scope"):
        if not list_items(secs.get(name, "")):
            err(f"section '## {name.capitalize()}' needs at least one bullet")

    tasks = TASK_LINE_RE.findall(secs.get("tasks", ""))
    if not tasks:
        err(f"section '## Tasks' needs bullets like '- {spec_id}-T1: <what>'")
    for task_id, _ in tasks:
        if spec_of_task(task_id) != spec_id:
            err(f"task {task_id} does not belong to {spec_id}")
    return result


def plan(root: Path, spec_id: str, force: bool = False) -> list[tuple[Path, bool]]:
    """Write task skeletons from the spec's Tasks section. Returns (path, written)."""
    text = spec_path(root, spec_id).read_text(encoding="utf-8")
    tasks = TASK_LINE_RE.findall(sections(text).get("tasks", ""))
    if not tasks:
        raise ValueError(f"{spec_id} has no '## Tasks' bullets")
    out = []
    for task_id, line in tasks:
        what, _, files = line.partition("Files:")
        path = root / "tasks" / f"{task_id}.md"
        if path.exists() and not force:
            out.append((path, False))
            continue
        path.parent.mkdir(exist_ok=True)
        path.write_text(
            f"# {task_id}: {what.strip().rstrip('.—- ')}\n\n"
            f"Spec: {spec_id}\n"
            f"Files: {files.strip() or 'TODO list the files this task may change'}\n\n"
            "## Goal\n\n"
            f"{what.strip()}\n\n"
            "## Done when\n\n"
            f"- The acceptance criteria of {spec_id} this task covers pass "
            f"(`make acceptance SPEC={spec_id}`).\n"
            "- Unit tests for the new code are added under `tests/unit/`.\n"
            "- `make test` passes; no file outside the list above is changed.\n",
            encoding="utf-8",
        )
        out.append((path, True))
    return out


def context_check(root: Path, forbidden: tuple[str, ...]) -> list[str]:
    path = root / "AGENTS.md"
    if not path.exists():
        return ["AGENTS.md not found"]
    text = path.read_text(encoding="utf-8")
    secs = sections(text)
    errors = [f"AGENTS.md: section '## {s}' missing or empty"
              for s in CONTEXT_SECTIONS if not secs.get(s.lower())]
    listed = secs.get("forbidden paths", "")
    errors += [f"AGENTS.md: forbidden path '{p}' from forge.toml not listed"
               for p in forbidden if p not in listed]
    return errors
