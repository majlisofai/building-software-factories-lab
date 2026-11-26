# FEAT-102: Roaming daily cap

Status: draft
Owner: your team

## Intent

Roaming data is charged per MB, and a heavy day abroad can produce a shocking bill.
Cap each subscriber's roaming data charges per day at €5.00 and tell them once when the cap
is reached.

## Interface

`rating/roaming.py`:

```python
ROAMING_DAILY_CAP_CENTS = 500

def apply_roaming_cap(charges: list[RatedCharge]) -> tuple[list[RatedCharge], list[Alert]]
```

- Input: rated charges from `rate_events` (any order). Output: the same charges, in
  `started_at` order, with roaming data amounts reduced so the cap holds, plus the
  `ROAMING_CAP` alerts (`Alert(subscriber, "ROAMING_CAP", at)`).

`rating/summary.py`:

```python
def roaming_totals_by_day(charges: list[RatedCharge]) -> dict[tuple[str, date], int]
```

- Sum of roaming data `amount_cents` per (subscriber, day), for bill checks.

## Acceptance criteria

<!-- Write at least 3 criteria as Given / When / Then with concrete numbers
     (amounts in cents, timestamps in UTC, counts). spec-lint checks them. -->

- **AC1 cap holds.** Given a subscriber with roaming data charges of 300 and 300 cents in `DE`
  on 2026-03-03 at 12:00Z and 12:30Z, when the cap is applied, then the charges become
  300 and 200 cents and exactly 1 `ROAMING_CAP` alert is emitted at 12:30Z.
- **AC2** TODO: what is "a day"? Write the criterion for charges either side of midnight.
- **AC3** TODO: a charge that reaches exactly 500 cents.
- **AC4** TODO: roaming in more than one country on the same day.
- **AC5** TODO: home (`NL`) charges and voice/SMS while abroad.
- **AC6 bill check (T2).** Given roaming data charges of 120 cents (`DE`, 2026-03-03 09:00Z),
  80 cents (`FR`, 23:00Z) and 50 cents (`DE`, 2026-03-04 00:00Z), plus a 900 cent `NL` charge
  and a 300 cent roaming voice charge, when `roaming_totals_by_day` runs, then it returns
  200 cents for 2026-03-03 and 50 cents for 2026-03-04, and nothing else.

## Constraints

- TODO: list constraints (purity, money in integer cents, which days, what must not change).

## Out of scope

- TODO: list what this feature does not do.

## Tasks

Acceptance tests: `tests/acceptance/test_feat_102.py` gates T1 (AC1–AC5);
`tests/acceptance/test_feat_102_t2.py` gates T2 (AC6). The two tasks touch different files,
so they can run in parallel.

- FEAT-102-T1: Implement `apply_roaming_cap` and `ROAMING_DAILY_CAP_CENTS` in `rating/roaming.py` with unit tests. Files: rating/roaming.py, tests/unit/test_roaming.py
- FEAT-102-T2: Implement `roaming_totals_by_day` in `rating/summary.py` with unit tests. Files: rating/summary.py, tests/unit/test_summary.py
