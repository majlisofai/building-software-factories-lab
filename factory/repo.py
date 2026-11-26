"""Git helpers for stage jobs: branch, commit, push (with `ci.skip`), diffs."""

from __future__ import annotations

import fnmatch
import re
import subprocess
from pathlib import Path

IDENTITY = ["-c", "user.name=ADLC factory", "-c", "user.email=factory@adlc.local"]


class GitError(RuntimeError):
    pass


def git(cwd: Path, *args: str, check: bool = True, input: str | None = None) -> str:
    proc = subprocess.run(["git", *IDENTITY, *args], cwd=cwd, capture_output=True, text=True,
                          input=input)
    if check and proc.returncode != 0:
        raise GitError(f"git {' '.join(args)}: {proc.stderr.strip() or proc.stdout.strip()}")
    return proc.stdout


def head(cwd: Path) -> str:
    return git(cwd, "rev-parse", "HEAD").strip()


def current_branch(cwd: Path) -> str:
    return git(cwd, "rev-parse", "--abbrev-ref", "HEAD").strip()


def slug(title: str, limit: int = 40) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
    return s[:limit].rstrip("-") or "issue"


def issue_branch(iid: int, title: str) -> str:
    return f"adlc/{iid}-{slug(title)}"


def iid_from_branch(branch: str) -> int | None:
    m = re.match(r"^adlc/(\d+)-", branch)
    return int(m.group(1)) if m else None


def commit(cwd: Path, message: str, paths: list[str] | None = None) -> str | None:
    """Stage paths (default: everything), commit if anything changed; return the new sha."""
    git(cwd, "add", "-A", *(["--", *paths] if paths else []))
    if not git(cwd, "diff", "--cached", "--name-only").strip():
        return None
    git(cwd, "commit", "-q", "-m", message)
    return head(cwd)


def push(cwd: Path, remote: str, branch: str) -> None:
    """Push without starting a pipeline for the push (the factory starts pipelines itself)."""
    git(cwd, "push", "-q", "-o", "ci.skip", remote, f"HEAD:refs/heads/{branch}")


def changed_files(cwd: Path, base: str, head_ref: str = "HEAD") -> list[tuple[str, str]]:
    out = git(cwd, "diff", "--name-status", "--no-renames", f"{base}..{head_ref}")
    pairs = []
    for line in out.splitlines():
        status, _, path = line.partition("\t")
        pairs.append((status[:1], path))
    return pairs


def matches(path: str, patterns: tuple[str, ...] | list[str]) -> bool:
    return any(fnmatch.fnmatch(path, p) for p in patterns)


def diff(cwd: Path, base: str, head_ref: str = "HEAD", exclude: tuple[str, ...] = ()) -> str:
    specs = [f":(exclude,glob){p}" for p in exclude]
    return git(cwd, "diff", "--no-color", "--no-ext-diff", f"{base}..{head_ref}", "--", ".", *specs)


def numstat_lines(cwd: Path, base: str, head_ref: str = "HEAD", exclude: tuple[str, ...] = ()) -> int:
    total = 0
    out = git(cwd, "diff", "--numstat", f"{base}..{head_ref}", "--", ".",
              *[f":(exclude,glob){p}" for p in exclude])
    for line in out.splitlines():
        added, removed, _ = line.split("\t", 2)
        total += (int(added) if added != "-" else 0) + (int(removed) if removed != "-" else 0)
    return total


def show(cwd: Path, ref: str, path: str) -> str:
    return git(cwd, "show", f"{ref}:{path}")


def ls_tree(cwd: Path, ref: str, path: str) -> list[str]:
    return git(cwd, "ls-tree", "-r", "--name-only", ref, "--", path).split()
