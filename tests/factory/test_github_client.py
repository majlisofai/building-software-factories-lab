"""The GitHub REST adapter against the offline fake."""

import argparse
from pathlib import Path

import pytest

from factory import config, fakegithub
from factory.__main__ import cmd_project_setup
from factory.github import GitHub, GitHubError


@pytest.fixture()
def gh():
    store = fakegithub.Store()
    url, server = fakegithub.serve(store)
    yield GitHub(url, fakegithub.TOKEN, fakegithub.REPOSITORY), store
    server.shutdown()


def test_issues_labels_and_comments(gh):
    client, store = gh
    client.ensure_labels({"adlc::ready": "#111111", "adlc::done": "#222222"})
    client.ensure_labels({"adlc::ready": "#111111"})
    assert len(store.data["labels"]) == 2
    issue = client.create_issue("A", "body a", ["adlc::ready"])
    client.create_issue("B", "body b", [])
    assert [item["number"] for item in client.issues(labels="adlc::ready")] == [issue["number"]]
    client.update_issue(issue["number"], add=["adlc::done"], remove=["adlc::ready"], state="closed")
    assert client.issue(issue["number"])["labels"] == ["adlc::done"]
    assert client.issues(labels="adlc::ready") == []
    assert [item["number"] for item in client.issues(state="closed")] == [issue["number"]]
    client.comment_issue(issue["number"], "hello")
    assert client.issue_comments(issue["number"])[0]["body"] == "hello"


def test_pull_requests_workflows_files_and_urls(gh):
    client, store = gh
    pull = client.create_pr("adlc/1-x", "main", "T", "D")
    assert client.find_pr("adlc/1-x")["number"] == pull["number"]
    assert client.find_pr("adlc/9-y") is None
    client.update_pr(pull["number"], body="D2")
    assert store.pr(pull["number"])["body"] == "D2"
    client.comment_pr(pull["number"], "review")
    assert client.pr_comments(pull["number"])[0]["body"] == "review"
    run = client.dispatch_workflow("stages.yml", "adlc/1-x", {"issue": "1", "branch": "adlc/1-x"})
    assert run["id"] == 1 and client.workflow_runs()[0]["inputs"]["issue"] == "1"
    assert client.blob_url("b", "adlc/1/x.md").endswith("/blob/b/adlc/1/x.md")


def test_pagination(gh):
    client, _ = gh
    for number in range(105):
        client.create_issue(f"I{number}", "", [])
    assert len(client.issues()) == 105


def test_bad_token_and_missing_settings(gh):
    client, _ = gh
    with pytest.raises(GitHubError, match="401"):
        GitHub(client.api, "wrong", fakegithub.REPOSITORY).issues()
    with pytest.raises(GitHubError, match="GITHUB_API_URL"):
        GitHub("", "", "")


def test_project_setup_protects_default_branch_and_sets_variables(gh):
    client, store = gh
    root = Path(__file__).resolve().parents[2]
    cfg = config.load(root, env={
        "GITHUB_API_URL": client.api,
        "GITHUB_REPOSITORY": fakegithub.REPOSITORY,
        "GITHUB_TOKEN": fakegithub.TOKEN,
        "ADLC_IMAGE": "ghcr.io/example/adlc-ci:main",
    })

    def setup(current, force=False):
        return cmd_project_setup(current, argparse.Namespace(force=force))

    assert setup(cfg) == 0
    protection = store.data["protections"]["main"]
    assert protection["required_status_checks"]["contexts"] == ["ADLC exact head"]
    assert protection["required_pull_request_reviews"]["required_approving_review_count"] == 1
    variables = store.data["variables"]
    assert variables["ADLC_IMAGE"] == "ghcr.io/example/adlc-ci:main"
    assert variables["ADLC_AGENT"] == "replay"
    assert len(store.data["labels"]) == 7
    other = config.load(root, env={**cfg.env, "ADLC_IMAGE": "ghcr.io/example/adlc-ci:next",
                                   "ADLC_AGENT": "claude"})
    setup(other)
    assert variables["ADLC_IMAGE"] == "ghcr.io/example/adlc-ci:main"
    assert variables["ADLC_AGENT"] == "replay"
    setup(other, force=True)
    assert variables["ADLC_IMAGE"] == "ghcr.io/example/adlc-ci:next"
    assert variables["ADLC_AGENT"] == "claude"
