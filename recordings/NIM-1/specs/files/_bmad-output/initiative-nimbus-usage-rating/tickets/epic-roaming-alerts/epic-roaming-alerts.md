---
id: 2
type: epic
title: "Roaming capped, alerts recorded"
parent: initiative-nimbus-usage-rating
covers: ["R4", "R5"]
sources: ["_bmad-output/initiative-nimbus-usage-rating/initiative-nimbus-usage-rating.md"]
companions: ["_bmad-output/initiative-nimbus-usage-rating/glossary.md"]
after: ["epic-rate-refuse"] # needs the rating of every event in started_at order against the plan and its allowances
refined: true
risk: medium
---

<!-- Refined headless at slicing (2026-11-26): Requirements are the parent lines this epic owns. -->

# Roaming capped, alerts recorded

## Description

Roaming data (country other than NL) charges at €0.25/MB, never against the bundle, capped at
exactly 500 cents per subscriber token per UTC day — the session that crosses the cap pays only
what is left, later roaming data that day charges 0 cents, nothing is refunded later — and a
`ROAMING_CAP` alert is recorded once per subscriber per UTC day at the cap. `ALLOWANCE_80` and
`ALLOWANCE_100` are recorded once per subscriber per UTC month at the first event crossing 80% /
100% of the home data allowance, both at that session's time if one session jumps past both.

## Outcome

No roaming day bills over the cap without an alert to explain it; a subscriber approaching the
home data allowance is flagged before out-of-bundle charges surprise them.

## Requirements

1. **R4** (parent R4) Roaming data (country other than NL) charges €0.25/MB, never out of the
   bundle allowance, capped at exactly 500 cents per subscriber token per UTC day: the session that
   crosses pays only what is left, later roaming data that day charges 0 cents, and nothing is
   refunded later.
2. **R5** (parent R5) Alerts are recorded with the subscriber, kind, and crossing time:
   `ALLOWANCE_80` and `ALLOWANCE_100` once per subscriber per UTC month at the first event crossing
   80% / 100% of the home data allowance (both at that session's time if one session jumps past
   both; home data only — never roaming, never UNL), and `ROAMING_CAP` once per subscriber per UTC
   day when the cap is reached.

## Constraints

- **RULE-1** (parent RULE-1) Money is integer euro cents everywhere; every individual charge
  rounded half up (0.5 cent becomes 1 cent).
- **RULE-2** (parent RULE-2) Days and months are UTC calendar days and months — the cap is per UTC
  day, the 80%/100% alerts per UTC month.
- **RULE-4** (parent RULE-4) Roaming data is €0.25/MB per the pinned plan sheet, never out of the
  bundle allowance.

## Done when

- A subscriber roaming with 3 GB on one UTC day charges exactly 500 cents of roaming data that day
  (the intent's France check), with one `ROAMING_CAP` alert recorded; the rest of that day's
  roaming data charges 0 cents.
- In the seed-42 feed, `sub_eb75b27455` (M) charges exactly 500 cents of roaming data on each of
  2026-03-02, 2026-03-03, and 2026-03-04, with one `ROAMING_CAP` alert per day.
- `sub_8b2e326567` (S, 2043 MB of a 2048 MB home allowance) has exactly one `ALLOWANCE_80` alert
  and no `ALLOWANCE_100`; `sub_576c307511` (S, 2930 MB home) has both alerts recorded at the
  crossing sessions' times; no UNL subscriber has an allowance alert.
- `python -m pytest tests/unit` passes and lint is clean on changed files.

## Boundaries

- What belongs to siblings: rating, out-of-bundle prices and the refusal report (epic 1); bills
  and the web view (epic 3). This epic prices roaming data and records alerts; it does not send
  them (the SMS gateway is out of scope).
- Must not change: the plan sheet (roaming €0.25/MB), the event schema, UTC semantics.
- Fair-use enforcement for UNL data is out of scope: unlimited means never charged, never alerted.

## References

- parent — `_bmad-output/initiative-nimbus-usage-rating/initiative-nimbus-usage-rating.md`,
  Requirements R4-R5, Constraints RULE-1, RULE-2, RULE-4
- glossary — `_bmad-output/initiative-nimbus-usage-rating/glossary.md`, roaming and alert terms
- prd — `_bmad-output/prd-nimbus-usage-rating/prd-nimbus-usage-rating.md`, FR-4, FR-5

## Notes

- Decision: the `ROAMING_CAP` alert is recorded with the cap in story 2.1 (one capability: a
  capped day with its alert, verifiable together), and the 80%/100% allowance alerts are story 2.2,
  dated 2026-11-26.