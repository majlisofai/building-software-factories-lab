---
type: initiative
title: "Nimbus Mobile usage-rating service"
sources: ["_bmad-output/initiative-nimbus-rating/prd-nimbus-rating/prd-nimbus-rating.md"]
companions: []
after: []
risk: medium
---

# Nimbus Mobile usage-rating service

## Description

Nimbus Mobile's usage events become money and warnings its staff can trust. When this initiative is
done, every event in the sample feed is rated against its subscriber's plan or refused with one of
four named reasons; home data, voice and SMS above the monthly allowances are charged exactly, to the
cent; roaming data charges are capped at 500 cents per subscriber per UTC day; 80% and 100% allowance
alerts and roaming-cap alerts are recorded; every subscriber gets one masked monthly bill; and an
internal web page on port 8000 lets billing operations, customer care and ops see it all working.
The requirements below are lifted from John's PRD
(`_bmad-output/initiative-nimbus-rating/prd-nimbus-rating/prd-nimbus-rating.md`), which was written
from the requester's signed intent `adlc/1/intent.md` (GitLab issue #1, Dana Okafor, Head of Billing
Operations).

## Outcome

Billing operations rate a month of usage, see what was refused and why, and produce the monthly
bills; customer care reads a masked bill with its alerts — measured by the intent's success
measures against the seed-42 sample feed (every event accounted for, exact cents, no tolerance).

## Requirements

1. **R1** (FR-1) Every usage event is rated against its subscriber's plan or refused with exactly
   one of four reasons — unknown plan, unknown event type, negative quantity, duplicate event_id
   (every repeat of an event_id after its first occurrence) — and none is dropped silently.
2. **R2** (FR-3) Late events are rated in `started_at` order, using the allowance at the event's
   real time, with no arrival cutoff.
3. **R3** (FR-2) Refused events are reported as a count for each of the four reasons plus the list
   of refused event ids.
4. **R4** (FR-4, FR-7) Out-of-bundle home data is charged per MB (S/M 2 cents, L 1 cent;
   1 GB = 1024 MB; UNL home data never charged), each event's charge rounded half up to whole
   cents.
5. **R5** (FR-5, FR-7) Voice above the monthly allowance (S 100, M 300, L 1000, UNL 3000 minutes;
   100 min = 6000 s) is charged per started second, pro rata of the per-minute price (S 1/3,
   M 1/4, L/UNL 1/6 cent per second), each event's charge rounded half up to whole cents.
6. **R6** (FR-6, FR-7) SMS above the monthly allowance (S 100, M 500, L 1000, UNL 5000; 1 per
   event) is charged at S 10, M 8, L/UNL 5 cents each.
7. **R7** (FR-10) `ALLOWANCE_80` and `ALLOWANCE_100` are recorded once per subscriber per UTC month
   at the first event crossing 80% / 100% of the home data allowance, both at that session's time
   when one session jumps past both; home data only, never roaming, never UNL.
8. **R8** (FR-8) Roaming data (country other than NL) is charged at 25 cents/MB and never comes out
   of the bundle allowance; roaming prices apply to data only, voice and SMS draw home allowances
   at home prices.
9. **R9** (FR-9) Roaming data charges are capped at exactly 500 cents per subscriber token per UTC
   day — the session that crosses pays only what is left, later roaming data that day is 0 cents,
   nothing refunded later.
10. **R10** (FR-11) A `ROAMING_CAP` alert is recorded once per subscriber per UTC day when the cap
    is reached.
11. **R11** (FR-12) One bill per subscriber per UTC calendar month (`YYYY-MM`) has one line per
    type (data, voice, SMS) with charged cents, the roaming part separately, and the total in
    cents; in-bundle usage is not charged and gets no line.
12. **R12** (FR-13) Every bill shows the masked subscriber token (the `sub_` prefix and last 4
    characters kept, the rest starred, e.g. `sub_1a2b3c4d5e` → `sub_******4d5e`), deterministic, and
    the raw token never appears in the bill export.
13. **R13** (FR-14) The web index lists the subscribers in the sample data masked, with their
    number of rated events plus the total refused events.
14. **R14** (FR-15) Each index entry links to a subscriber page showing rated usage (after the
    roaming cap), the alerts, and the bill for each month present.
15. **R15** (FR-16) The web view runs on port 8000 by default and answers `/healthz`.

## Constraints

1. **RULE-1** The usage event schema is unchanged: `event_id`, `subscriber`, `plan`, `type`
   data|voice|sms, `started_at` UTC ISO 8601, `country` ISO 3166 alpha-2, `quantity`.
2. **RULE-2** The plan sheet is unchanged: allowances and out-of-bundle prices as in
   `briefs/nimbus-rating.md`, roaming data at €0.25/MB.
3. **RULE-3** Timestamps are timezone-aware UTC; days and months are UTC calendar days and months.
4. **RULE-4** Money is integer euro cents everywhere; never floats for money.
5. **RULE-5** Every individual charge is rounded half up to whole cents before it accumulates.
6. **RULE-6** No event is dropped silently: rated, or refused with exactly one of the four reasons.
7. **RULE-7** Product code is Python 3.11 standard library only; no new dependencies, no network
   calls, no keys in code.
8. **RULE-8** `product/web.py` keeps `/healthz`, `create_app(data_dir)` and `main()`.
9. **RULE-9** Exactness over speed: a few seconds of runtime for 3 days of data is fine; no money
   may be approximated to gain it.
10. **RULE-10** The raw subscriber token appears in the web view only in the page address, and
    never in the bill export.

## Done when

- On the seed-42 sample feed, every one of the 15,061 events is rated or refused: 299 refused
  (149 duplicate event_id, 75 negative quantity, 75 unknown plan, 0 unknown event type), matching
  `data/usage/ground-truth.json` except the 75 late events, which are rated in `started_at` order.
- An M subscriber with 10 GB used and then a 300 MB session is charged exactly 600 cents for that
  session, and an `ALLOWANCE_100` alert exists.
- A subscriber's roaming day in France with several sessions charges exactly 500 cents
  (`sub_bf40ef3935`, 2026-03-02: 499.8 MB over 9 sessions, uncapped 12,495 cents).
- No raw subscriber token appears in the bill export, and the mask is deterministic
  (`sub_1a2b3c4d5e` → `sub_******4d5e`).
- `python -m pytest tests/unit` passes and lint is clean.

## Boundaries

- Out of scope: sending alerts via the SMS gateway; fair-use enforcement for UNL data; any cutoff
  for late events; login or authentication; customer-facing channels.
- Touch point: `data/usage/**` — the generator's output, read only; owner: none (the factory's
  `generator` writes it, no epic changes it).
- Touch point: `product/web.py` — the existing skeleton's routes are extended; owner: epic-staff-web.
- Touch point: `tests/unit/**` — each story adds its own unit tests; owner: every epic.
- Tracer path: 1.1's rated events and refusals feed 1.2's voice and SMS charges and 1.3's allowance
  alerts; 2.1 prices the roaming events 1.1 rated charge-free and caps them, 2.2 bills the capped
  charges; 3.1 shows usage, alerts and bills on the web view.

## References

- prd — `_bmad-output/initiative-nimbus-rating/prd-nimbus-rating/prd-nimbus-rating.md`, Features
  and requirements (FR-1…FR-16), Rules (RULE-1…RULE-8), Quality and constraints (RULE-9,
  RULE-10), Success metrics (SM-1…SM-5), Non-goals
- intent — `adlc/1/intent.md` (the signed source the PRD stands on)

## Notes

- Assumption: an individual charge is one event's charge (quantity × price) rounded half up once
  per event; per-second rounding would round every voice second to 0 cents (PRD FR-7).
- Assumption: roaming prices and the cap apply to data only; voice and SMS draw home allowances at
  home prices whatever the country (PRD FR-8).
- Open question: when one event carries more than one defect, which refusal reason wins, and does
  an event refused for one defect still count as the first occurrence of its event_id? It never
  arises on the seed-42 feed (its anomalies carry one defect each); any feed beyond the acceptance
  data waits on the answer.
- Decision: 2026-11-26 — three epics in build order: epic-rate-usage (R1–R7, the rating core),
  epic-roaming-bills (R8–R12, roaming cap then bills), epic-staff-web (R13–R15, the staff web
  view). No platform-baseline epic: the repo, CI and the `product/web.py` skeleton already exist.
- Decision: 2026-11-26 — tracer bullet is story 1.1.
- Decision: 2026-11-26 — roaming pricing (R8) is delivered by epic 2's first story, not story 1.1.
  In 1.1 a valid non-NL data event is rated — never refused, and it never comes out of the home
  allowance — with no charge; 2.1 prices those events at 25 cents/MB and caps them. 1.1's verify
  asserts only NL behaviour, so no story ships a "for now" price.
- Decision: 2026-11-26 — no refactor sweep (each epic has at most three entries) and no closing
  end-to-end story: the source names no test plan, and story 3.1 is itself the end-to-end check
  through the web view.
