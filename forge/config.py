"""Factory configuration (forge.toml) and repository paths."""

from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Config:
    root: Path
    agent_command: str
    max_turns: int
    timeout_s: int
    max_cost_usd: float
    gate_order: tuple[str, ...]
    max_diff_lines: int
    coverage_min: int
    forbidden_paths: tuple[str, ...]
    base_branch: str

    @property
    def forge_dir(self) -> Path:
        return self.root / ".forge"

    @property
    def worktrees(self) -> Path:
        return self.forge_dir / "worktrees"

    @property
    def transcripts(self) -> Path:
        return self.forge_dir / "transcripts"

    @property
    def prompts(self) -> Path:
        return self.forge_dir / "prompts"

    @property
    def ledger_path(self) -> Path:
        return self.forge_dir / "runs.jsonl"

    @property
    def reports(self) -> Path:
        return self.root / "reports"


def load(root: Path | None = None) -> Config:
    root = (root or Path(os.environ.get("FORGE_ROOT", Path.cwd()))).resolve()
    with (root / "forge.toml").open("rb") as fh:
        raw = tomllib.load(fh)
    budgets, gates = raw.get("budgets", {}), raw.get("gates", {})
    return Config(
        root=root,
        agent_command=raw.get("agent", {}).get("command", "replay"),
        max_turns=int(budgets.get("max_turns", 30)),
        timeout_s=int(budgets.get("timeout_s", 900)),
        max_cost_usd=float(budgets.get("max_cost_usd", 2.0)),
        gate_order=tuple(gates.get("order", ())),
        max_diff_lines=int(gates.get("max_diff_lines", 200)),
        coverage_min=int(gates.get("coverage_min", 80)),
        forbidden_paths=tuple(raw.get("policy", {}).get("forbidden_paths", ())),
        base_branch=raw.get("repo", {}).get("base_branch", "main"),
    )
