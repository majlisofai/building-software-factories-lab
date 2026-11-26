"""Agent runtime: OpenRouter model slots, prompt rendering, headless call contract (stand-in agent)."""

import json
import stat
from pathlib import Path

import pytest

from factory import agent, config

ROOT = Path(__file__).resolve().parents[2]


def cfg(**env):
    return config.load(ROOT, env=env)


def test_mode_defaults_to_replay_without_key_and_claude_with_key():
    assert cfg().agent_mode == "replay"
    assert cfg(OPENROUTER_API_KEY="k").agent_mode == "claude"
    assert cfg(OPENROUTER_API_KEY="k", ADLC_AGENT="replay").agent_mode == "replay"


def test_models_per_stage_and_overrides():
    c = cfg()
    assert c.model("plan") == "z-ai/glm-5.3"
    assert c.model("review") == "deepseek/deepseek-v4.1-flash"
    assert cfg(ADLC_MODEL_PLAN="x/y").model("plan") == "x/y"
    assert cfg(ADLC_MODEL="a/b").model("build") == "a/b"


def test_model_env_sets_every_claude_code_slot():
    env = agent.model_env(cfg(OPENROUTER_API_KEY="sk-or-test"), "z-ai/glm-5.3")
    assert env["ANTHROPIC_BASE_URL"] == "https://openrouter.ai/api"
    assert env["ANTHROPIC_AUTH_TOKEN"] == "sk-or-test" and env["ANTHROPIC_API_KEY"] == ""
    for slot in ("ANTHROPIC_MODEL", "ANTHROPIC_DEFAULT_OPUS_MODEL", "ANTHROPIC_DEFAULT_SONNET_MODEL",
                 "CLAUDE_CODE_SUBAGENT_MODEL"):
        assert env[slot] == "z-ai/glm-5.3"
    assert env["ANTHROPIC_DEFAULT_HAIKU_MODEL"] == "deepseek/deepseek-v4.1-flash"


def test_render_fills_values_and_names_missing_ones():
    text = agent.render(cfg(), "plan", iid=3, dir="adlc/3", story="1.2", test="tests/acceptance/t.py")
    assert "ticket 1.2. Halt after planning." in text and "#3" in text
    with pytest.raises(ValueError, match="no value for"):
        agent.render(cfg(), "plan", iid=3)
    with pytest.raises(FileNotFoundError, match="prompts/nope.md"):
        agent.render(cfg(), "nope")


def test_parse_stream():
    out = "\n".join([json.dumps({"type": "system"}),
                     json.dumps({"type": "result", "result": "done", "num_turns": 7})])
    assert agent.parse_stream(out) == ("done", 7)


def test_run_passes_prompt_last_with_model_and_tools(tmp_path, monkeypatch):
    script = tmp_path / "fake-claude"
    script.write_text("#!/usr/bin/env python3\nimport json, os, sys\n"
                      "open('ARGS.json', 'w').write(json.dumps({'argv': sys.argv[1:], "
                      "'model': os.environ['ANTHROPIC_MODEL'], 'base': os.environ['ANTHROPIC_BASE_URL'], "
                      "'git': os.environ.get('GIT_COMMITTER_EMAIL')}))\n"
                      "print(json.dumps({'type': 'result', 'result': 'ok', 'num_turns': 3}))\n")
    script.chmod(script.stat().st_mode | stat.S_IEXEC)
    monkeypatch.setattr(agent, "openrouter_usage", lambda key: None)
    c = cfg(OPENROUTER_API_KEY="k")
    from dataclasses import replace

    c = replace(c, agent_command=str(script))
    res = agent.run(c, "PROMPT TEXT", "build", tmp_path)
    args = json.loads((tmp_path / "ARGS.json").read_text())
    assert res.code == 0 and res.result == "ok" and res.turns == 3
    assert args["argv"][-1] == "PROMPT TEXT"
    assert args["argv"][args["argv"].index("--model") + 1] == "z-ai/glm-5.3" == args["model"]
    assert any(a.startswith("--allowedTools=") and "Bash(uv run:*)" in a for a in args["argv"])
    assert args["base"] == "https://openrouter.ai/api"
    assert args["git"] == "agent@adlc.local"  # BMad commits; CI containers have no git identity
