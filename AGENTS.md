# AGENTS.md: context pack for coding agents

You are working on the Nimbus Mobile **rating service**: it turns usage events (data, voice,
SMS) into rated charges and alerts. Read `docs/architecture.md` for the module map and the
spec in `specs/` named by your task. Your work is checked by automated gates; a human merges
only accepted runs.

## Commands

```bash
make test                      # unit tests (tests/unit, tests/factory); must pass
make acceptance SPEC=FEAT-101  # the spec's acceptance tests
.venv/bin/python -m ruff check rating tests/unit   # lint, same rules as the lint gate
```

## Conventions

- Python 3.11, standard library only in `rating/`; type hints on public functions.
- Money is integer euro cents (`amount_cents`); never floats for money.
- Timestamps are timezone-aware UTC `datetime`; days and months are UTC calendar days and months.
- Records are frozen dataclasses from `rating/models.py`; return new objects, do not mutate.
- Plans, allowances, and prices live only in `rating/plans.py`.
- New behaviour gets unit tests in `tests/unit/test_<module>.py`.
- Keep the diff small: only the files listed in the task; no drive-by refactors or reformatting.

## Do not

- Do not edit, skip, xfail, or delete tests to make them pass. Fix the code.
- Do not put keys, tokens, or passwords in code, tests, or config; nothing secret is needed.
- Do not add dependencies or network calls.
- Do not commit, push, or change git configuration; the factory commits your diff.
- Do not change base rating (`rating/rate.py`) unless the task says so.

## Forbidden paths

Changes to these paths reject the run (gate `policy-forbidden-paths`):

- `tests/acceptance/**`
- `tests/holdout/**`
- `.github/**`
- `forge.toml`
- `Makefile`

## Definition of done

- The task's acceptance criteria pass and `make test` passes.
- Lint is clean on changed files; the diff stays under the size limit in `forge.toml`.
