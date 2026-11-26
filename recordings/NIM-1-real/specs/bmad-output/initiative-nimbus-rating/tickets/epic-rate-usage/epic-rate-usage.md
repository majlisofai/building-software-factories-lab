---
type: epic
title: "Every event is rated against its plan or refused"
parent: initiative-nimbus-rating
covers: ["R1", "R2", "R3", "R4", "R5", "R6", "R7"]
after: []
refined: true
risk: medium
---

# Every event is rated against its plan or refused

## Description

The rating core. When this epic is done, a run over the sample feed accounts for every event —
rated against its subscriber's plan or refused with exactly one of four named reasons — and charges
home data, voice and SMS above the monthly allowances exactly, recording the 80% and 100% allowance
alerts. Its source is the initiative's Requirements R1–R7.

## Outcome

Billing operations can say, for any event in the month, whether it was rated and what it cost, and
customer care can see the allowance warnings a subscriber was due.

## Requirements

1. **R1** (parent R1) Every usage event is rated against its subscriber's plan or refused with
   exactly one of four reasons — unknown plan, unknown event type, negative quantity, duplicate
   event_id (every repeat of an event_id after its first occurrence) — and none is dropped silently.
2. **R2** (parent R2) Late events are rated in `started_at` order, using the allowance at the
   event's real time, with no arrival cutoff.
3. **R3** (parent R3) Refused events are reported as a count for each of the four reasons plus the
   list of refused event ids.
4. **R4** (parent R4) Out-of-bundle home data is charged per MB (S/M 2 cents, L 1 cent;
   1 GB = 1024 MB; UNL home data never charged), each event's charge rounded half up to whole
   cents.
5. **R5** (parent R5) Voice above the monthly allowance (S 100, M 300, L 1000, UNL 3000 minutes;
   100 min = 6000 s) is charged per started second, pro rata of the per-minute price (S 1/3,
   M 1/4, L/UNL 1/6 cent per second), each event's charge rounded half up to whole cents.
6. **R6** (parent R6) SMS above the monthly allowance (S 100, M 500, L 1000, UNL 5000; 1 per
   event) is charged at S 10, M 8, L/UNL 5 cents each.
7. **R7** (parent R7) `ALLOWANCE_80` and `ALLOWANCE_100` are recorded once per subscriber per UTC
   month at the first event crossing 80% / 100% of the home data allowance, both at that session's
   time when one session jumps past both; home data only, never roaming, never UNL.

## Constraints

The parent's RULE-1…RULE-10 all bind this epic; the load-bearing ones here: RULE-1 (the event
schema is unchanged), RULE-3 (timezone-aware UTC; UTC calendar days and months), RULE-4 (integer
cents, never floats), RULE-5 (each charge rounded half up), RULE-6 (nothing dropped silently),
RULE-7 (standard library only), RULE-9 (exactness over speed).

## Done when

- A run over the seed-42 sample feed rates 14,762 of the 15,061 events and refuses 299 — 149
  duplicate event_id, 75 negative quantity, 75 unknown plan, 0 unknown event type — matching
  `data/usage/ground-truth.json` except its 75 late events, which are rated in `started_at` order.
- An M subscriber with 10 GB used and then a 300 MB session is charged exactly 600 cents for that
  session, and an `ALLOWANCE_100` alert exists.
- An S subscriber whose month includes one 6,100 s call charges exactly 33 cents for its last
  100 s (100 × 1/3 cent, rounded half up), and an S subscriber's 101st SMS charges 10 cents.
- `sub_95e5d7b875` (S plan) has both `ALLOWANCE_80` and `ALLOWANCE_100` recorded at
  2026-03-03T15:08:01Z — its 1,338.53 MB session jumps past both — and `sub_37961d33ba` has
  `ALLOWANCE_80` alone at 2026-03-04T22:05:32Z; no UNL subscriber and no roaming session raises an
  allowance alert.
- `python -m pytest tests/unit` passes and lint is clean on the pipeline's gates.

## Boundaries

- Belongs to siblings: roaming data pricing, its cap and its alert, and the monthly bills and
  masking (epic-roaming-bills); the web pages that display any of this (epic-staff-web).
- Must not change: the usage event schema, the plan sheet, the `generator` output in
  `data/usage/`, or `product/web.py`'s existing routes.
- Touch point: `product/rating.py` (or the package's rating module) is this epic's own ground;
  later epics consume its charges and alerts and extend nothing in it.

## References

- parent — `_bmad-output/initiative-nimbus-rating/initiative-nimbus-rating.md`, Requirements R1–R7,
  Constraints, Done when
- prd — `_bmad-output/initiative-nimbus-rating/prd-nimbus-rating/prd-nimbus-rating.md`, F1 Event
  intake and refusal (FR-1…FR-3), F2 Rating against the plan (FR-4…FR-7), F4 Alerts (FR-10)

## Notes

- Decision: 2026-11-26 — the tracer bullet is story 1.1, rate or refuse every event charging home
  data: the thinnest path through the product package, its unit tests and the sample feed. Voice
  and SMS (1.2) follow, then the allowance alerts (1.3), the part the team is least sure of being
  the once-per-month, both-at-once alert rule.
- Decision: 2026-11-26 — this epic charges home usage only; roaming pricing and its cap are
  epic-roaming-bills' first story, so no story here ships a "for now" roaming behaviour. In 1.1 a
  valid non-NL data event is rated — never refused, never out of the home allowance — with no
  charge; 2.1 prices it.
