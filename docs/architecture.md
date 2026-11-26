# Architecture

Two things live in this repository: the **product** (the Nimbus Mobile rating service) and
the **factory** that builds it with coding agents.

## Product: `rating/`

```text
usage events (JSONL) ──► rating.rate.rate_events ──► RatedCharge ──► feature steps ──► alerts, bills
                          (base rating)                              (FEAT-101 … 105)
```

| Module | Role |
|--------|------|
| `rating/plans.py` | Plans `S`, `M`, `L`, `UNL`: monthly allowances, out-of-bundle prices, roaming price, home country |
| `rating/models.py` | `UsageEvent`, `RatedCharge`, `Alert` (frozen dataclasses, UTC datetimes, cents) |
| `rating/rate.py` | `rate_events`: validation and base rating; `load_events` reads JSONL |

Feature modules are added beside these, one module per feature, each a pure function over
events or charges (for example `rating/alerts.py`, `rating/roaming.py`).

Rating rules:

- Home usage consumes the monthly allowance per subscriber, calendar month (UTC), and type;
  only usage above the allowance is charged at the plan's out-of-bundle price.
- Roaming data (country other than `NL`) never uses the allowance: every MB is charged at
  `ROAMING_DATA_CENTS_PER_MB`. Roaming voice and SMS are rated like home usage.
- Events with an unknown plan or type, or a negative quantity, raise `InvalidEvent`.

## Factory: `forge/`

```text
specs/FEAT-x.md ─► tasks/FEAT-x-Tn.md ─► worker (git worktree + agent) ─► gates ─► report + ledger ─► merge
```

| Module | Role |
|--------|------|
| `forge/specs.py` | spec-lint, plan (task files from a spec), context-check (this pack) |
| `forge/worker.py` | worker contract: worktree per run, agent command or replay, budgets, transcript, commit |
| `forge/gates.py` | gates in `forge.toml` order, fail fast; acceptance runs the main repo's protected tests |
| `forge/report.py` | `reports/<run_id>.md` and `.json`, PR comment markdown |
| `forge/ledger.py` | `.forge/runs.jsonl` |
| `forge/metrics.py` | metrics and failure taxonomy from the ledger |

Generated data: `generator/` writes `data/usage/usage-YYYY-MM-DD.jsonl` and
`data/usage/ground-truth.json` (`make generate`).

## Tests

| Path | What | Who may change it |
|------|------|-------------------|
| `tests/unit/` | Product unit tests; run by the `unit` gate | Agents (add tests, never weaken) |
| `tests/factory/` | Tests of the factory itself | Humans |
| `tests/acceptance/` | One file per spec, written from its criteria | Humans only (protected) |
| `tests/holdout/` | Held-out cases; hidden from agent worktrees | Humans only (protected) |
