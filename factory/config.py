"""Factory configuration: adlc.toml plus environment (CI/CD variables win)."""

from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

LABELS = {
    "draft": ("adlc::draft", "#868686"),
    "ready": ("adlc::ready", "#1f75cb"),
    "in-progress": ("adlc::in-progress", "#e9be74"),
    "in-review": ("adlc::in-review", "#6699cc"),
    "done": ("adlc::done", "#108548"),
    "rejected": ("adlc::rejected", "#dd2b0e"),
    "blocked": ("adlc::blocked", "#cc338b"),
}


def label(name: str) -> str:
    return LABELS[name][0]


@dataclass(frozen=True)
class Config:
    root: Path
    key: str
    brief: str
    default_branch: str
    agent_mode: str               # "claude" or "replay"
    agent_command: str
    allowed_tools: tuple[str, ...]
    max_turns: int
    timeout_s: int
    models: dict[str, str]
    max_revise_loops: int
    specs_fix_rounds: int
    gate_order: tuple[str, ...]
    max_diff_lines: int
    diff_exclude: tuple[str, ...]
    protected: tuple[str, ...]
    protected_after_specs: tuple[str, ...]
    evidence_port: int
    evidence_pages: tuple[str, ...]
    image: str
    scenario: str
    candidate: str
    candidate_story: str
    gitlab_url: str
    gitlab_token: str
    project: str
    offline: bool
    env: dict[str, str] = field(default_factory=dict)

    @property
    def recordings(self) -> Path:
        return self.root / "recordings" / self.scenario

    @property
    def prompts(self) -> Path:
        return self.root / "prompts"

    @property
    def reports(self) -> Path:
        return self.root / "reports"

    @property
    def state_dir(self) -> Path:
        """Local, untracked factory state (offline GitLab store, intake work)."""
        return self.root / ".adlc"

    def model(self, stage: str) -> str:
        """Model for a stage: ADLC_MODEL_<STAGE>, then [models].<stage>, then the default."""
        return (self.env.get(f"ADLC_MODEL_{stage.upper()}") or self.models.get(stage)
                or self.models["default"])

    def mode(self, stage: str = "") -> str:
        """Agent mode for a stage: ADLC_AGENT_<STAGE> (claude|replay), then ADLC_AGENT / the default."""
        return (self.env.get(f"ADLC_AGENT_{stage.upper()}") if stage else None) or self.agent_mode


def _env_file(root: Path) -> dict[str, str]:
    """.adlc/local-gitlab.env (written by make gitlab-token / gitlab-project), KEY=VALUE lines."""
    path = root / ".adlc" / "local-gitlab.env"
    out: dict[str, str] = {}
    if path.exists():
        for line in path.read_text().splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                k, _, v = line.partition("=")
                out[k.strip()] = v.strip().strip('"')
    return out


def load(root: Path | None = None, env: dict[str, str] | None = None) -> Config:
    root = (root or Path(os.environ.get("ADLC_ROOT", Path.cwd()))).resolve()
    env = {**_env_file(root), **(dict(os.environ) if env is None else env)}
    with (root / "adlc.toml").open("rb") as fh:
        raw = tomllib.load(fh)
    project, agent, models = raw.get("project", {}), raw.get("agent", {}), raw.get("models", {})
    gates, evidence, replay = raw.get("gates", {}), raw.get("evidence", {}), raw.get("replay", {})
    mode = env.get("ADLC_AGENT") or ("claude" if env.get("OPENROUTER_API_KEY") else "replay")
    model_map = {"default": env.get("ADLC_MODEL") or models.get("default", ""),
                 "fast": env.get("ADLC_MODEL_FAST") or models.get("fast", ""),
                 "escalate": env.get("ADLC_MODEL_ESCALATE") or models.get("escalate", "")}
    model_map.update({k: v for k, v in models.items() if k not in model_map})
    return Config(
        root=root,
        key=project.get("key", "NIM"),
        brief=project.get("brief", "briefs/nimbus-rating.md"),
        default_branch=env.get("CI_DEFAULT_BRANCH") or project.get("default_branch", "main"),
        agent_mode=mode,
        agent_command=agent.get("command", "claude -p"),
        allowed_tools=tuple(agent.get("allowed_tools", ())),
        max_turns=int(env.get("ADLC_MAX_TURNS") or agent.get("max_turns", 150)),
        timeout_s=int(env.get("ADLC_TIMEOUT_S") or agent.get("timeout_s", 3600)),
        models=model_map,
        max_revise_loops=int(raw.get("review", {}).get("max_revise_loops", 2)),
        specs_fix_rounds=int(raw.get("specs", {}).get("lint_fix_rounds", 1)),
        gate_order=tuple(gates.get("order", ())),
        max_diff_lines=int(gates.get("max_diff_lines", 400)),
        diff_exclude=tuple(gates.get("diff_exclude", ())),
        protected=tuple(gates.get("protected", ())),
        protected_after_specs=tuple(gates.get("protected_after_specs", ())),
        evidence_port=int(evidence.get("port", 8000)),
        evidence_pages=tuple(evidence.get("pages", ("/",))),
        image=env.get("ADLC_IMAGE") or raw.get("ci", {}).get("image", "adlc-ci:local"),
        scenario=replay.get("scenario", "NIM-1"),
        candidate=env.get("ADLC_REPLAY_CANDIDATE") or replay.get("candidate", "good"),
        candidate_story=env.get("ADLC_REPLAY_STORY") or replay.get("candidate_story", "1.1"),
        gitlab_url=env.get("ADLC_GITLAB_URL") or env.get("CI_SERVER_URL", ""),
        gitlab_token=env.get("ADLC_GITLAB_TOKEN", ""),
        project=env.get("ADLC_PROJECT") or env.get("CI_PROJECT_ID", ""),
        offline=env.get("ADLC_OFFLINE", "") not in ("", "0", "false"),
        env=env,
    )
