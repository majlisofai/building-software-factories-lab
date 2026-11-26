"""Thin git helpers."""

from __future__ import annotations

import subprocess
from pathlib import Path

IDENTITY = ["-c", "user.name=forge", "-c", "user.email=forge@factory.local"]


class GitError(RuntimeError):
    pass


def git(cwd: Path, *args: str, check: bool = True) -> str:
    proc = subprocess.run(["git", *IDENTITY, *args], cwd=cwd, capture_output=True, text=True)
    if check and proc.returncode != 0:
        raise GitError(f"git {' '.join(args)}: {proc.stderr.strip() or proc.stdout.strip()}")
    return proc.stdout


def head(cwd: Path) -> str:
    return git(cwd, "rev-parse", "HEAD").strip()


def current_branch(cwd: Path) -> str:
    return git(cwd, "rev-parse", "--abbrev-ref", "HEAD").strip()


def ref_exists(cwd: Path, ref: str) -> bool:
    return git(cwd, "rev-parse", "--verify", "--quiet", ref, check=False).strip() != ""


def diff(cwd: Path, base: str, head_ref: str = "HEAD") -> str:
    return git(cwd, "diff", "--no-color", "--no-ext-diff", f"{base}..{head_ref}")


def changed_files(cwd: Path, base: str, head_ref: str = "HEAD") -> list[tuple[str, str]]:
    """(status, path) pairs; renames report both old and new paths."""
    out = git(cwd, "diff", "--name-status", "--no-renames", f"{base}..{head_ref}")
    pairs = []
    for line in out.splitlines():
        status, _, path = line.partition("\t")
        pairs.append((status[:1], path))
    return pairs


def numstat_lines(cwd: Path, base: str, head_ref: str = "HEAD") -> int:
    total = 0
    for line in git(cwd, "diff", "--numstat", f"{base}..{head_ref}").splitlines():
        added, removed, _ = line.split("\t", 2)
        total += (int(added) if added != "-" else 0) + (int(removed) if removed != "-" else 0)
    return total
