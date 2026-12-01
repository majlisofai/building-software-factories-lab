---
title: 'Migrate the ADLC software factory to GitHub Actions'
type: feature
ticket: ''
created: '2026-12-01'
status: built
baseline_revision: 'f37288d08883ecdc52e156650a41de8a3483d260'
route: full
route_source: auto
risk: high
review: quick
review_source: pinned
lenses_ran: [quick]
review_loop_iteration: 0
context: []
---

<frozen-after-approval reason="human-owned intent — do not modify unless human renegotiates">

## Intent

**Problem:** The ADLC factory is coupled to GitLab CI, GitLab Issues/MRs, and a local GitLab appliance, so it cannot run as a GitHub-native software factory.

**Approach:** Create branch `adlc-github`, replace the forge boundary with GitHub Issues/Pull Requests/Actions, execute the complete agent stage chain in GitHub Actions, and delete the operational GitLab path while preserving replay, gates, evidence, ledgers, and product behavior.

## Boundaries & Constraints

**Always:** Use GitHub-hosted Actions with least-privilege permissions; retain the existing Claude Code/OpenRouter and replay agent modes; serialize each issue; commit stage artifacts to `adlc/<issue>-<slug>`; run a final check on the exact PR head; preserve historical recordings unchanged; keep `product/` dependency-free.

**Never:** Depend on GitLab services or compatibility shims; expose secrets to PR code; rely on ordinary `GITHUB_TOKEN` pushes to trigger workflows; rewrite historical GitLab provenance; modify Nimbus product behavior.

## I/O & Edge-Case Matrix

| Scenario | Input / State | Expected Output / Behavior | Error Handling |
|----------|--------------|---------------------------|----------------|
| Ready issue | Scheduled/manual pickup finds `adlc::ready` | Branch is created and `specs → plan → review → build → test → evidence → pr` runs once | Failed stage records ledger/comment, labels issue blocked, and stops dependents |
| Explicit issue | Manual dispatch with issue number | Only that ready issue is picked up | Non-ready/missing issue exits without branch or duplicate run |
| PR completion | PR merged or closed | Issue becomes done/closed or rejected with reason | Missing/open PR leaves issue unchanged |
| Agent push | Stage commits to `adlc/*` | No duplicate workflow starts | Explicit workflow dispatch advances/checks the factory |

</frozen-after-approval>

## Code Map

- `.gitlab-ci.yml`, `ci/templates/adlc.yml`, `local-gitlab/**` -- obsolete GitLab orchestration and appliance; remove.
- `.github/workflows/**` -- add pickup, sequential stage, exact-head check, close-out, factory check, and GHCR image workflows.
- `factory/gitlab.py`, `factory/fakegitlab.py` -- replace with GitHub REST client and matching offline fake.
- `factory/{__main__,config,stages,repo,metrics,gates}.py` -- migrate provider data, Actions context, PR lifecycle, dispatch, push, reports, and secret checks.
- `tests/factory/{conftest,test_gitlab_client,test_pipeline}.py` -- migrate the provider contract and lifecycle assertions; keep other replay/gate tests stable.
- `Makefile`, `adlc.toml`, `prompts/**`, `README.md`, `ci/**` -- expose GitHub commands/configuration and remove GitLab terminology/runtime assumptions.

## Tasks & Acceptance

**Execution:**
- [x] Create `adlc-github`; add `.github/workflows/**` with explicit dispatch inputs, issue concurrency, artifact uploads, final-head checks, close-out events, and scoped permissions.
- [x] Replace `factory/gitlab.py` and `factory/fakegitlab.py` with normalized GitHub adapters covering labels, issues/comments, PRs/comments, branches/files, workflow dispatch/runs, repository variables, and protection setup.
- [x] Update `factory/__main__.py`, `config.py`, `stages.py`, `repo.py`, `metrics.py`, and `gates.py` for GitHub environment fields, PR semantics, Actions run links/IDs, branch pushes, evidence links, and reconciliation.
- [x] Migrate provider fixtures/tests and lifecycle assertions without changing replay, lint, gate, agent, generator, or product contracts.
- [x] Replace GitLab Make/config/prompt/README/image guidance; remove `.gitlab-ci.yml`, `ci/templates/adlc.yml`, and `local-gitlab/**`.

**Acceptance Criteria:**
- Given a ready GitHub issue, when pickup runs, then one serialized workflow produces all ADLC artifacts, a reviewed PR, and an exact-head required check.
- Given any stage failure, when the workflow stops, then the issue is blocked and its branch contains the failure ledger and explanation.
- Given a PR merged or closed, when close-out runs, then the linked issue reaches done/closed or rejected with the human reason.
- Given the repository after migration, when factory tests and static checks run, then no operational code, workflow, command, or documentation requires GitLab.

## Implementation Notes
- Added six GitHub Actions workflows and a normalized GitHub API boundary with an offline fake.
- Kept the live stage name `pr` while preserving the immutable recording path `mr/code-review.md`.
- Hosted stage jobs install the same pinned uv and Claude Code versions as `ci/Dockerfile`.

## Plan Change Log

## Review Triage Log
- `high` · `patch` · `.github/workflows/stages.yml:42-56`: verified that test subprocesses inherit both write-capable `GITHUB_TOKEN` and `OPENROUTER_API_KEY` through `gates._run`; sanitize credentials before executing branch tests.
- `high` · `patch` · `.github/workflows/exact-head.yml:28-38`: verified that the required check imports candidate-controlled `factory` and `adlc.toml`; restore those protected paths from `origin/main` before invoking the checker while leaving `HEAD` at the candidate SHA.
- `high` · `patch` · `.github/workflows/exact-head.yml:28-38`: verified that the checker compares the candidate checkout only with caller input, not the workflow run SHA; reject `github.sha != inputs.expected_sha`.
- `medium` · `patch` · `.github/workflows/pickup.yml:19-21`: verified explicit and oldest pickup use different concurrency groups and can race on the same ready issue; use one global pickup group.
- `medium` · `patch` · `factory/stages.py:269-280`: verified dispatch errors are reduced to comment text after the issue moves in-progress; record, commit, comment, and label the pickup failure blocked.
- `medium` · `patch` · `factory/stages.py:711-721`: verified PR API errors occur after a pass ledger is committed and bypass `fail`; catch provider errors so the latest ledger state and issue state report failure.
- `medium` · `patch` · `factory/stages.py:723-733`: verified exact-head dispatch errors still move the issue to in-review; route dispatch failure through `fail` instead.

## Design Notes

Normalize GitHub API responses at the client boundary to the existing factory’s small issue/PR shape; do not spread raw GitHub payload differences through stage logic. Dispatch stage and final-check workflows explicitly because events created with `GITHUB_TOKEN` do not recursively trigger Actions.

## Verification

**Commands:**
- `.venv/bin/python -m pytest tests/factory -q` -- provider client, replay pipeline, stages, gates, metrics, and agents pass.
- `.venv/bin/python -m pytest tests/unit -q` -- product/generator contracts remain unchanged.
- `.venv/bin/python -m ruff check factory tests/factory tests/unit` -- migrated Python is clean.
- `.venv/bin/python -c "import pathlib,yaml; [yaml.safe_load(p.read_text()) for p in pathlib.Path('.github/workflows').glob('*.yml')]"` -- every workflow parses as YAML.
