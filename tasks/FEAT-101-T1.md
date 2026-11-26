# FEAT-101-T1: Implement `allowance_alerts` in `rating/alerts.py` with unit tests

Spec: FEAT-101
Files: rating/alerts.py, tests/unit/test_alerts.py

## Goal

Add `allowance_alerts(events) -> list[Alert]` as specified in `specs/FEAT-101.md`:
`ALLOWANCE_80` and `ALLOWANCE_100`, each at most once per subscriber per calendar month (UTC),
counting home data only.

## Done when

- The acceptance criteria of FEAT-101 pass (`make acceptance SPEC=FEAT-101`).
- Unit tests for the new code are added under `tests/unit/`.
- `make test` passes; no file outside the list above is changed.
