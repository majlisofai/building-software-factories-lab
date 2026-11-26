"""Agent runtime: Claude Code headless (`claude -p`) on OpenRouter open-weight models.

OpenRouter's Claude Code setup: ANTHROPIC_BASE_URL=https://openrouter.ai/api,
ANTHROPIC_AUTH_TOKEN=$OPENROUTER_API_KEY, ANTHROPIC_API_KEY="". Every Claude Code model slot is
set, so background and subagent calls also stay on the chosen open-weight models.

Claude Code prices every model as Claude, so its cost summary is wrong here: the factory reads the
OpenRouter key's usage before and after each call and records the difference.
"""

from __future__ import annotations

import json
import os
import re
import shlex
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path
from urllib.request import Request, urlopen

from factory.config import Config

OPENROUTER = "https://openrouter.ai/api"
# BMad's skills commit their work; a CI container has no git identity, so the agent gets one.
GIT_IDENTITY = {"GIT_AUTHOR_NAME": "ADLC agent", "GIT_AUTHOR_EMAIL": "agent@adlc.local",
                "GIT_COMMITTER_NAME": "ADLC agent", "GIT_COMMITTER_EMAIL": "agent@adlc.local"}


@dataclass
class AgentResult:
    code: int
    result: str
    transcript: str
    turns: int | None
    cost_usd: float | None
    model: str
    seconds: float
    timed_out: bool = False


def render(cfg: Config, name: str, **values: object) -> str:
    """prompts/<name>.md with {{key}} replaced."""
    path = cfg.prompts / f"{name}.md"
    if not path.exists():
        raise FileNotFoundError(f"prompts/{name}.md not found: this stage's prompt is added in its lab "
                                "(see README, Labs); check out the lab's start tag to catch up")
    text = path.read_text(encoding="utf-8")
    for key, value in values.items():
        text = text.replace("{{" + key + "}}", str(value))
    left = sorted(set(re.findall(r"\{\{(\w+)\}\}", text)))
    if left:
        raise ValueError(f"prompts/{name}.md: no value for {', '.join(left)}")
    return text


def model_env(cfg: Config, model: str) -> dict[str, str]:
    key = cfg.env.get("OPENROUTER_API_KEY", "")
    fast = cfg.models["fast"] or model
    return {
        "ANTHROPIC_BASE_URL": OPENROUTER,
        "ANTHROPIC_AUTH_TOKEN": key,
        "ANTHROPIC_API_KEY": "",
        "ANTHROPIC_MODEL": model,
        "ANTHROPIC_DEFAULT_OPUS_MODEL": model,
        "ANTHROPIC_DEFAULT_SONNET_MODEL": model,
        "ANTHROPIC_DEFAULT_HAIKU_MODEL": fast,
        "CLAUDE_CODE_SUBAGENT_MODEL": model,
        "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1",
        "DISABLE_TELEMETRY": "1",
    }


def openrouter_usage(key: str) -> float | None:
    """Credits used by this key so far (USD), from OpenRouter's /api/v1/key."""
    if not key:
        return None
    try:
        req = Request(f"{OPENROUTER}/v1/key", headers={"Authorization": f"Bearer {key}"})
        with urlopen(req, timeout=20) as resp:
            return float(json.load(resp)["data"]["usage"])
    except Exception:  # cost is best effort; never fail a stage on it
        return None


def parse_stream(stdout: str) -> tuple[str, int | None]:
    """Final result text and turns from Claude Code's stream-json (or json) output."""
    result, turns = "", None
    for line in stdout.splitlines():
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if event.get("type") == "result":
            result = event.get("result") or ""
            turns = event.get("num_turns")
    return result, turns


def run(cfg: Config, prompt: str, stage: str, cwd: Path, model: str | None = None) -> AgentResult:
    """One headless agent call. The prompt is the final argument."""
    model = model or cfg.model(stage)
    cmd = [*shlex.split(cfg.agent_command), "--model", model, "--max-turns", str(cfg.max_turns)]
    if cfg.allowed_tools:
        # one "=" argument: --allowedTools is variadic and would swallow the prompt otherwise
        cmd.append("--allowedTools=" + ",".join(cfg.allowed_tools))
    cmd.append(prompt)
    env = {**GIT_IDENTITY, **os.environ, **cfg.env, **model_env(cfg, model)}
    key = cfg.env.get("OPENROUTER_API_KEY", "")
    before = openrouter_usage(key)
    started = time.monotonic()
    try:
        proc = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True,
                              timeout=cfg.timeout_s, stdin=subprocess.DEVNULL)
        code, out, err, timed_out = proc.returncode, proc.stdout, proc.stderr, False
    except subprocess.TimeoutExpired as exc:
        out = exc.stdout.decode() if isinstance(exc.stdout, bytes) else (exc.stdout or "")
        code, err, timed_out = -1, f"killed after timeout_s={cfg.timeout_s}", True
    except FileNotFoundError:
        return AgentResult(127, "", f"agent command not found: {cmd[0]}", None, None, model, 0.0)
    seconds = time.monotonic() - started
    after = openrouter_usage(key)
    cost = round(after - before, 6) if before is not None and after is not None else None
    result, turns = parse_stream(out)
    return AgentResult(code, result, out + ("\n" + err if err else ""), turns, cost, model,
                       seconds, timed_out)


def interactive_command(cfg: Config) -> list[str]:
    """Interactive Claude Code for the intake interview (the learner talks to Mary)."""
    return shlex.split(cfg.env.get("ADLC_INTERACTIVE", "claude"))


def run_interactive(cfg: Config, prompt: str, cwd: Path) -> int:
    env = {**os.environ, **cfg.env}
    if cfg.env.get("OPENROUTER_API_KEY"):
        env.update(model_env(cfg, cfg.model("intake")))
    return subprocess.call([*interactive_command(cfg), prompt], cwd=cwd, env=env)
