"""Factory tests run against a throw-away git copy of this repository (no network, no agent)."""

import shutil
import subprocess
from pathlib import Path

import pytest

from forge import config

REPO = Path(__file__).resolve().parents[2]


def _git(cwd: Path, *args: str) -> str:
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd=cwd,
                          check=True, capture_output=True, text=True).stdout


def make_copy(dest: Path) -> Path:
    """Clone this repo (history kept, so recorded replay bases exist), then overlay the
    working tree (tracked + untracked, not ignored) and commit it on main."""
    dest.rmdir()
    _git(REPO, "clone", "-q", "--no-hardlinks", str(REPO), str(dest))
    _git(dest, "checkout", "-q", "-B", "main")
    files = _git(REPO, "ls-files", "--cached", "--others", "--exclude-standard").splitlines()
    for rel in files:
        src = REPO / rel
        if src.is_file():
            (dest / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dest / rel)
        elif (dest / rel).exists():
            (dest / rel).unlink()
    _git(dest, "add", "-A")
    _git(dest, "commit", "-q", "--allow-empty", "-m", "working tree")
    return dest


@pytest.fixture(scope="session")
def repo(tmp_path_factory) -> Path:
    return make_copy(tmp_path_factory.mktemp("factory-repo"))


@pytest.fixture(scope="session")
def cfg(repo):
    return config.load(repo)


@pytest.fixture()
def fresh_cfg(tmp_path):
    return config.load(make_copy(tmp_path))
