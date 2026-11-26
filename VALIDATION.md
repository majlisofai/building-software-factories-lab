# Validation

Run on 2026-11-26 from a fresh `git clone` of this repository (macOS 26 arm64, Python 3.11.18,
git 2.50.1, GNU Make 3.81). No Docker, no network after `make setup`, no API key.

## Environment

| Command | Result |
|---------|--------|
| `make` | Lists 32 targets grouped by Environment and Lab 01 to Lab 06 |
| `make setup` | `.venv` created, pinned requirements installed (pytest 8.3.4, ruff 0.8.4, coverage 7.6.10) |
| `make test` | `38 passed in 7.07s` (re-run after the replay-base and `make ci RUN=` changes) |
| `make smoke` | `Passed: 10   Failed: 0`, "Host is ready." |
| `make up` | Generated 15061 events (14912 base) for 500 subscribers over 3 days; anomalies duplicate_event_id=149, negative_quantity=75, unknown_plan=75, out_of_order_started_at=75 (2.5% of base events); all environment checks OK; paths printed |
| `make down` | "Nothing to stop: this lab runs no services." |
| `make status`, `make urls` | Branch, agent, data, runs, spec status; report, ledger, metrics, transcript paths |
| `make clean` | Removed `.forge/`, `reports/`, `data/usage/`; run worktrees pruned |

`make smoke` runs `scripts/smoke-host.sh`, which reads `smoke-checks.txt` in the same format as
`scripts/smoke-test.sh`. `smoke-test.sh` needs a Docker Compose stack, and this course has none.

## Lab 01: Factory floor

`make demo` (replay candidates `good`, `cand-1` … `cand-4`): **FEAT-101: 1 accepted, 4 rejected.**
Each run has a gate report under `reports/` and a ledger record.

`make report` printed the last run's gate table and evidence; `make ledger` listed 5 runs.

## Lab 02: Spec and context

| Command | Result |
|---------|--------|
| `make spec-lint SPEC=FEAT-101` | `FEAT-101: OK` |
| `make spec-lint SPEC=FEAT-102` | Fails as shipped: unresolved TODOs, criteria 2–5 not Given/When/Then, empty constraints and out of scope |
| `make acceptance SPEC=FEAT-101` | Fails on main (feature not built): collection error, `rating.alerts` missing |
| `make acceptance SPEC=FEAT-102` | Fails on main: 2 collection errors, `rating.roaming` and `rating.summary` missing |
| `make plan SPEC=FEAT-102` | Wrote `tasks/FEAT-102-T1.md` and `tasks/FEAT-102-T2.md` |
| `make context-check` | `AGENTS.md: OK` |

## Lab 03: Agent workers

| Command | Result |
|---------|--------|
| `make run TASK=FEAT-102-T1 AGENT=replay:good` | Accepted; worktree, transcript, 7 gates passed, report written |
| `make run-parallel TASKS="FEAT-102-T1 FEAT-102-T2"` | Both accepted; T2 gated on `test_feat_102_t2.py` |
| `make worktrees` | Listed run worktrees with branch, agent, verdict |
| `make transcript` | Printed the last run's transcript |
| `make prune` | Removed 13 worktrees and 7 branches; kept accepted, unmerged branches |

Real-agent path (`AGENT="<command>"`): covered by unit tests with a stand-in command. The
prompt arrives as the final argument and contains the task, spec, and `AGENTS.md` pointer;
reported turns above `max_turns` and a `timeout_s` overrun both give verdict `budget`.

## Lab 04: Verification gates

| Command | Result |
|---------|--------|
| `make gates` | 7 gates in order; `coverage` available, not enabled |
| `make gate` | Re-gated the last run: accepted |
| `make gate-all TASK=FEAT-102-T1` | FEAT-102-T1 gate-all: 2 accepted, 2 rejected (skeleton acceptance tests) |

## Lab 05: Factory pipeline

| Command | Result |
|---------|--------|
| `make ci` (main, before merge) | spec-lint pass, tests pass, acceptance regression skip (no done specs), gates skip (no commits ahead): ACCEPTED |
| `make pr-report RUN=ci` | PR comment markdown with the step table |
| `make merge RUN=<accepted FEAT-101 run>` | Merged, ledger `merged=true`, FEAT-101 status set to `done` |
| `make ci` (main, after merge) | acceptance regression pass (1 done spec): ACCEPTED |

`make ci RUN=<run_id>` (no checkout; learner stays on `main`): an accepted FEAT-102-T1 run
passed spec-lint, tests (`tests/unit, tests/factory` in the run's worktree), and all 7 gates:
ACCEPTED. A rejected run gave CI REJECTED with the same failing gate as `make gate`.

## After merge: replays still run (scratch clone)

Each replay patch records the commit it was made against (`forge-replay-base:` in its header).
When a patch no longer applies to `main`, the worker recreates the run's worktree from that
commit, logs it in the transcript, and stores it as `base` in the ledger. Acceptance and
holdout tests still come from the protected copies on `main`.

| Step | Result |
|------|--------|
| `make merge` FEAT-101 good, then `make demo` | FEAT-101: 1 accepted, 4 rejected |
| `make merge` FEAT-102-T1 good, then `make gate-all TASK=FEAT-102-T1` | FEAT-102-T1 gate-all: 2 accepted, 2 rejected; ledger `base` = `c0a20da06c` (recorded base) |
| `make holdout SPEC=FEAT-102 RUN=<run>` for every FEAT-102-T1 run | Escaped defect detected for 1 candidate |
| `make test` on that merged `main` | `44 passed` (no skips) |

## Lab 06: Measure and improve

| Command | Result |
|---------|--------|
| `make metrics` | `reports/metrics.md`: runs, acceptance rate, first-pass gate rate, median run and lead time, cost per accepted change, gate failures, per agent |
| `make failures` | `reports/failures.md`: one row per failed run with an empty Class column, grouped by gate, task, agent |
| `make holdout SPEC=FEAT-102` | Fails on main (feature not built) |
| `make holdout SPEC=FEAT-102 RUN=<run>` for every FEAT-102-T1 run | Escaped defect detected for 1 candidate (`ESCAPED DEFECT`); the others pass 6/6 |
| `make rerun TASK=FEAT-102-T1 AGENT=replay:good` | Accepted, compared with the previous run of the task |

## Completed FEAT-102 (scratch copy, not committed)

With the FEAT-102 criteria and acceptance tests completed in a scratch clone:
`make spec-lint SPEC=FEAT-102` OK; `make gate-all TASK=FEAT-102` gave 2 accepted and
3 rejected (FEAT-102-T1 and FEAT-102-T2 together); after `make merge` of both good runs the
spec became `done`, and `make ci` on main passed with
2 done specs.
