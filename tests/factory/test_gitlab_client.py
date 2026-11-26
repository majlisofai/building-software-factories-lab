"""The REST client against the fake GitLab API."""

import pytest

from factory import fakegitlab
from factory.gitlab import GitLab, GitLabError


@pytest.fixture()
def gl(tmp_path):
    store = fakegitlab.Store()
    url, server = fakegitlab.serve(store)
    yield GitLab(url, fakegitlab.TOKEN, "1"), store
    server.shutdown()


def test_issues_labels_notes(gl):
    client, store = gl
    client.ensure_labels({"adlc::ready": "#111111", "adlc::done": "#222222"})
    client.ensure_labels({"adlc::ready": "#111111"})
    assert len(store.data["labels"]) == 2
    a = client.create_issue("A", "body a", ["adlc::ready"])
    client.create_issue("B", "body b", [])
    assert [i["iid"] for i in client.issues(labels="adlc::ready")] == [a["iid"]]
    client.update_issue(a["iid"], add=["adlc::done"], remove=["adlc::ready"], state_event="close")
    assert client.issue(a["iid"])["labels"] == ["adlc::done"]
    assert client.issues(labels="adlc::ready") == []
    assert [i["iid"] for i in client.issues(state="closed")] == [a["iid"]]
    client.comment_issue(a["iid"], "hello")
    assert client.issue_notes(a["iid"])[0]["body"] == "hello"


def test_merge_requests_uploads_pipelines(gl, tmp_path):
    client, store = gl
    mr = client.create_mr("adlc/1-x", "main", "T", "D", ["adlc::in-review"])
    assert client.find_mr("adlc/1-x")["iid"] == mr["iid"]
    assert client.find_mr("adlc/9-y") is None
    client.update_mr(mr["iid"], description="D2")
    assert store.mr(mr["iid"])["description"] == "D2"
    client.comment_mr(mr["iid"], "review")
    assert client.mr_notes(mr["iid"])[0]["body"] == "review"
    png = tmp_path / "shot.png"
    png.write_bytes(b"\x89PNG")
    assert client.upload(png)["markdown"].startswith("![shot.png](/uploads/")
    p = client.create_pipeline("main", {"ADLC_ISSUE_IID": "1"})
    assert client.pipelines()[0]["id"] == p["id"]
    client.create_schedule("ADLC pickup", "main", "*/10 * * * *")
    assert client.schedules()[0]["cron"] == "*/10 * * * *"
    assert client.ci_lint("stages: [a]\njob:\n  stage: a\n  script: [echo]\n")["valid"]
    assert not client.ci_lint("stages: [a]\n")["valid"]
    assert client.blob_url("b", "adlc/1/x.md").endswith("/-/blob/b/adlc/1/x.md")
    assert client.git_push_url().startswith("http://oauth2:fake-token@127.0.0.1:")


def test_pagination(gl):
    client, _ = gl
    for i in range(105):
        client.create_issue(f"I{i}", "", [])
    assert len(client.issues()) == 105


def test_bad_token_and_missing_settings(gl):
    client, _ = gl
    with pytest.raises(GitLabError, match="401"):
        GitLab(client.api.removesuffix("/api/v4"), "wrong", "1").issues()
    with pytest.raises(GitLabError, match="ADLC_GITLAB_URL"):
        GitLab("", "", "")


def test_project_setup_protects_branches_and_sets_protected_variables(gl):
    import argparse
    from pathlib import Path

    from factory import config
    from factory.__main__ import cmd_project_setup

    client, store = gl
    root = Path(__file__).resolve().parents[2]
    cfg = config.load(root, env={"ADLC_GITLAB_URL": client.api.removesuffix("/api/v4"), "ADLC_PROJECT": "1",
                                 "ADLC_GITLAB_TOKEN": fakegitlab.TOKEN, "OPENROUTER_API_KEY": "sk-or-test-key"})
    def setup(c, force=False):
        cmd_project_setup(c, argparse.Namespace(ci_gitlab_url="http://gitlab:8929", reuse_token=False,
                                                no_schedule=True, cron="*/10 * * * *", force=force))

    setup(cfg)
    from factory.__main__ import cmd_schedule

    cmd_schedule(cfg, argparse.Namespace(cron="*/10 * * * *"))
    prot = store.data["protected"]
    assert prot["main"]["merge_access_level"] == 40 and prot["main"]["allow_force_push"] is False
    assert prot["adlc/*"]["push_access_level"] == 30 and prot["adlc/*"]["allow_force_push"] is False
    v = store.data["variables"]
    assert v["ADLC_GITLAB_TOKEN"]["value"] == "fake-project-token-1" and v["ADLC_GITLAB_TOKEN"]["protected"]
    assert v["OPENROUTER_API_KEY"]["masked"] and v["OPENROUTER_API_KEY"]["protected"]
    assert v["ADLC_GITLAB_URL"]["value"] == "http://gitlab:8929"
    assert store.data["tokens"][0]["access_level"] == 30
    assert len(store.data["schedules"]) == 1 and len(store.data["labels"]) == 7
    assert v["ADLC_IMAGE"]["value"] == "adlc-ci:local"  # adlc.toml [ci] image
    # a second run keeps what the class set (image, agent, token); FORCE=1 overwrites
    client.set_variable("ADLC_IMAGE", "registry.class/adlc-ci:1")
    other = config.load(root, env={**cfg.env, "ADLC_IMAGE": "elsewhere:2", "ADLC_AGENT": "claude"})
    setup(other)
    assert v["ADLC_IMAGE"]["value"] == "registry.class/adlc-ci:1" and v["ADLC_AGENT"]["value"] == "replay"
    assert len(store.data["tokens"]) == 1
    setup(other, force=True)
    assert v["ADLC_IMAGE"]["value"] == "elsewhere:2" and v["ADLC_AGENT"]["value"] == "claude"
