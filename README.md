# Building Software Factories: lab repository

In this course you build, step by step, a **software factory on GitLab CI** that runs the Agent
Development Lifecycle (ADLC). A requester's idea becomes an `intent.md` in an interview, the intent
becomes a GitLab issue, and a pipeline takes the issue from specs to a merge request that a person
approves. BMad agents (https://docs.bmad-method.org/) do each stage's work; the factory's gates,
tests, and screenshots prove it.

```text
Requester ──interview──▶ intent.md ──▶ GitLab issue (adlc::draft) ──requester adds adlc::ready──▶ signed
                                         │ picked up by the pipeline
   ┌─────────────────────────────────────┘
   ▼  GitLab CI pipeline on branch adlc/<iid>-<slug>
 pickup ─▶ specs ─▶ plan ─▶ review ─▶ build ─▶ test ─▶ evidence ─▶ mr ─▶ human approver merges or closes
```

People decide at exactly two points: the **requester** approves `intent.md` (`make ticket` opens the
issue as `adlc::draft`; the requester reads it on GitLab and signs by adding the label `adlc::ready`)
and the **approver** decides on the **merge request**. Everything in between runs unattended in CI
and reports progress as comments on the issue.

The product is the Nimbus Mobile **usage-rating service** (a fictional operator), built greenfield:
`product/` starts empty except a small web skeleton that the agents fill.

> **Recording: part real, part placeholder.** `recordings/NIM-1/` holds real agent output
> (`z-ai/glm-5.3` on OpenRouter; the intake on a laptop, the rest in GitLab CI) for intake, specs, acceptance tests, architecture,
> and the plans of stories 1.1–2.2. Plans 3.1–3.2, the plan review, the build, and the code review
> are **hand-written placeholders**: the real run stopped at plan 3.1 because the model credit ran out.
> `manifest.toml` gives the provenance per stage and file, and the merge request description says it.

## Quick start (no GitLab, no key)

Requirements: Python 3.11+, git 2.30+, make. macOS, Linux, or Windows with WSL2.

```bash
git clone <this repository> building-software-factories-lab
cd building-software-factories-lab
make setup test smoke
make status
```

Run the whole line on your laptop against the factory's built-in fake GitLab (offline mode), with
the recorded run (replay mode):

```bash
export ADLC_OFFLINE=1
make intake                       # Mary's recorded questions; your answers go to intake/interview.md
make intent-lint ticket tickets   # issue #1 with label adlc::draft (in the fake GitLab)
make ready ISSUE=1                # the requester signs: adlc::draft -> adlc::ready
make stage STAGE=pickup           # branch adlc/1-..., intent copied from the issue
for s in specs plan review build test; do make stage STAGE=$s ISSUE=1; done
make setup-evidence               # once: Playwright + Chromium for screenshots
make stage STAGE=evidence ISSUE=1
make stage STAGE=mr ISSUE=1
```

Offline mode keeps the fake GitLab's state in `.adlc/offline/gitlab.json` and commits to your local
branch without pushing. On the class GitLab, the same stages run as CI jobs.

## Repository map

| Path | What |
|---|---|
| `briefs/nimbus-rating.md` | The requester's brief: where the intake interview starts |
| `product/` | The product: empty package + web skeleton (`product/web.py`, wsgiref) |
| `generator/` | Usage events for 500 subscribers, seed 42, with anomalies and ground truth |
| `factory/` | Python library + CLI (`python -m factory`): GitLab API client, pickup, stage runner, artefact lint, gates, evidence, MR builder, ledger, replay, metrics |
| `prompts/` | One prompt per agent call; read and tune them |
| `.gitlab-ci.yml` | The pipeline; **starts minimal**, each lab adds jobs |
| `ci/templates/adlc.yml` | Job templates (`.adlc`, `.adlc-stage`) the jobs extend |
| `ci/Dockerfile` | CI image: Python 3.12, uv, Node 22, Claude Code, Playwright Chromium |
| `local-gitlab/` | Optional GitLab CE + runner in Docker, for practice and validation |
| `adlc.toml` | Factory configuration: models, gates, protected paths, evidence pages, replay |
| `recordings/NIM-1/` | Replay recording (real up to plan 2.2, then placeholders; see above) |
| `tests/unit/` | Product and generator unit tests (the `unit` gate runs these) |
| `tests/factory/` | The factory's own tests: fake GitLab API, no network, no agent |
| `tests/acceptance/` | Written by the specs job, then frozen (protected) |
| `tests/holdout/` | Held-out tests, hidden from agents during the build |
| `.claude/skills/`, `.agents/skills/`, `_bmad/` | BMad installed and set up (committed) |
| `AGENTS.md`, `CLAUDE.md` | Context pack for coding agents |

## Stages

All artefacts for issue `<iid>` are committed to its branch under `adlc/<iid>/` and linked from the
issue comments and the merge request.

| Job | Agent (BMad skill) | Input | Output | Fails when |
|---|---|---|---|---|
| (local) intake | Mary, `bmad-agent-analyst`, interactive | brief, requester answers | `intake/intent.md`, `intake/interview.md` | — |
| pickup | factory | issues labelled `adlc::ready` | branch `adlc/<iid>-<slug>`, `adlc/<iid>/intent.md` from the issue body, label `adlc::in-progress`, issue comment, stage pipeline | no ready issue: exits 0, no-op |
| specs | John, `bmad-agent-pm` (PRD), then Sofia, `bmad-agent-po` (requirements, slicing into stories a person can verify end to end); then acceptance tests (a factory prompt, not a BMad skill) | `intent.md` | `specs.md` (requirements `R1…` with sources, constraints, done when, boundaries, stories `1.1…` with covers/verify/after/unknown, evidence scenarios, notes), `tests/acceptance/test_story_*.py`; open questions and assumptions posted on the issue | specs lint fails after one fix round (`[specs] lint_fix_rounds`: the draft is kept as `specs-draft-1.md` and Sofia gets the lint report, `prompts/specs-fix.md`): a requirement without id or source, a done-when check without a concrete value, a story covering no requirement, an evidence scenario naming a subscriber that is not in the seed-42 sample data, a missing acceptance test, an open question that blocks a story (no fix round: the requester answers it) |
| plan | Winston, `bmad-agent-architect`; then Amelia's `bmad-build-auto` "Halt after planning." per story | `specs.md`, acceptance tests | `architecture.md`, `plans/<story>.md`, `plan.md` index | a plan is not `ready-for-dev` |
| review | fresh reviewer: `bmad-review` (adversarial and edge case lenses) on a different model (a warning on the issue and in the ledger when `ADLC_MODEL_REVIEW` resolves to the plan's model) | specs, architecture, plans | `review.md`: verdict `approve` / `revise`, findings tied to R ids; each round kept as `reviews/review-<n>.md` | verdict `revise` after `max_revise_loops` plan re-runs |
| build | `bmad-build-auto` resumed per story (escalation model on one retry) | approved plans | one commit per story (`ADLC-Story:` trailer) | a story ends `blocked` (reason posted on the issue) |
| test | factory | branch | JUnit XML (unit, acceptance, holdout, gates) for the MR test widget, `gates.md`, `test.md` | any gate fails |
| evidence | factory | running web view | one Playwright screenshot per evidence scenario from `specs.md` (falls back to the `adlc.toml` pages), `evidence.md` listing file, scenario, requirement ids, what to look for | the app does not start or a scenario page fails |
| mr | factory + `bmad-code-review` (thorough, findings only) | everything above | merge request with links, test summary, gate table, screenshots with their captions; code review as an MR comment; label `adlc::in-review`; a check pipeline (`mr-check`) on the MR head so the MR test widget shows the JUnit results | — |

Seven labels (created by `make project-setup`, `make ticket`, or the first pickup): `adlc::draft` (the
issue is open for the requester to read; pickup ignores it), `adlc::ready` (requester signed the
intent), `adlc::in-progress` (a pipeline works on it), `adlc::blocked` (a stage failed or the intent
does not lint; the reason is the last comment), `adlc::in-review` (MR waiting for the approver),
`adlc::done` (merged), `adlc::rejected` (MR closed without merge). The requester signs by adding
`adlc::ready` in the GitLab UI or with `make ready ISSUE=<iid>`, which also removes the other
`adlc::` labels (GitLab makes scoped labels exclusive only on Premium; on CE the factory swaps them).
After the approver acts, `close-out` (on the default branch) and every `pickup` reconcile labels: a
merged MR closes the issue with `adlc::done`; a closed MR gets `adlc::rejected` and the approver's
last comment on the MR is recorded on the issue as the reason. To re-run a blocked issue, fix its
description and label it `adlc::ready` again (`make ready ISSUE=<iid>`); the re-run works on a new
branch `adlc/<iid>-<slug>-r2`, and `make metrics failures` read the ledgers of every run branch.

### Gates (test job, in `adlc.toml` order, fail fast)

`policy-forbidden-paths` (protected paths vs the default branch; acceptance tests vs the specs
commit) → `policy-diff-size` (per story, `max_diff_lines`, `adlc/**` and `_bmad-output/**` not
counted) → `policy-no-skip` → `secrets` → `lint` (ruff on changed files) → `unit` →
`acceptance` (the copy frozen at the specs commit, run outside the working tree) → `holdout` (from
the default branch; removed from the working tree while the build agent runs).

## How pickup works

- **Schedule (default):** `make schedule` creates a pipeline schedule (every 10 minutes) on the
  default branch. Its `pickup` job reconciles labels, then takes the **oldest open issue labelled
  `adlc::ready`**. No ready issue: the job prints "nothing to do" and exits 0.
- **Now, for one issue:** `make trigger ISSUE=<iid>` starts a pipeline on the default branch with
  `ADLC_ISSUE_IID=<iid>`; pickup takes exactly that issue if it is labelled `adlc::ready`. "Run
  pipeline" in the GitLab UI with the same variable does the same.
- **What it does:** lints the issue description as `intent.md` (failure: label `adlc::blocked` and a
  comment listing the problems), creates branch `adlc/<iid>-<slug>`, commits
  `adlc/<iid>/intent.md`, pushes with `-o ci.skip`, swaps the label to `adlc::in-progress`,
  comments, and **starts a new pipeline on the issue branch through the API** with
  `ADLC_ISSUE_IID=<iid>`. That pipeline runs the stage jobs (`workflow:rules` let `adlc/*` branches
  run only for `api`/`web`/`trigger` pipelines, so the factory's own pushes start nothing).
- **One pipeline per issue:** stage jobs use `resource_group: adlc-$ADLC_ISSUE_IID`.
- **Each stage job** first runs `python -m factory checkout` (the branch's latest commit, since the
  job before pushed to it), then `python -m factory stage <name>`.

## Agent runtime

- **Claude Code headless** (`claude -p --output-format stream-json --permission-mode acceptEdits`,
  allow-listed tools from `adlc.toml`, `--max-turns`), with the BMad skills committed in
  `.claude/skills/`. The prompt is `prompts/<name>.md` with `{{iid}}`, `{{dir}}`, ... filled in; the
  rendered prompt and the transcript are committed under `adlc/<iid>/prompts/` and `transcripts/`.
- **Models: open-weight only, through OpenRouter** (OpenRouter's Claude Code setup:
  `ANTHROPIC_BASE_URL=https://openrouter.ai/api`, `ANTHROPIC_AUTH_TOKEN=$OPENROUTER_API_KEY`,
  `ANTHROPIC_API_KEY=""`). The factory sets every Claude Code model slot (`ANTHROPIC_MODEL`,
  `ANTHROPIC_DEFAULT_OPUS_MODEL`, `ANTHROPIC_DEFAULT_SONNET_MODEL`, `ANTHROPIC_DEFAULT_HAIKU_MODEL`,
  `CLAUDE_CODE_SUBAGENT_MODEL`) so no background call goes to Claude.

  | Setting | Default | Used for |
  |---|---|---|
  | `ADLC_MODEL` | `z-ai/glm-5.3` | every stage and slot unless overridden |
  | `ADLC_MODEL_FAST` | `deepseek/deepseek-v4.1-flash` | the Haiku slot (background, small tasks) |
  | `ADLC_MODEL_ESCALATE` | `moonshotai/kimi-k3.1-pro` | one build retry after `blocked` / failed verification. Kimi's licence allows internal use: check it before other use |
  | `ADLC_MODEL_REVIEW` | `deepseek/deepseek-v4.1-flash` | the plan reviewer, a different model from plan |
  | `ADLC_MODEL_SPECS`, `_PLAN`, `_BUILD` | (default) | per-stage overrides |

  Model ids were checked on OpenRouter's model list on 2026-11-26.
- **Cost:** Claude Code prices every model as Claude, so its own cost summary is wrong here. The
  factory reads the OpenRouter key's usage (`/api/v1/key`) before and after each agent call and
  writes the difference to the ledger (`adlc/<iid>/ledger.jsonl`). Concurrent jobs on one key blur it.
- **Replay** (`ADLC_AGENT=replay`, the default when `OPENROUTER_API_KEY` is not set): every agent
  stage writes the recorded artefacts of `recordings/NIM-1/` instead of calling an agent (it still
  renders the prompt, so you see what a real run would send). Build replay applies recorded patches:
  `good` by default; set `ADLC_REPLAY_CANDIDATE=cand-1` … `cand-7` to build story 1.1
  (`ADLC_REPLAY_STORY`) from another recorded candidate, then read what the test job says.
- **Permissions:** allow-listed tools only, no production secrets in CI, and the test job's gates
  enforce the protected paths.

### Project setup: labels, protected branches, human merge

`make project-setup` (maintainer token in `ADLC_GITLAB_TOKEN`/`ADLC_PROJECT`, or `.adlc/local-gitlab.env`):

- creates the seven `adlc::` labels;
- protects the default branch (push and merge: **Maintainers**, no force push) and the wildcard
  **`adlc/*`** (push and merge: Developers, no force push). GitLab gives protected variables only to
  pipelines on protected branches; the stage jobs run on `adlc/<iid>-<slug>`, so without this
  protection they would not see `OPENROUTER_API_KEY` or `ADLC_GITLAB_TOKEN`;
- creates the factory's project access token `adlc-factory` with the **Developer** role (`api`,
  `write_repository`) and stores it as `ADLC_GITLAB_TOKEN` (masked, protected). On GitLab Free/CE a
  bot cannot be kept from approving, but a Developer cannot merge into a branch where only
  Maintainers may merge: **only a person merges** (`--reuse-token` uses your own token instead);
- sets `ADLC_AGENT`, `ADLC_IMAGE` (from `ADLC_IMAGE` in your shell, else `[ci] image` in
  `adlc.toml`), `ADLC_GITLAB_URL` (`CI_GITLAB_URL=...`), any `ADLC_MODEL*` in your shell, and
  `OPENROUTER_API_KEY` (masked, protected) when it is set in your shell. Variables that already exist
  in the project are kept (the class's image, models, and token stay); `FORCE=1` overwrites them;
- creates the pickup schedule.

### CI/CD variables (project settings)

| Variable | Value |
|---|---|
| `ADLC_GITLAB_TOKEN` | the factory's Developer project access token (`api` + `write_repository`); masked, protected |
| `ADLC_GITLAB_URL` | GitLab URL as jobs reach it (local GitLab: `http://gitlab:8929`); default `CI_SERVER_URL` |
| `ADLC_IMAGE` | the CI image built from `ci/Dockerfile` (class registry; local: `adlc-ci:local`) |
| `ADLC_AGENT` | `replay` or `claude`; `ADLC_AGENT_<STAGE>` (e.g. `ADLC_AGENT_REVIEW=claude`) for one stage |
| `OPENROUTER_API_KEY` | masked, protected; only for real agent runs |
| `ADLC_MODEL`, `ADLC_MODEL_<STAGE>` | model overrides |
| `ADLC_MAX_TURNS`, `ADLC_TIMEOUT_S` | budgets per agent call (defaults 150 turns, 3600 s) |
| `ADLC_REPLAY_CANDIDATE`, `ADLC_REPLAY_STORY` | replay: build a story from another recorded candidate |

Real agent runs also need network access from the job to OpenRouter and to PyPI (BMad's scripts run
with `uv run`, which fetches their small dependencies). The factory pushes its commits with
`-o ci.skip`; GitLab lists those pushes as skipped pipelines.

## Labs

Each lab adds and explains its CI job; you run it on the class GitLab and read the result on the
issue, the branch, and the merge request. Fell behind? Check out the next start tag: it holds
`.gitlab-ci.yml` as the previous lab ends (`git checkout lab-04-start -- .gitlab-ci.yml`).

| Lab | Milestone | Commands | Jobs in `.gitlab-ci.yml` at the lab's start tag |
|---|---|---|---|
| 01 Intent to ticket | interview → `intent.md` → GitLab issue (draft), requester signs | `make intake intent-lint ticket tickets ready ISSUE=1` | `factory-check` (tag `lab-01-start`, = main) |
| 02 Pipeline pickup | runner, variables, schedule, pickup job, branch, issue comments | `make project-setup ci-lint schedule`, `make ready ISSUE=1`, `make trigger ISSUE=1 pipeline` | `factory-check` (tag `lab-02-start`) |
| 03 Specs stage | specs job, specs lint (with one fix round), acceptance tests on the branch | `make pipeline ISSUE=1`, `make specs-lint ISSUE=1`, `make stage STAGE=specs ISSUE=1` | + workflow rules, `pickup` (tag `lab-03-start`) |
| 04 Plan and review | plan job (architecture + plans), review job with revise loop | `make stage STAGE=plan ISSUE=1`, `STAGE=review` | + `specs` (tag `lab-04-start`) |
| 05 Build, test, evidence | build job, test job with gates + JUnit, evidence job with screenshots | `make stage STAGE=build ISSUE=1`, `test`, `evidence`; `ADLC_REPLAY_CANDIDATE=cand-N` | + `plan`, `review` (tag `lab-05-start`) |
| 06 MR and approval | mr job, approve/reject, metrics, failure classes; brownfield next | `make stage STAGE=mr ISSUE=1`, `make metrics failures` | + `build`, `test`, `evidence` (tag `lab-06-start`); complete pipeline with `mr`, `mr-check`, `close-out`: tag `lab-06-done` |

All prompts are in `prompts/` from the start, for you to read and tune.

## Make targets

```text
Environment     help setup setup-evidence test smoke clean status bmad-install generate serve
Local GitLab    gitlab-up gitlab-down gitlab-token runner-register ci-image gitlab-project project-setup
Lab 01          intake intent-lint ticket ready ISSUE= tickets
Lab 02          project-setup ci-lint schedule ready ISSUE= trigger ISSUE= pipeline [ISSUE=]
Lab 03          specs-lint ISSUE=
Labs 03-06      stage STAGE=pickup|specs|plan|review|build|test|evidence|mr ISSUE=<iid>
Lab 06          metrics failures
```

`make stage` runs the same code a CI job runs, for debugging. Without `ADLC_OFFLINE=1` it talks to
the GitLab in `ADLC_GITLAB_URL` / `ADLC_GITLAB_TOKEN` / `ADLC_PROJECT` (or `.adlc/local-gitlab.env`)
and pushes to the issue branch.

## Local GitLab (optional)

`local-gitlab/` runs GitLab CE `19.6.2-ce.0` and GitLab Runner `v19.6.1` (docker executor) in
Docker. **RAM:** GitLab needs about 4 GB once booted; give Docker Desktop at least 8 GB (validated
with a Docker Desktop VM of 8.3 GB and 10 CPUs: GitLab used about 2.5 GB idle and 3–4 GB while jobs
ran). `compose.yml` trims GitLab for laptops: Puma single mode (`worker_processes 0`), Sidekiq
concurrency 5, and Prometheus monitoring, the container registry, KAS, and usage ping off. First
boot takes 3–10 minutes.

```bash
make ci-image          # build adlc-ci:local from ci/Dockerfile
make gitlab-up         # http://localhost:8929, user root, password $GITLAB_ROOT_PASSWORD (default in compose.yml)
make gitlab-token      # .adlc/local-gitlab.env with ADLC_GITLAB_URL and ADLC_GITLAB_TOKEN
make runner-register   # instance runner, docker executor, network local-gitlab_default
git checkout lab-06-done && make gitlab-project && git checkout main
                       # project root/nimbus-factory with the complete pipeline, then make project-setup
make intake ticket && make ready ISSUE=1 && make trigger ISSUE=1 && make pipeline ISSUE=1
make gitlab-down
```

GitLab rejects a root password with common words in it (it refused one containing "GitLab"), and then
creates no root user at all: keep `GITLAB_ROOT_PASSWORD` long and unusual.

Jobs reach GitLab as `http://gitlab:8929` (the compose network); your browser uses
`http://localhost:8929`.

## Recordings

`recordings/NIM-1/` holds one recorded run of scenario NIM-1. Its `manifest.toml` lists, per stage,
the provenance, the files, and for real stages the model, CI job, duration, turns, and cost.

| Part | Provenance |
|---|---|
| `intake/`: Mary's 9 questions and the requester's answers, her draft `intent-draft.md`, the reviewed `intent.md` | real (`z-ai/glm-5.3`, `claude -p --resume`) |
| `specs/specs.md`, `specs/files/_bmad-output/` (John's PRD, Sofia's initiative and ticket tree), `specs/files/tests/acceptance/` | real (specs job in GitLab CI, 27 min, $1.07) |
| `plan/architecture.md`, `plan/plans/1.1.md` … `2.2.md` | real (plan job in GitLab CI, 29 min, $1.71, stopped at 3.1) |
| `plan/plans/3.1.md`, `3.2.md`, `review/` (round 1 `revise`, re-planned `plans-1/`, round 2 `approve`), `build/` (`good` per story, `cand-1` … `cand-7` for story 1.1), `mr/code-review.md` | hand-written placeholder |
| `real/ledger.jsonl` | the real run's ledger (pickup, specs, the failed plan job) |

The placeholder build is a hand-written product that implements the real `architecture.md` and passes
the real acceptance tests and the holdout tests. Every placeholder file says so in its first line or
patch header. To record a complete real run: set `OPENROUTER_API_KEY` and `ADLC_AGENT=claude`, run
the pipeline for an issue made from `recordings/NIM-1/intake/intent.md`, copy the issue branch's
`adlc/<iid>/` artefacts, the acceptance tests and `_bmad-output/`, and each story's build diff
(ledger `base..head`, without `adlc/` and `_bmad-output/`, header `adlc-replay-status: built`) into
the recording, and update the manifest.

## Troubleshooting

| Symptom | Fix |
|---|---|
| `prompts/<x>.md not found` | You are on an old checkout; `git checkout main -- prompts/` |
| `set ADLC_GITLAB_URL, ADLC_GITLAB_TOKEN and ADLC_PROJECT` | Export them, run `make gitlab-token`, or use `ADLC_OFFLINE=1` |
| Pickup says "nothing to do" | The issue needs label `adlc::ready` (`make ticket` opens it as `adlc::draft`: `make ready ISSUE=<iid>`); a blocked intent is labelled `adlc::blocked` with the lint problems in a comment |
| Stage jobs do not start after pickup | `ADLC_GITLAB_TOKEN` needs `api` scope (pickup starts the branch pipeline through the API) |
| `git push ... does not support push options` | The remote must accept `-o ci.skip` (GitLab does; a bare test repo needs `receive.advertisePushOptions`) |
| Evidence: `playwright is not installed` | `make setup-evidence` (the CI image has it) |
| Evidence: app does not start | `reports/app.log`; run `make serve` and open http://127.0.0.1:8000/ |
| Jobs fail with `localhost:8929` connection refused | Set `ADLC_GITLAB_URL=http://gitlab:8929` as a CI/CD variable (local GitLab) |
| `make bmad-install` fails | Needs network, Node.js (`npx`) and `uv`; the committed install works without it |

## BMad version, licence, and credit

The agents and skills are the **BMad Method** by BMad Code, LLC, MIT licensed
(`licenses/BMAD-METHOD-LICENSE.txt`, trademark guidelines in `licenses/BMAD-METHOD-TRADEMARK.md`).
**BMad is a trademark of BMad Code, LLC**; this course credits it and does not brand its own files as
BMad.

- Pinned to BMAD-METHOD main at commit `e435a22574fe55722841086e5566420178b98df3` (modules
  core-tools and method, version 6.13.0-next). The latest release tag, v6.12.4, predates the
  `skills/<module>/` layout, Sofia (`bmad-agent-po`) and the ticket tree this factory uses.
- Installed by `make bmad-install` (`scripts/bmad-install.sh`):
  `npx skills add bmad-code-org/BMAD-METHOD/skills/core-tools#<sha> --skill '*' --agent claude-code --agent codex --copy --yes`,
  the same for `skills/method`, then BMad setup run non-interactively with
  `uv run .claude/skills/bmad/scripts/setup.py --project-root . --skill .claude/skills/bmad --root .claude/skills --root .agents/skills`.
  The result (`.claude/skills/`, `.agents/skills/`, `_bmad/`, `skills-lock.json`) is committed.
- BMad pages this factory follows: [Install BMad](https://docs.bmad-method.org/start/install-bmad/),
  [Skills and Agents](https://docs.bmad-method.org/reference/skills-and-agents/),
  [Autonomous Development Loops](https://docs.bmad-method.org/build/autonomous-development-loops/),
  [The Ticket Tree](https://docs.bmad-method.org/reference/ticket-tree/),
  [Write and Slice the Initiative](https://docs.bmad-method.org/plan/write-and-slice-the-initiative/).
