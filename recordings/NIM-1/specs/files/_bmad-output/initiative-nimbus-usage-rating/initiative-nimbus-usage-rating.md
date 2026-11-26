---
type: initiative
title: "Nimbus Mobile usage-rating service"
sources: ["_bmad-output/prd-nimbus-usage-rating/prd-nimbus-usage-rating.md"]
companions: ["_bmad-output/initiative-nimbus-usage-rating/glossary.md"]
risk: medium
---

<!-- Created headless by Sofia (Product Owner) from John's PRD
(_bmad-output/prd-nimbus-usage-rating/prd-nimbus-usage-rating.md), which carries the signed
intent adlc/1/intent.md. The PRD is pre-sorted: each capability became a Requirements line,
each rule a Constraints line. -->

# Nimbus Mobile usage-rating service

## Description

Nimbus Mobile's network records every data session, call, and SMS as a usage event, but nothing
turns those events into money a customer can trust. This initiative rates every event from the
sample feed (`python -m generator --seed 42 --days 3`, 500 subscribers) against the subscriber's
plan (S, M, L, UNL) — or refuses it with exactly one of four reasons — records the alerts that are
due, produces a monthly bill per subscriber behind a masked token, and serves both on a small
internal web page. The PRD in `sources:` states the problem, users, and capabilities; the signed
intent `adlc/1/intent.md` is authoritative where they differ.

## Outcome

Billing operations can rate a month of usage and hand customer care a bill that explains every
charge without exposing who the subscriber is; the intent's success measures against the seed-42
feed (ground-truth-matching refusals, cent-exact spot checks) are this initiative's measure.

## Requirements

1. **R1** (PRD FR-1) Every usage event from the sample feed is rated against its subscriber's plan
   or refused with exactly one of four reasons — **unknown plan**, **unknown event type**,
   **negative quantity**, **duplicate event_id** (every repeat of an event_id after its first
   occurrence) — never dropped silently; events are rated in `started_at` order using the allowance
   at the event's real time, late events are never refused, and there is no arrival cutoff.
2. **R2** (PRD FR-2) Refused events are reported as a count for each of the 4 reasons plus the list
   of refused event ids.
3. **R3** (PRD FR-3) Usage above allowance charges at the plan sheet's out-of-bundle prices — data
   S/M €0.02/MB and L €0.01/MB (UNL home data never charged), voice per started second pro rata of
   the per-minute price (S €0.20, M €0.15, L/UNL €0.10), SMS per event (S €0.10, M €0.08, L/UNL
   €0.05) — with every individual charge rounded half up to whole cents.
4. **R4** (PRD FR-4) Roaming data (country other than NL) charges €0.25/MB, never out of the bundle
   allowance, capped at exactly 500 cents per subscriber token per UTC day: the session that
   crosses pays only what is left, later roaming data that day charges 0 cents, and nothing is
   refunded later.
5. **R5** (PRD FR-5) Alerts are recorded with the subscriber, kind, and crossing time:
   `ALLOWANCE_80` and `ALLOWANCE_100` once per subscriber per UTC month at the first event crossing
   80% / 100% of the home data allowance (both at that session's time if one session jumps past
   both; home data only — never roaming, never UNL), and `ROAMING_CAP` once per subscriber per
   UTC day when the cap is reached.
6. **R6** (PRD FR-6) One bill per subscriber per UTC calendar month (`YYYY-MM`) present in the
   data: one line per type (data, voice, SMS) with charged cents, the roaming part separately, and
   the total in cents; in-bundle usage is not charged and gets no line.
7. **R7** (PRD FR-7) The subscriber token is masked on every bill and on screen — keep the `sub_`
   prefix and last 4 characters, star the rest (`sub_1a2b3c4d5e` → `sub_******4d5e`),
   deterministic — and the raw token never appears in the bill export, on the web page only in the
   address.
8. **R8** (PRD FR-8) An internal web view (port 8000 by default, `/healthz` live) lists the
   subscribers in the sample data, masked, each with its number of rated events plus total
   refused events, each linking to a subscriber page showing rated usage (after the roaming cap),
   the alerts, and the bill for each month present.

## Constraints

- **RULE-1** (PRD RULE-1) Money is integer euro cents (`*_cents`) everywhere; never floats; every
  individual charge is rounded half up to whole cents (0.5 cent becomes 1 cent).
- **RULE-2** (PRD RULE-2) Timestamps are timezone-aware UTC; days and months are UTC calendar days
  and months.
- **RULE-3** (PRD RULE-3) No event is ever dropped silently or refused without exactly one of the
  four reasons; late events are rated in `started_at` order, never refused, with no arrival cutoff.
- **RULE-4** (PRD RULE-4) The usage event schema and the plan sheet (allowances, out-of-bundle
  prices, roaming data €0.25/MB) are fixed; the service rates against them, never changes them.
- **RULE-5** (PRD RULE-5) `product/` is standard-library-only Python 3.11 with type hints on public
  functions; no new dependencies, no network calls, no keys or tokens in code.
- **RULE-6** (PRD RULE-6) `product/web.py` keeps `/healthz`, `create_app(data_dir)`, and `main()`.
- **RULE-7** (PRD RULE-7) Subscriber tokens are masked on every bill and on screen; the raw token
  appears on the web page only in the address, never in the bill export.

## Done when

- Over the seed-42 3-day feed (15061 events, 500 subscribers): every event is rated or refused,
  rated + refused = 15061, the refused count equals the ground-truth anomalies — 149
  `duplicate_event_id`, 75 `unknown_plan`, 75 `negative_quantity` — and the 75 late
  (`out_of_order_started_at`) events are rated in `started_at` order, not refused.
- The intent's spot checks hold exactly, no tolerance: an M subscriber with 10 GB used and then a
  300 MB session charges exactly 600 cents with an `ALLOWANCE_100` alert; a subscriber roaming in
  France with 3 GB on one UTC day charges exactly 500 cents of roaming data that day.
- Every one of the 500 subscribers has a bill for each month present in the sample data
  (`2026-03`), masked, with per-type lines, the roaming part, and the total in cents.
- `python -m pytest tests/unit` passes and lint is clean on changed files.

## Boundaries

- Touch point: the generator's feed in `data/usage/` (`usage-YYYY-MM-DD.jsonl`,
  `ground-truth.json`) — consumed read-only, never regenerated or edited by this work; owner:
  outside this initiative.
- Touch point: the plan sheet in `briefs/nimbus-rating.md` — pinned read-only (RULE-4).
- Touch point: the existing SMS gateway — this service decides which alerts are due, nothing more;
  owner: outside this initiative.
- Must not change: the usage event schema, the plan sheet, UTC semantics, `product/web.py`'s
  public surface (RULE-6).
- Out of scope: sending alerts via the SMS gateway; fair-use enforcement for UNL data (unlimited
  means never charged, never alerted); any late-event cutoff beyond rating in `started_at` order;
  login or authentication for the web page; customer-facing channels.
- Tracer path across epics: rate or refuse every event (epic 1) → cap roaming and record the
  alerts (epic 2) → bill each month behind the mask and serve both pages (epic 3).

## References

- prd — `_bmad-output/prd-nimbus-usage-rating/prd-nimbus-usage-rating.md`, Features and
  requirements (FR-1..FR-8), Rules (RULE-1..RULE-7), Success metrics
- intent — `adlc/1/intent.md`, Requirements, Must not change, Success measures
- glossary — `glossary.md` beside this ticket, the domain nouns and the plan sheet

## Notes

- Assumption: the PRD's plan-sheet numbers (restated in R3, R4 and the glossary) are copied from
  the pinned sheet in `briefs/nimbus-rating.md`; if the sheet ever changes, the PRD and these lines
  re-derive, ids kept.
- Assumption: the sample feed from `python -m generator --seed 42 --days 3` is the acceptance
  dataset and the only input at run time (intent A1); "per customer" in the roaming cap means per
  subscriber token (A2); the web page is internal staff only, masking on screen is enough
  protection (A3).
- Open question: whether alert records need a short detail text (intent A4: nice to have, not
  required — kind, subscriber, crossing time are) — waits on Dana, blocks nothing.
- Open question: whether care needs refusal reasons on the subscriber page or only in the refusal
  report (the intent asks for the report and per-subscriber refused totals) — waits on Dana,
  blocks nothing.
- Decision: sliced into 3 epics in build order — rate/refuse (R1-R3), roaming and alerts
  (R4-R5), bills and web (R6-R8) — because each delivers a distinct outcome and the web view is
  an early-usable part once rating exists, dated 2026-11-26.