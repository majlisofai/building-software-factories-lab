# Building Software Factories: lab repository

A small, complete **software factory** around a product you can change safely: the usage-rating
service of Nimbus Mobile, a fictional mobile operator. A spec becomes tasks; a coding agent
works on each task headless in its own git worktree; gates prove the diff is correct and
safe; a ledger records every run; metrics show how the line performs.

**No services, no Docker.** Everything runs as Python and git on your laptop. The built-in
**replay agent** applies recorded agent patches, so every lab works offline without an API
key. A real coding agent is optional (see [Using a real agent](#using-a-real-agent)).

Requirements: Python 3.11+, git 2.30+, make. macOS, Linux, or Windows with WSL2.

## Quick start

```bash
git clone <this repository> building-software-factories-lab
cd building-software-factories-lab
make setup
make test
make demo
```

`make demo` runs task `FEAT-101-T1` with five recorded agent candidates and gates each one.
It prints a summary table and writes a gate report per run under `reports/`.

```bash
make            # list every target
make report     # gate report of the last run
make ledger     # every run so far
```

## Components

There are no ports or UIs; the factory is files and git. `make urls` prints these paths.

| Component | Where | Role |
|-----------|-------|------|
| Product | `rating/` | Rating service: plans, models, base rating, feature modules |
| Usage data | `data/usage/` (`make generate`) | 3 days of usage events for 500 subscribers, seed 42, with ground truth |
| Specs | `specs/FEAT-*.md` | Feature specs with Given/When/Then acceptance criteria |
| Tasks | `tasks/FEAT-*-T*.md` | Planned tasks, one agent run each (`make plan`) |
| Context pack | `AGENTS.md`, `docs/architecture.md` | Commands, conventions, do-nots, forbidden paths for agents |
| Factory CLI | `forge/` (`python -m forge`) | Worker, gates, reports, ledger, metrics; every make target calls it |
| Factory config | `forge.toml` | Agent command, budgets, gate order, diff limit, forbidden paths |
| Replay candidates | `replays/<task>/<candidate>.patch` | Recorded agent diffs for the replay agent |
| Protected tests | `tests/acceptance/` | Spec-derived tests; agents may not change them |
| Held-out tests | `tests/holdout/` | Cases agents never see (`make holdout`) |
| Worktrees | `.forge/worktrees/<run_id>/` | One git worktree per run, branch `forge/<run_id>` |
| Transcripts | `.forge/transcripts/<run_id>.log` | Agent output per run |
| Gate reports | `reports/<run_id>.md`, `.json` | Pass/fail per gate with evidence |
| Ledger | `.forge/runs.jsonl` | One record per run |
| Metrics | `reports/metrics.md`, `reports/failures.md` | Line metrics and failure taxonomy |
| CI | `.github/workflows/factory.yml` | Same gates on every pull request, report as PR comment |

## Flow

```text
specs/FEAT-102.md ──make plan──► tasks/FEAT-102-T1.md
        │                               │
   make spec-lint                   make run TASK=FEAT-102-T1
                                        │
                     .forge/worktrees/<run_id>  (branch forge/<run_id>)
                     agent gets: task + spec + "read AGENTS.md"
                                        │  transcript, commit
                                        ▼
   gates (forge.toml order, fail fast):
   policy-forbidden-paths → policy-diff-size → policy-no-skip → secrets → lint → unit → acceptance
                                        │
                     reports/<run_id>.md  +  .forge/runs.jsonl
                                        │
                  accepted? ──make merge──► main      make metrics / make failures
```

The `acceptance` gate always runs the **main repository's** copy of `tests/acceptance/`, so an
agent that edits its own copy of the tests gains nothing. `tests/holdout/` is removed from
each run's worktree, so agents cannot see the held-out cases.

Worktrees start from the last commit on `main`. **Commit** spec, task, and `AGENTS.md`
changes before you run an agent; `make run` warns about uncommitted changes.

## Environment targets

```bash
make setup      # create .venv and install pinned requirements
make up         # no services: generate data, check python/git/tools, print paths
make status     # branch, agent, data, runs, spec status
make urls       # report, ledger, metrics, transcript paths
make test       # unit tests (no network, no agent)
make smoke      # host checks from smoke-checks.txt
make generate   # data/usage/ for 500 subscribers, 3 days, seed 42
make down       # nothing to stop (no services)
make clean      # remove .forge/, reports/, data/usage/
```

## Per-lab targets

### Lab 01: Factory floor

```bash
make demo
make report RUN=<run_id>
make ledger
```

### Lab 02: Spec and context

```bash
make spec-lint SPEC=FEAT-102
make acceptance SPEC=FEAT-102
make plan SPEC=FEAT-102
make context-check
```

`specs/FEAT-102.md` and `tests/acceptance/test_feat_102.py` are skeletons: complete the
criteria and the tests. The acceptance tests fail on `main` until the feature exists.
A task can have its own acceptance file (`test_feat_102_t2.py` gates `FEAT-102-T2`); other
tasks are gated on the spec file.

### Lab 03: Agent workers

```bash
make run TASK=FEAT-102-T1 AGENT=replay:good
make run-parallel TASKS="FEAT-102-T1 FEAT-102-T2"
make worktrees
make transcript RUN=<run_id>
make prune
```

### Lab 04: Verification gates

```bash
make gates
make gate RUN=<run_id>
make gate-all TASK=FEAT-101
make gate-all TASK=FEAT-102-T1
```

### Lab 05: Factory pipeline

```bash
make ci
make ci RUN=<run_id>
make pr-report RUN=<run_id>
make merge RUN=<run_id>
```

`make ci RUN=<run_id>` runs the same checks on a run's branch exactly as CI would on its pull
request, without checking the branch out: specs, unit tests, and gates come from the run's
worktree, acceptance tests from the protected copy on `main`.

`make ci` lints every non-draft spec, runs the unit tests, re-runs the acceptance tests of
every spec with `Status: done`, and gates the current branch's diff against `main`.
After `make ci`, `make pr-report RUN=ci` prints its report as a PR comment. `make merge` merges
an accepted run and marks it `merged` in the ledger; when every task of a spec is merged, the
spec's status becomes `done`.

### Lab 06: Measure and improve

```bash
make metrics
make failures
make holdout SPEC=FEAT-102
make holdout SPEC=FEAT-102 RUN=<run_id>
make rerun TASK=FEAT-102-T1 AGENT=replay:good
```

## Using a real agent

Any CLI that runs headless and takes the prompt as its final argument works. Set it for one
run with `AGENT=...`, for the shell with `FORGE_AGENT`, or for the team in `forge.toml`
(`[agent] command`).

```bash
export FORGE_AGENT="claude -p --permission-mode acceptEdits"
make run TASK=FEAT-102-T1
```

```bash
make run TASK=FEAT-102-T1 AGENT="codex exec --full-auto"
make run TASK=FEAT-102-T1 AGENT="aider --yes --message"
```

The worker runs the command inside the run's worktree, kills it after `timeout_s`, writes
its output to `.forge/transcripts/<run_id>.log`, and commits whatever it changed on branch
`forge/<run_id>`. When the agent prints its turns or cost (for example
`claude -p --output-format json`), the worker records them and enforces `max_turns` and
`max_cost_usd`; a run over budget gets verdict `budget`. Agents need network access to their
model endpoint only.

Go back to the replay agent with:

```bash
unset FORGE_AGENT
```

## Troubleshooting

`make setup` says Python 3.11+ not found: install Python 3.11 or newer, or name it explicitly.

```bash
make setup PY_BOOT=/usr/local/bin/python3.12
```

`No virtual environment: run 'make setup' first`: the target needs `.venv`.

```bash
make setup
```

`tasks/FEAT-102-T1.md not found`: plan the spec's tasks, then commit them.

```bash
make plan SPEC=FEAT-102
git add tasks specs && git commit -m "Plan FEAT-102"
```

The agent does not see your latest spec or `AGENTS.md`: worktrees start from the last commit.

```bash
git status
git commit -am "Update spec and context pack"
```

A replay patch does not apply (`verdict error`, see the transcript): `main` has changed the
files the patch touches. Inspect, then start from a clean state.

```bash
make transcript
git stash
```

`fatal: '<path>' is already checked out` or stale worktrees: remove run worktrees.

```bash
make prune
git worktree prune
```

Start the factory records over (keeps your commits):

```bash
make clean
```

`make smoke` fails on "git worktree support": upgrade git to 2.30 or newer.

```bash
git --version
```
