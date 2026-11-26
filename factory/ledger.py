"""Stage ledger: adlc/<iid>/ledger.jsonl on the issue branch, one JSON record per stage run.

The ledger travels with the branch (and lands on the default branch with the merge), so every CI
job sees the records of the jobs before it, and make metrics can read it back over the API.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def path(root: Path, iid: int) -> Path:
    return root / "adlc" / str(iid) / "ledger.jsonl"


def read_text(text: str) -> list[dict[str, Any]]:
    return [json.loads(line) for line in text.splitlines() if line.strip()]


def read(root: Path, iid: int) -> list[dict[str, Any]]:
    p = path(root, iid)
    return read_text(p.read_text(encoding="utf-8")) if p.exists() else []


def append(root: Path, iid: int, record: dict[str, Any]) -> dict[str, Any]:
    p = path(root, iid)
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, sort_keys=True) + "\n")
    return record


def last(records: list[dict[str, Any]], stage: str, verdict: str | None = None) -> dict | None:
    hits = [r for r in records if r["stage"] == stage and (verdict is None or r["verdict"] == verdict)]
    return hits[-1] if hits else None
