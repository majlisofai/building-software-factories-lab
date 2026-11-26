"""Artefact lint: intent.md, specs.md, architecture.md, plans, review.md.

Each check returns a list of problems (empty = OK). Stage jobs fail when their artefact does not
lint, so a vague artefact stops the line before an agent builds on it.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

INTENT_SECTIONS = ("Problem", "Users", "Outcome", "Requirements", "Must not change",
                   "Out of scope", "Success measures", "Assumptions", "Open questions",
                   "Interview reference")
SPECS_SECTIONS = ("Requirements", "Constraints", "Done when", "Boundaries", "Stories")
ARCH_SECTIONS = ("Stack", "Modules", "Interfaces", "Decisions")
PLAN_SECTIONS = ("Code Map", "Tasks & Acceptance")          # bmad-build-auto, route: full
ONESHOT_PLAN_SECTIONS = ("Intent", "Verification")         # route: oneshot drops the full-route sections
PLACEHOLDER_RE = re.compile(r"\b(TODO|TBD|FIXME)\b")
STORY_RE = re.compile(r"^### +(\d+\.\d+) +(.+?)\s*$", re.M)
R_LINE_RE = re.compile(r"^\*\*(R\d+)\*\*\s+(.+)$")
FIELD_RE = re.compile(r"^-\s*(covers|verify|after|test|unknown):\s*(.*)$", re.M)
FRONTMATTER_RE = re.compile(r"\A---\n(.*?)\n---\n", re.S)
CONCRETE_RE = re.compile(r"\d|`[^`]+`|\*\*[^*]+\*\*|\"[^\"]+\"")
OPEN_Q_RE = re.compile(r"Open question:\s*(.+)$", re.M)
ASSUMPTION_RE = re.compile(r"Assumption:\s*(.+)$", re.M)
BLOCKS_RE = re.compile(r"\(blocks? ([\d.,\s]+)\)")
SCENARIO_RE = re.compile(r"^\*\*(E\d+)\*\*\s+(.+?)\s+\(([^)]*)\)\s+—\s+path:\s+`([^`]+)`\s+—\s+look for:\s+(.+)$")
SUBSCRIBER_RE = re.compile(r"\bsub_[0-9A-Za-z]+")


def sections(text: str, level: int = 2) -> dict[str, str]:
    marks = "#" * level
    out: dict[str, str] = {}
    parts = re.split(rf"^{marks} +(.+?)\s*$", text, flags=re.M)
    for i in range(1, len(parts), 2):
        out[parts[i].strip()] = parts[i + 1].strip()
    return out


def bullets(body: str) -> list[str]:
    items: list[str] = []
    for line in body.splitlines():
        if re.match(r"^\s{0,1}[-*]\s+", line):
            items.append(re.sub(r"^\s{0,1}[-*]\s+", "", line).strip())
        elif items and line.startswith(("  ", "\t")) and line.strip():
            items[-1] += " " + line.strip()
    return items


def _placeholders(text: str) -> list[str]:
    return [f"line {n}: placeholder '{m.group(1)}': {line.strip()[:60]}"
            for n, line in enumerate(text.splitlines(), 1) if (m := PLACEHOLDER_RE.search(line))]


def _missing(secs: dict[str, str], names: tuple[str, ...]) -> list[str]:
    return [f"section '## {s}' missing or empty" for s in names if not secs.get(s)]


# --- intent ---------------------------------------------------------------------------------


def intent(text: str) -> list[str]:
    errors = []
    if not re.match(r"^# \S", text.lstrip()):
        errors.append("first line must be the title: '# <title>'")
    secs = sections(text)
    errors += _missing(secs, INTENT_SECTIONS)
    reqs = bullets(secs.get("Requirements", ""))
    if len(reqs) < 4:
        errors.append(f"'## Requirements' needs at least 4 bullets, found {len(reqs)}")
    errors += [f"requirement {i} has no concrete value (number, amount, limit, or exact `name`): {r[:60]}"
               for i, r in enumerate(reqs, 1) if not CONCRETE_RE.search(r)]
    for i, a in enumerate(bullets(secs.get("Assumptions", "")), 1):
        if not re.match(r"^\*\*A\d+\*\*", a):
            errors.append(f"assumption {i} is not tagged '**A<n>**': {a[:60]}")
    words = len(text.split())
    if words > 1200:
        errors.append(f"too long: {words} words (keep intent.md under 1200, about 2 pages)")
    return errors + _placeholders(text)


def title_of(text: str) -> str:
    m = re.search(r"^# +(.+?)\s*$", text, re.M)
    return m.group(1).removeprefix("Intent:").strip() if m else "Untitled"


# --- specs ----------------------------------------------------------------------------------


@dataclass
class Story:
    id: str
    title: str
    covers: list[str] = field(default_factory=list)
    verify: str = ""
    after: list[str] = field(default_factory=list)
    test: str = ""
    unknown: str = ""


def _ids(value: str) -> list[str]:
    return [x.strip() for x in re.split(r"[,\s]+", value) if x.strip()]


def stories(text: str) -> list[Story]:
    chunk_src = "\n" + sections(text).get("Stories", "")
    found = list(STORY_RE.finditer(chunk_src))
    out = []
    for i, m in enumerate(found):
        end = found[i + 1].start() if i + 1 < len(found) else len(chunk_src)
        fields = {k: v.strip() for k, v in FIELD_RE.findall(chunk_src[m.end():end])}
        after = _ids(fields.get("after", ""))
        unknown = fields.get("unknown", "")
        out.append(Story(m.group(1), m.group(2), _ids(fields.get("covers", "")), fields.get("verify", ""),
                         [] if after in ([], ["none"], ["-"], ["—"]) else after,
                         fields.get("test", "").strip("`"),
                         "" if unknown.lower() in ("", "none", "-") else unknown))
    return out


@dataclass
class OpenItems:
    blocking: list[str]          # questions that block a story (BMad entry `unknown`, or "(blocks 1.2)")
    questions: list[str]         # other open questions
    assumptions: list[str]


def open_items(text: str) -> OpenItems:
    blocking = [f"story {s.id}: {s.unknown}" for s in stories(text) if s.unknown]
    questions = []
    for q in OPEN_Q_RE.findall(text):
        if m := BLOCKS_RE.search(q):
            blocking.append(f"story {', '.join(_ids(m.group(1)))}: {q.strip()}")
        else:
            questions.append(q.strip())
    return OpenItems(blocking, questions, [a.strip() for a in ASSUMPTION_RE.findall(text)])


@dataclass
class Scenario:
    id: str
    title: str
    requirements: list[str]
    path: str
    look_for: str


def scenarios(text: str) -> tuple[list[Scenario], list[str]]:
    """`## Evidence scenarios` bullets: **E1** <title> (R5, R9) — path: `/x` — look for: <what>."""
    out, errors = [], []
    for i, line in enumerate(bullets(sections(text).get("Evidence scenarios", "")), 1):
        m = SCENARIO_RE.match(line)
        if not m:
            errors.append(f"evidence scenario {i} is not '**E<n>** <title> (R<n>, ...) — path: `/...` — "
                          f"look for: <what>': {line[:60]}")
            continue
        out.append(Scenario(m.group(1), m.group(2), _ids(m.group(3)), m.group(4), m.group(5)))
    return out, errors


def build_order(items: list[Story]) -> list[Story]:
    """Stories in dependency order (after), stable for ties."""
    done: list[str] = []
    pending = list(items)
    while pending:
        ready = [s for s in pending if all(a in done for a in s.after)]
        if not ready:
            raise ValueError("stories have a dependency cycle: " + ", ".join(s.id for s in pending))
        done.append(ready[0].id)
        pending.remove(ready[0])
    by_id = {s.id: s for s in items}
    return [by_id[i] for i in done]


def specs(text: str, root: Path | None = None, subscribers: set[str] | None = None) -> list[str]:
    """Problems in specs.md. `root`: also check that each story's acceptance test exists.
    `subscribers`: the sample data's subscriber tokens; each evidence scenario path must name one."""
    errors = []
    secs = sections(text)
    errors += _missing(secs, SPECS_SECTIONS)
    rids = []
    for i, line in enumerate(bullets(secs.get("Requirements", "")), 1):
        m = R_LINE_RE.match(line)
        if not m:
            errors.append(f"requirement {i} must start with '**R<n>**': {line[:60]}")
            continue
        rids.append(m.group(1))
        if "(source:" not in m.group(2):
            errors.append(f"{m.group(1)} has no '(source: ...)'")
    if len(set(rids)) != len(rids):
        errors.append("duplicate requirement ids")
    for i, c in enumerate(bullets(secs.get("Constraints", "")), 1):
        if "(source:" not in c:
            errors.append(f"constraint {i} has no '(source: ...)': {c[:60]}")
    done = bullets(secs.get("Done when", ""))
    if not 3 <= len(done) <= 6:
        errors.append(f"'## Done when' needs 3 to 6 checks, found {len(done)}")
    errors += [f"done-when check {i} has no concrete value (number, amount, or exact `name`): {d[:60]}"
               for i, d in enumerate(done, 1) if not CONCRETE_RE.search(d)]
    items = stories(text)
    if not items and secs.get("Stories"):
        errors.append("no stories: use '### 1.1 <title>' with covers/verify/after/test lines")
    ids = [s.id for s in items]
    covered: set[str] = set()
    for s in items:
        if not s.covers:
            errors.append(f"story {s.id}: 'covers' is empty")
        for r in s.covers:
            if r not in rids:
                errors.append(f"story {s.id} covers unknown requirement {r}")
        covered |= set(s.covers)
        if not s.verify:
            errors.append(f"story {s.id}: 'verify' is empty")
        for a in s.after:
            if a not in ids:
                errors.append(f"story {s.id} is after unknown story {a}")
        if not s.test:
            errors.append(f"story {s.id}: 'test' (acceptance test file) is missing")
        elif root is not None and not (root / s.test).exists():
            errors.append(f"story {s.id}: acceptance test {s.test} not found")
    errors += [f"requirement {r} is covered by no story" for r in rids if r not in covered]
    errors += [f"open question blocks {b}" for b in open_items(text).blocking]
    found, scenario_errors = scenarios(text)
    errors += scenario_errors
    errors += [f"evidence scenario {s.id} names unknown requirement {r}"
               for s in found for r in s.requirements if r not in rids]
    if subscribers is not None:
        errors += [f"evidence scenario {s.id} names subscriber {t}, which is not in the sample data (seed 42)"
                   for s in found for t in SUBSCRIBER_RE.findall(s.path) if t not in subscribers]
    try:
        build_order(items)
    except ValueError as exc:
        errors.append(str(exc))
    return errors + _placeholders(text)


def requirement_ids(text: str) -> list[str]:
    return [m.group(1) for line in bullets(sections(text).get("Requirements", ""))
            if (m := R_LINE_RE.match(line))]


# --- architecture and plans ------------------------------------------------------------------


def architecture(text: str) -> list[str]:
    errors = _missing(sections(text), ARCH_SECTIONS)
    if not re.search(r"^### +D\d+", text, re.M):
        errors.append("'## Decisions' needs ADR-style entries '### D1 <title>'")
    return errors + _placeholders(text)


def frontmatter(text: str) -> dict[str, str]:
    m = FRONTMATTER_RE.match(text)
    out: dict[str, str] = {}
    if m:
        for line in m.group(1).splitlines():
            if ":" in line and not line.startswith((" ", "-")):
                k, _, v = line.partition(":")
                out[k.strip()] = v.split(" #", 1)[0].strip().strip("'\"")
    return out


def set_status(text: str, status: str) -> str:
    return re.sub(r"^status:.*$", f"status: {status}", text, count=1, flags=re.M)


def plan(text: str, story: str) -> list[str]:
    fm = frontmatter(text)
    errors = []
    if fm.get("status") != "ready-for-dev":
        reason = fm.get("blocked_reason", "")
        errors.append(f"plan {story}: status is '{fm.get('status', 'missing')}', not ready-for-dev"
                      + (f" ({reason})" if reason else ""))
    required = ONESHOT_PLAN_SECTIONS if fm.get("route") == "oneshot" else PLAN_SECTIONS
    errors += [f"plan {story}: {e}" for e in _missing(sections(text), required)]
    return errors


# --- review ---------------------------------------------------------------------------------


def verdict(text: str) -> str | None:
    m = re.search(r"^Verdict:\s*\**\s*(approve|revise)\b", text, re.M | re.I)
    return m.group(1).lower() if m else None


def findings(text: str) -> list[str]:
    return bullets(sections(text).get("Findings", ""))


def review(text: str, rids: list[str]) -> list[str]:
    errors = []
    if verdict(text) is None:
        errors.append("missing 'Verdict: approve' or 'Verdict: revise'")
    for f in findings(text):
        m = re.match(r"^\[(R\d+)\]\s*\((high|medium|low)\)", f)
        if not m:
            errors.append(f"finding not tied to a requirement as '[R<n>] (high|medium|low)': {f[:60]}")
        elif rids and m.group(1) not in rids:
            errors.append(f"finding names unknown requirement {m.group(1)}")
    return errors
