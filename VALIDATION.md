# Validation

Run on 2026-11-26 (macOS 26 arm64, Python 3.11, git 2.50, GNU Make 3.81, Docker Desktop engine
29.9.3 with an 8.3 GB / 10 CPU VM, Claude Code 2.1.311 on the host).

**Recording provenance.** The replay recording `recordings/NIM-1/` is a **hand-made placeholder**
for every stage (`provenance = "placeholder"` in its manifest). Real agent output exists for intake
and specs only, in `recordings/NIM-1-real/` (not used by replay). See "Real agent runs" below.

## Unit tests (no network, no agent)

| Command | Result |
|---|---|
| `make test` | 44 passed: product skeleton and generator (`tests/unit`), factory with the fake GitLab API (`tests/factory`: lint, REST client, project setup, agent runtime with a stand-in `claude`, metrics, the whole replay pipeline, revise-loop failure, blocked intent at pickup, candidates) |
| `ruff check factory product generator tests` | clean |

Replay build candidates for story 1.1 (outcomes checked by hashed expectations in
`tests/factory/test_candidates.py`): 8 candidates, 1 passes every gate, 6 fail a gate in the test job,
1 ends `blocked` in the build job.

## Offline (fake GitLab, `ADLC_OFFLINE=1`, replay)

In a scratch clone: `intake --recorded`, `intent-lint`, `ticket`, `tickets`, `pickup`, then
`stage specs`, `plan`, `review`, `build`, `test` for issue #1: all passed; 5 stories built, 8 gates
passed (unit 30, acceptance 10, holdout 7 at that time). Evidence and mr are covered by the unit
test with a stand-in for Playwright, and ran for real on GitLab (below).

## Local GitLab (GitLab CE 19.6.2-ce.0, runner v19.6.1, docker executor, image adlc-ci:local)

| Step | Result |
|---|---|
| `ci/build-image.sh` | built (Python 3.12, Node 22, uv 0.13.10, Claude Code 2.1.332, Playwright 1.65.2 + Chromium); needed `libatomic1` for Playwright's driver |
| `local-gitlab/up.sh` | ready after ~2.5 min; GitLab at ~2.5 GB RAM idle |
| first boot | the default root password was rejected by GitLab (common words), so no root user existed; fixed the default in `compose.yml`, root seeded with `gitlab-rake db:seed_fu` |
| `token.sh`, `register-runner.sh`, `project.sh` | token, instance runner (network `local-gitlab_default`), project `root/nimbus-factory` with the lab-06-done pipeline |
| `python -m factory project-setup --ci-gitlab-url http://gitlab:8929` | 6 labels; `main` push/merge Maintainers, `adlc/*` push/merge Developers, no force push; Developer project access token `adlc-factory` as `ADLC_GITLAB_TOKEN` (masked, protected); `OPENROUTER_API_KEY` masked, protected; schedule |
| `ci-lint` | valid |
| `ticket` + `trigger ISSUE=…` (replay) | pickup → branch pipeline: specs, plan, review, build, test, evidence, mr all **success**; issue comments for every stage; labels ready → in-progress → in-review |
| MR | description with artefact links, test summary, gate table, screenshots (uploads API); code review as MR comment; `mr-check` pipeline on the MR head: MR test report 57 tests, 57 passed |
| merge by the factory token (Developer) | refused by GitLab (HTTP 401) |
| merge by a person (root) | merged; `close-out` on main labelled the issue `adlc::done` and closed it |
| close MR with a comment, then pickup | issue labelled `adlc::rejected`, the comment recorded as the reason |
| replay after a merged run | builds already on main count as applied; pipeline success |
| real stage on a protected `adlc/*` branch (`ADLC_AGENT_REVIEW=claude`) | the review job saw the protected key and ran `bmad-review` on `deepseek/deepseek-v4.1-flash` (431 s): verdict `revise`, 10 findings tied to R ids; the re-plan then failed because the placeholder recording has no BMad ticket tree (expected for a placeholder) |

Bugs found and fixed during this validation: a regex lost in an edit (specs job crashed), checkout
over downloaded artifacts, skipped MR pipelines hiding the test report, `--allowedTools` swallowing
the prompt, uv creating `uv.lock`/`.venv` in the repo.

## Real agent runs (OpenRouter, open-weight models)

| Stage | Model | Result |
|---|---|---|
| intake (Mary, `claude -p --resume`, 9 questions) | `z-ai/glm-5.3` | `intent.md` written; intent-lint found 2 problems, fixed by the requester |
| specs (John then Sofia, headless) | `z-ai/glm-5.3` | `specs.md`: 15 requirements, 6 stories, 5 evidence scenarios, specs lint clean on its own text; one evidence path carries a mistyped subscriber token (real output, kept) |
| specs: acceptance tests (factory prompt) | `z-ai/glm-5.3` | still running when the run stopped; not recorded |
| plan, review (local), build, code review | — | not run |
| review on GitLab (see above) | `deepseek/deepseek-v4.1-flash` | ran, verdict revise |

Spend on the OpenRouter key: **$2.48** at the last check (cap $20). Claude Code's own cost report is
not used (it prices these models as Claude).

## Not validated

- A real run of plan, review with a revise round, build, and code review, and therefore real build
  recordings and a recorded revise loop (replay supports `review/review-<n>.md` and
  `review/plans-<n>/`, but the placeholder recording approves on the first round).
- The interactive intake (`make intake` with a key) in a terminal: the real interview was driven
  turn by turn with `claude -p --resume`.
- The schedule firing on its own (pipelines were started with `make trigger`).
- `make bmad-install` from scratch on another machine (ran once here, at commit e435a22).
