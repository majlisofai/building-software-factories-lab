# AGENTS.md: context pack for coding agents

This repository is a **software factory on GitLab CI** and the product it builds: the Nimbus Mobile
**usage-rating service** in `product/` (greenfield: it starts empty except the web skeleton). Work
arrives as a GitLab issue whose description is the requester's signed `intent.md`. The pipeline
writes every artefact for issue `<iid>` under `adlc/<iid>/` on the branch `adlc/<iid>-<slug>`:
`intent.md`, `specs.md` (requirements `R1…` and stories), `architecture.md`, `plans/<story>.md`,
`review.md`, then gate and test reports, screenshots, and the merge request. Read the artefacts
your job's prompt names; they are the spec.

BMad skills are installed in `.claude/skills/` and `.agents/skills/`; BMad's own planning files
live in `_bmad-output/`. Use the skill your prompt names.

## Commands

```bash
python -m pytest tests/unit -q                 # product unit tests, as the unit gate runs them
python -m ruff check product tests/unit        # lint, same rules as the lint gate
python -m generator --seed 42 --days 3         # sample usage events into data/usage/
python -m product.web --port 8000 --data data/usage   # the web view (evidence job screenshots it)
```

(On a laptop, prefix with `.venv/bin/`; `make test` also runs the factory's own tests.)

## Conventions

- Python 3.11, standard library only in `product/`; type hints on public functions.
- Product code lives in the `product` package (`product/<module>.py`); import as `product.<module>`.
- The web view is `product/web.py` (wsgiref): keep `/healthz`, `create_app(data_dir)`, and `main()`.
- Money is integer euro cents (`*_cents`); never floats for money.
- Timestamps are timezone-aware UTC `datetime`; days and months are UTC calendar days and months.
- Usage events have the schema in `briefs/nimbus-rating.md` (from `generator/`); do not change it.
- New behaviour gets unit tests in `tests/unit/test_<module>.py`.
- Keep the diff to the story: only the files its plan names; no drive-by refactors or reformatting.

## Do not

- Do not edit, skip, xfail, or delete tests to make them pass. Fix the code.
- Do not put keys, tokens, or passwords in code, tests, or config; nothing secret is needed.
- Do not add dependencies or network calls to the product.
- Do not push, and do not change git configuration; the factory pushes.
- Do not edit the issue's signed `adlc/<iid>/intent.md`.

## Forbidden paths

The test job's gate `policy-forbidden-paths` fails the pipeline when a branch changes:

- `tests/acceptance/**` after the specs job wrote it
- `tests/holdout/**`, `tests/factory/**`
- `.gitlab-ci.yml`, `ci/**`, `factory/**`, `prompts/**`, `adlc.toml`, `Makefile`
- `.claude/**`, `.agents/**`

## Definition of done

- The story's acceptance test in `tests/acceptance/` passes, and `python -m pytest tests/unit` passes.
- Lint is clean on changed files; each story's diff stays under `max_diff_lines` in `adlc.toml`.
