# Validation

Run on 2026-11-26 (macOS 26 arm64, Python 3.11, git 2.50, GNU Make 3.81, Docker Desktop engine
29.9.3 with an 8.3 GB / 10 CPU VM, Claude Code 2.1.311 on the host, 2.1.332 in the CI image).

## Recording provenance

`recordings/NIM-1/` is **part real, part hand-written placeholder** (`manifest.toml` per stage and file):

| Stage | Provenance | Where it ran | Model | Duration | Cost |
|---|---|---|---|---|---|
| intake (Mary, 9 questions) | real | laptop, `claude -p --resume` | `z-ai/glm-5.3` | — | in the $2.55 below |
| specs (John → Sofia) + acceptance tests | real | GitLab CI, job `specs` | `z-ai/glm-5.3` | 1629 s, 133 turns | $1.07 |
| plan: architecture, plans 1.1, 1.2, 2.1, 2.2 | real | GitLab CI, job `plan` | `z-ai/glm-5.3` | 1716 s, 195 turns | $1.71 |
| plan: plans 3.1, 3.2 | placeholder | — | — | — | — |
| review (round 1 `revise`, re-plan, round 2 `approve`) | placeholder | — | — | — | — |
| build (6 stories), candidates `cand-1` … `cand-7` | placeholder | — | — | — | — |
| code review | placeholder | — | — | — | — |

The real run stopped in the plan job at story 3.1: OpenRouter answered HTTP 403, "Workspace lifetime
budget of $20.00 exceeded". The account's $20 was used up by all keys together; this course's key
used **$5.25** in total: $2.55 before this run (the intake, an earlier specs attempt, and one review
call on `deepseek/deepseek-v4.1-flash`, verdict revise), $1.07 for the specs job, $1.71 for the plan
job (including the refused call). Claude Code's own cost report is not used (it prices these models
as Claude); the factory reads the key's usage before and after each agent call.

The placeholder build is a hand-written product that implements the real `architecture.md` and
passes the six real acceptance tests and the holdout tests.

## The real run (GitLab CI, local GitLab CE, project `root/nimbus-real`)

`ADLC_AGENT=claude`; `OPENROUTER_API_KEY` and the factory's Developer token as masked, protected
variables; `make ticket` (issue `adlc::draft`) → `make ready` → `make trigger` → `pickup` → branch
pipeline.

| Job | Result |
|---|---|
| pickup | branch `adlc/1-nimbus-mobile-usage-rating-service`, stage pipeline started through the API |
| specs | pass: 8 requirements, 6 stories (1.1 rate or refuse, 1.2 out-of-bundle charges, 2.1 roaming cap, 2.2 allowance alerts, 3.1 masked monthly bill, 3.2 web pages), 5 evidence scenarios on real seed-42 subscribers; specs lint clean on the first draft |
| plan | architecture (5 ADRs) and plans 1.1–2.2 written (`ready-for-dev`; 2.2 on BMad's oneshot route), then the 403 at plan 3.1: job failed, issue labelled `adlc::blocked`, the reason on the issue |

Factory bugs the real run exposed, fixed with tests (`tests/factory`):

- `_bmad-output/` was gitignored, so the BMad ticket tree never reached the next job;
- agents had no git identity in the CI container, so BMad's own commits failed;
- the acceptance and holdout gates copied tests flat into a temp directory, so real acceptance tests that
  read `data/usage/` relative to the repo always failed; frozen copies now run at their own paths in the
  tree and are restored, and the test job generates the seed-42 data first;
- plan lint required `Code Map` even for BMad's oneshot plans (story 2.2);
- specs agent failures did not block the issue; a retried job left `adlc::blocked`;
- a retried plan or build job re-paid finished work; it now keeps the architecture, ready plans, and
  built stories of the failed run;
- an earlier real specs draft named a subscriber that does not exist (`sub_bf40ef395` for
  `sub_bf40ef3935`): specs lint now checks evidence-scenario subscribers against the seed-42 data and
  gives the specs agent one fix round (`tests/factory/data/specs-earlier-real-run.md`);
- holdout tests were tied to the old hand-made product's API; they now use only `create_app(data_dir)`.

Also changed in this validation: `make ticket` opens issues as `adlc::draft` and `make ready` signs them;
`make specs-lint`; metrics and failures read every run branch of an issue and rejected MRs;
`project-setup` keeps existing CI variables unless `FORCE=1`; the review stage warns when the reviewer
shares the plan's model.
