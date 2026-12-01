"""Factory tests: a throw-away git copy and the offline GitHub API (no network or agent)."""

import shutil
import subprocess
from pathlib import Path

import pytest

from factory import config, fakegithub, stages
from factory.github import GitHub

REPO = Path(__file__).resolve().parents[2]


def _git(cwd: Path, *args: str) -> str:
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd=cwd,
                          check=True, capture_output=True, text=True).stdout


def make_copy(dest: Path) -> Path:
    """The working tree (tracked + untracked, not ignored) as a fresh repo on main."""
    files = _git(REPO, "ls-files", "--cached", "--others", "--exclude-standard").splitlines()
    for rel in files:
        src = REPO / rel
        if src.is_file() and not rel.startswith((".claude/", ".agents/")):
            (dest / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dest / rel)
    _git(dest, "init", "-q", "-b", "main")
    _git(dest, "add", "-A")
    _git(dest, "commit", "-q", "-m", "start")
    return dest


class Factory:
    """A repository copy wired to the GitHub fake: config, client, and store."""

    def __init__(self, root: Path, **env: str):
        self.root = root
        self.store = fakegithub.Store(repo=root)
        self.url, self.server = fakegithub.serve(self.store)
        self.env = {"GITHUB_API_URL": self.url, "GITHUB_TOKEN": fakegithub.TOKEN,
                    "GITHUB_REPOSITORY": fakegithub.REPOSITORY, "ADLC_AGENT": "replay", **env}
        self.cfg = config.load(root, env=self.env)
        self.gh = GitHub(self.url, fakegithub.TOKEN, fakegithub.REPOSITORY)

    def with_env(self, **env: str) -> config.Config:
        return config.load(self.root, env={**self.env, **env})

    def ticket(self) -> dict:
        intent = (REPO / "recordings/NIM-1/intake/intent.md").read_text()
        self.gh.ensure_labels({name: color for name, color in config.LABELS.values()})
        return self.gh.create_issue("Nimbus Mobile usage-rating service", intent, [config.label("ready")])

    def job(self, iid: int, branch: str, cfg: config.Config | None = None) -> stages.Job:
        cfg = cfg or self.cfg
        if subprocess.run(["git", "rev-parse", "--abbrev-ref", "HEAD"], cwd=self.root, capture_output=True,
                          text=True).stdout.strip() != branch:
            _git(self.root, "checkout", "-q", branch)
        return stages.Job(cfg, self.gh, iid, self.gh.issue(iid), branch, None)

    def close(self) -> None:
        self.server.shutdown()


@pytest.fixture()
def factory(tmp_path):
    f = Factory(make_copy(tmp_path))
    yield f
    f.close()


@pytest.fixture(scope="session")
def reviewed(tmp_path_factory):
    """One issue taken through pickup, specs, plan, review (replay); shared, read-only."""
    f = Factory(make_copy(tmp_path_factory.mktemp("reviewed")))
    issue = f.ticket()
    started = stages.pickup(f.cfg, f.gh, None, start_workflow=False)
    job = f.job(issue["number"], started["branch"])
    for name in ("specs", "plan", "review"):
        stages.RUNNERS[name](job)
    f.reviewed_sha = _git(f.root, "rev-parse", "HEAD").strip()
    f.iid, f.branch = issue["number"], started["branch"]
    yield f
    f.close()
