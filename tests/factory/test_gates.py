"""Test gates run the frozen tests at their own paths, so tests that use the repo layout work."""

import subprocess
import sys
from pathlib import Path

from factory import config, gates

REPO = Path(__file__).resolve().parents[2]
FROZEN = ('from pathlib import Path\n\n\ndef test_reads_sample_data():\n'
          '    data = Path(__file__).resolve().parents[2] / "data" / "usage" / "x.txt"\n'
          '    assert data.read_text() == "ok"\n')


def git(cwd, *args):
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd=cwd, check=True,
                          capture_output=True, text=True).stdout.strip()


def test_acceptance_runs_the_frozen_copy_in_the_tree_and_restores_the_branch_copy(tmp_path):
    git(tmp_path, "init", "-q", "-b", "main")
    (tmp_path / "tests/acceptance").mkdir(parents=True)
    test = tmp_path / "tests/acceptance/test_story_1_1.py"
    test.write_text(FROZEN)
    git(tmp_path, "add", "-A")
    git(tmp_path, "commit", "-q", "-m", "specs")
    specs = git(tmp_path, "rev-parse", "HEAD")
    (tmp_path / "data/usage").mkdir(parents=True)
    (tmp_path / "data/usage/x.txt").write_text("ok")
    test.write_text("def test_weakened():\n    assert True\n")  # the branch's copy, edited
    ctx = gates.GateContext(config.load(REPO, env={}), tmp_path, "main", specs, [], tmp_path / "junit")
    r = gates.acceptance(ctx)
    assert r.status == gates.PASS, r.evidence
    assert "1 passed" in r.reason and (tmp_path / "junit/acceptance.xml").exists()
    assert test.read_text().startswith("def test_weakened")
    (tmp_path / "data/usage/x.txt").write_text("broken")
    assert gates.acceptance(ctx).status == gates.FAIL  # the frozen test ran, not the weakened copy


def test_gate_subprocesses_do_not_receive_factory_credentials(tmp_path, monkeypatch):
    monkeypatch.setenv("GITHUB_TOKEN", "github-secret")
    monkeypatch.setenv("OPENROUTER_API_KEY", "openrouter-secret")
    code, output = gates._run([
        sys.executable,
        "-c",
        "import os; print(os.getenv('GITHUB_TOKEN'), os.getenv('OPENROUTER_API_KEY'))",
    ], tmp_path)
    assert code == 0
    assert output == "None None"
