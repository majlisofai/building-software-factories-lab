# Building Software Factories: lab repository

This course builds a GitHub-native Agent Development Lifecycle (ADLC) software factory. A
requester's interview becomes a signed GitHub issue; GitHub Actions then runs specifications,
planning, review, build, tests, evidence, and pull-request creation. BMad agents do the stage work,
while deterministic gates, JUnit reports, ledgers, and screenshots provide the evidence.

```text
Requester ─▶ intent.md ─▶ GitHub issue (adlc::draft) ─▶ requester adds adlc::ready
                                                            │
pickup ─▶ specs ─▶ plan ─▶ review ─▶ build ─▶ test ─▶ evidence ─▶ pr
  │                                                                  │
  └── branch adlc/<issue>-<slug>, committed stage artefacts ─────────┘
                                                        human merges or closes
```

People decide at two points: the requester signs the issue intent, and an approver reviews the pull
request. Everything between those points is unattended and reports progress on the issue.

The product is the fictional Nimbus Mobile usage-rating service. `product/` remains dependency-free.

## Quick start: offline replay

Requirements: Python 3.11+, git 2.30+, and make.

```bash
make setup test smoke
export ADLC_OFFLINE=1
make intake
make intent-lint ticket tickets
make ready ISSUE=1
make stage STAGE=pickup
for stage in specs plan review build test; do make stage STAGE=$stage ISSUE=1; done
make setup-evidence
make stage STAGE=evidence ISSUE=1
make stage STAGE=pr ISSUE=1
```

Offline mode uses the GitHub API fake in `.adlc/offline/github.json`, commits to local issue
branches, and never pushes. Replay mode copies the immutable recording under `recordings/NIM-1/`
instead of calling a model.

## GitHub setup

Actions uses the automatically supplied `GITHUB_TOKEN`; permissions are declared per workflow and
limited to the resources each job needs. For local CLI commands that call GitHub, export:

```bash
export GITHUB_REPOSITORY=owner/repository
export GITHUB_TOKEN=<fine-grained-token>
# GITHUB_API_URL defaults to https://api.github.com
```
Stage pushes use the configured `origin` remote, so local online runs also need normal Git
credentials (for example `gh auth setup-git`). Tokens are never embedded in command-line URLs.


Run `make project-setup` with a repository-administration token. It creates the seven lifecycle
labels, protects `main`, requires one PR approval and `ADLC exact head`, disables force pushes, and
creates non-secret Actions variables. Add `OPENROUTER_API_KEY` separately under **Settings → Secrets
and variables → Actions → Secrets** for real agent runs. Never put it in an Actions variable.

The image workflow publishes `ghcr.io/<repository-owner>/adlc-ci:<commit-sha>`. Set `ADLC_IMAGE` to
the desired GHCR tag when using the prebuilt image. `make ci-image` builds it locally.

## Workflows

| Workflow | Trigger | Purpose |
|---|---|---|
| `pickup.yml` | schedule/manual | Reconcile PRs, take one ready issue, create its branch, explicitly dispatch stages |
| `stages.yml` | explicit dispatch | Serialize one issue and run `specs → plan → review → build → test → evidence → pr` |
| `exact-head.yml` | dispatch from `pr` | Check the exact PR head SHA and rerun all gates; required before merge |
| `close-out.yml` | PR closed | Mark the issue done/closed or rejected with the approver's reason |
| `factory-check.yml` | push/PR/manual | Run tests, Ruff, and workflow YAML parsing |
| `image.yml` | image inputs/manual | Build and publish the GHCR image |

GitHub does not recursively trigger workflows from ordinary `GITHUB_TOKEN` pushes. Stage commits
therefore start no duplicate runs. Pickup dispatches `stages.yml`, and the PR stage dispatches
`exact-head.yml`, through the Actions API.

`stages.yml` uses concurrency group `adlc-<issue>` with cancellation disabled. A failed stage
appends and commits its ledger record, comments on the issue, applies `adlc::blocked`, and stops the
stage loop. Artefacts and reports upload even on failure.

## Issue lifecycle

- `adlc::draft` — requester review pending;
- `adlc::ready` — signed and eligible for pickup;
- `adlc::in-progress` — stages running;
- `adlc::blocked` — intent lint or a stage failed;
- `adlc::in-review` — PR awaiting a person;
- `adlc::done` — PR merged and issue closed;
- `adlc::rejected` — PR closed without merge; the human reason is copied to the issue.

Scheduled pickup selects the oldest open ready issue. Manual pickup accepts one issue number and
does nothing if it is absent or not ready. A corrected rerun creates
`adlc/<issue>-<slug>-r2`, then later suffixes as needed.

All stage artefacts are committed under `adlc/<issue>/`: intent, specs, acceptance tests,
architecture, plans, review rounds, prompts/transcripts, build ledgers, gate reports, JUnit,
screenshots, evidence, code review, and the PR body. The PR links to committed screenshots, so no
provider-specific upload service is required.

## Stages and gates

| Stage | Main output | Failure behavior |
|---|---|---|
| pickup | issue branch and signed `intent.md` | malformed intent becomes blocked |
| specs | requirements, stories, acceptance tests | lint failure or blocking open question |
| plan | architecture and ready plans | missing or invalid plan |
| review | independent approve/revise report | revise after configured loop limit |
| build | one commit per story | blocked story or failed agent |
| test | gates, JUnit, summary | first failing gate stops the chain |
| evidence | Playwright screenshots | app or scenario page failure |
| pr | code review, PR, exact-head dispatch | provider or agent failure |

Gates run in `adlc.toml` order: protected paths, per-story diff size, no skipped/deleted tests,
secret scanning, Ruff, unit tests, frozen acceptance tests, and hidden holdout tests. The exact-head
workflow reruns them at the SHA immediately after the final stage commit.

## Agent runtime

Real mode runs Claude Code headlessly through OpenRouter with allow-listed tools and model settings
from `adlc.toml`. `ADLC_MODEL_<STAGE>` overrides one stage. The reviewer defaults to a different
model, and one escalation model may retry a blocked build.

Replay is the default without an OpenRouter key. It renders the same prompts, copies recorded
artefacts, and applies recorded build patches. The historical recording remains unchanged. Its
legacy path `mr/code-review.md` is immutable provenance; the live stage is named `pr`.

## Repository map

| Path | Purpose |
|---|---|
| `.github/workflows/` | Pickup, stages, exact-head, close-out, checks, and GHCR publishing |
| `factory/` | GitHub adapter/fake, CLI, stages, replay, gates, evidence, ledgers, metrics |
| `prompts/` | One prompt per agent call |
| `ci/Dockerfile` | Optional Actions/GHCR image |
| `adlc.toml` | Models, gates, protected paths, evidence, replay |
| `recordings/NIM-1/` | Immutable historical replay recording |
| `tests/factory/` | Provider and lifecycle tests against the GitHub fake |
| `tests/unit/` | Product and generator unit tests |
| `tests/acceptance/` | Acceptance tests frozen after specs |
| `tests/holdout/` | Tests hidden from build agents |

## Commands

```text
make setup test smoke status
make intake intent-lint ticket tickets
make ready ISSUE=<number>
make actions-lint project-setup
make trigger ISSUE=<number>
make runs [ISSUE=<number>]
make stage STAGE=pickup|specs|plan|review|build|test|evidence|pr ISSUE=<number>
make specs-lint ISSUE=<number>
make metrics failures
make ci-image
```

`make trigger` dispatches pickup for exactly one ready issue. `make runs` reads Actions status.
`make stage` invokes the same Python stage entry point as Actions for local debugging.

## Troubleshooting

| Symptom | Fix |
|---|---|
| Missing GitHub settings | Export `GITHUB_REPOSITORY` and `GITHUB_TOKEN`, or use `ADLC_OFFLINE=1` |
| Pickup does nothing | The open issue must have `adlc::ready` |
| Stage workflow is not dispatched | Ensure pickup has `actions: write` and workflows exist on the branch |
| Branch push is denied | Permit write tokens and retain `contents: write` on factory workflows |
| Exact-head check is missing | Rerun `pr` after confirming `actions: write` |
| Evidence lacks Chromium | Run `make setup-evidence`; Actions installs it automatically |
| Real agent lacks a key | Add `OPENROUTER_API_KEY` as an Actions secret |

## BMad, licences, and credit

BMad Method is installed under `_bmad/`, `.claude/skills/`, and `.agents/skills/`. Claude Code,
OpenRouter models, Playwright, and Python dependencies retain their respective licences. Review
model licences before using this factory outside the training environment.
