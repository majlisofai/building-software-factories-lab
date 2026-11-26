"""Run ledger: .forge/runs.jsonl, one JSON record per agent run."""

from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Any

_LOCK = threading.Lock()


def read(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8") as fh:
        return [json.loads(line) for line in fh if line.strip()]


def upsert(path: Path, record: dict[str, Any]) -> None:
    """Insert or replace the record with the same run_id."""
    with _LOCK:
        records = [r for r in read(path) if r["run_id"] != record["run_id"]]
        records.append(record)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text("".join(json.dumps(r) + "\n" for r in records), encoding="utf-8")
        tmp.replace(path)


def get(path: Path, run_id: str | None) -> dict[str, Any]:
    """A run by id, or the most recent run when run_id is empty."""
    records = read(path)
    if not records:
        raise LookupError(f"no runs in {path}; start one with make demo or make run")
    if not run_id:
        return max(records, key=lambda r: r["started_at"])
    for r in records:
        if r["run_id"] == run_id:
            return r
    raise LookupError(f"run {run_id} not in {path}")
