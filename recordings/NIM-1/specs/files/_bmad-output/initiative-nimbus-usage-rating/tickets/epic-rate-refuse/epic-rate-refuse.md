---
id: 1
type: epic
title: "Every event rated or refused"
parent: initiative-nimbus-usage-rating
covers: ["R1", "R2", "R3"]
sources: ["_bmad-output/initiative-nimbus-usage-rating/initiative-nimbus-usage-rating.md"]
companions: ["_bmad-output/initiative-nimbus-usage-rating/glossary.md"]
after: []
refined: true
risk: high
---

<!-- Refined headless at slicing (2026-11-26): Requirements are the parent lines this epic owns. -->

# Every event rated or refused

## Description

The whole sample feed (`data/usage/usage-YYYY-MM-DD.jsonl`, seed 42, 3 days, 15061 events, 500
subscribers) comes out rated against its subscriber's plan — or refused with exactly one of four
reasons — in `started_at` order, with the refusal report. Out-of-bundle usage (data, voice, SMS)
charges at the plan sheet's prices, each individual charge rounded half up to whole cents.

## Outcome

Billing operations can run the month's feed and see every event priced or refused, with the
refusals counted per reason and listed.

## Requirements

1. **R1** (parent R1) Every usage event from the sample feed is rated against its subscriber's
   plan or refused with exactly one of four reasons — **unknown plan**, **unknown event type**,
   **negative quantity**, **duplicate event_id** (every repeat of an event_id after its first
   occurrence) — never dropped silently; events are rated in `started_at` order using the
   allowance at the event's real time, late events are never refused, and there is no arrival
   cutoff.
2. **R2** (parent R2) Refused events are reported as a count for each of the 4 reasons plus the
   list of refused event ids.
3. **R3** (parent R3) Usage above allowance charges at the plan sheet's out-of-bundle prices —
   data S/M €0.02/MB and L €0.01/MB (UNL home data never charged), voice per started second pro
   rata of the per-minute price (S €0.20, M €0.15, L/UNL €0.10), SMS per event (S €0.10, M €0.08,
   L/UNL €0.05) — with every individual charge rounded half up to whole cents.

## Constraints

- **RULE-1** (parent RULE-1) Money is integer euro cents everywhere; never floats; every individual
  charge rounded half up (0.5 cent becomes 1 cent).
- **RULE-2** (parent RULE-2) Timestamps are timezone-aware UTC; days and months are UTC calendar
  days and months.
- **RULE-3** (parent RULE-3) No event dropped silently or refused without exactly one of the four
  reasons; late events rated in `started_at` order, never refused, no arrival cutoff.
- **RULE-4** (parent RULE-4) The event schema and the plan sheet are fixed.
- **RULE-5** (parent RULE-5) `product/` is standard-library-only Python 3.11, type hints on public
  functions; no new dependencies, no network calls, no keys in code.

## Done when

- Over the seed-42 feed: rated + refused = 15061, and the refused counts equal the ground-truth
  anomalies — 149 `duplicate_event_id`, 75 `unknown_plan`, 75 `negative_quantity`.
- The 75 `out_of_order_started_at` (late) events are rated, not refused, using the allowance at
  each event's real time.
- An M subscriber with 10 GB used and then a 300 MB session charges exactly 600 cents for that
  session.
- The refusal report shows the 4 counts plus the refused event ids; `python -m pytest tests/unit`
  passes and lint is clean on changed files.

## Boundaries

- What belongs to siblings: roaming charges and the daily cap (epic 2), alerts (epic 2), bills and
  the web view (epic 3). This epic rates home usage only; roaming events are rated as data at plan
  prices here and re-priced under the cap by epic 2.
- Touch point: `data/usage/` feed — consumed read-only, never changed.
- Must not change: the event schema and the plan sheet.

## References

- parent — `_bmad-output/initiative-nimbus-usage-rating/initiative-nimbus-usage-rating.md`,
  Requirements R1-R3, Constraints RULE-1..RULE-5
- glossary — `_bmad-output/initiative-nimbus-usage-rating/glossary.md`, plan sheet and terms
- prd — `_bmad-output/prd-nimbus-usage-rating/prd-nimbus-usage-rating.md`, FR-1..FR-3

## Notes

- Decision: tracer bullet is story 1.1 — load the feed, rate home data in bundle, refuse the four
  malformed kinds, report the refusals — the thinnest path through every layer this epic touches
  (loading, plan lookup, allowance tracking, refusal, reporting), dated 2026-11-26.
- Decision: roaming events rate as out-of-bundle data here and are re-priced under the daily cap by
  epic 2, keeping the cap out of this epic's tracer, dated 2026-11-26.