"""Replay: each agent stage writes the recorded artefacts of a real run (recordings/<scenario>/).

Layout of a recording:

    manifest.toml                 provenance ("real" or "placeholder"), model and cost per stage
    intake/questions.json         Mary's questions with the requester's recorded answers
    intake/intent.md, interview.md
    specs/specs.md, specs/files/  files copied to the same path in the repo (acceptance tests)
    plan/architecture.md, plan/plans/<story>.md
    review/review.md
    build/<story>/<candidate>.patch   good, cand-1, ...; header 'adlc-replay-status: built|blocked'
    mr/code-review.md
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from factory.config import Config

STATUS_RE = re.compile(r"^adlc-replay-status:\s*(\w+)", re.M)
REASON_RE = re.compile(r"^adlc-replay-reason:\s*(.+)$", re.M)


def manifest(cfg: Config) -> dict[str, Any]:
    path = cfg.recordings / "manifest.toml"
    if not path.exists():
        raise FileNotFoundError(f"no recording at {path.relative_to(cfg.root)}")
    with path.open("rb") as fh:
        return tomllib.load(fh)


def stage_info(cfg: Config, stage: str) -> dict[str, Any]:
    m = manifest(cfg)
    info = dict(m.get("stages", {}).get(stage, {}))
    info.setdefault("provenance", m.get("recording", {}).get("provenance", "unknown"))
    return info


def file(cfg: Config, rel: str) -> Path:
    path = cfg.recordings / rel
    if not path.exists():
        raise FileNotFoundError(f"recording file missing: {path.relative_to(cfg.root)}")
    return path


def copy(cfg: Config, rel: str, dest: Path) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(file(cfg, rel), dest)
    return dest


def copy_tree(cfg: Config, rel: str, dest_root: Path) -> list[str]:
    """Copy recordings/<scenario>/<rel>/** to the same relative paths under dest_root."""
    src = cfg.recordings / rel
    written = []
    for f in sorted(p for p in src.rglob("*") if p.is_file()):
        target = dest_root / f.relative_to(src)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(f, target)
        written.append(str(f.relative_to(src)))
    return written


def questions(cfg: Config) -> list[dict[str, str]]:
    return json.loads(file(cfg, "intake/questions.json").read_text(encoding="utf-8"))


def candidates(cfg: Config, story: str) -> list[str]:
    found = sorted(p.stem for p in (cfg.recordings / "build" / story).glob("*.patch"))
    return [c for c in ("good",) if c in found] + [c for c in found if c != "good"]


@dataclass
class Patch:
    path: Path
    status: str
    reason: str
    has_diff: bool


def patch(cfg: Config, story: str, candidate: str) -> Patch:
    path = cfg.recordings / "build" / story / f"{candidate}.patch"
    if not path.exists():
        listing = ", ".join(candidates(cfg, story)) or "none"
        raise FileNotFoundError(f"no recorded build {candidate} for story {story}; available: {listing}")
    text = path.read_text(encoding="utf-8")
    header = text.split("\ndiff --git", 1)[0]
    status = STATUS_RE.search(header)
    reason = REASON_RE.search(header)
    return Patch(path, status.group(1) if status else "built", reason.group(1).strip() if reason else "",
                 "diff --git" in text)


def apply(p: Patch, workdir: Path) -> tuple[int, str]:
    """git apply the recorded build. A patch whose change is already on the branch (an earlier run of
    this recording was merged into the default branch) counts as applied, with nothing to commit."""
    proc = subprocess.run(["git", "apply", "--whitespace=nowarn", str(p.path)], cwd=workdir,
                          capture_output=True, text=True)
    if proc.returncode:
        back = subprocess.run(["git", "apply", "--reverse", "--check", str(p.path)], cwd=workdir,
                              capture_output=True, text=True)
        if back.returncode == 0:
            return 0, "already on the branch (merged earlier): nothing to apply"
    return proc.returncode, proc.stdout + proc.stderr
