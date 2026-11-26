---
type: epic
title: "Roaming is capped and monthly bills are produced"
parent: initiative-nimbus-rating
covers: ["R8", "R9", "R10", "R11", "R12"]
after: ["epic-rate-usage"]
refined: true
risk: medium
---

# Roaming is capped and monthly bills are produced

## Description

The money outputs. When this epic is done, roaming data is charged at 25 cents/MB — never out of the
bundle allowance — capped at exactly 500 cents per subscriber token per UTC day with one
`ROAMING_CAP` alert per capped day, and every subscriber has one masked monthly bill with a line
per type, the roaming part separately, and the total. Its source is the initiative's Requirements
R8–R12; it consumes epic-rate-usage's rated charges.

## Outcome

Billing operations produce the month's bills without exposing who the subscribers are, and the
heavy roaming days that drove last quarter's write-offs charge at most 500 cents each.

## Requirements

1. **R8** (parent R8) Roaming data (country other than NL) is charged at 25 cents/MB and never
   comes out of the bundle allowance; roaming prices apply to data only, voice and SMS draw home
   allowances at home prices.
2. **R9** (parent R9) Roaming data charges are capped at exactly 500 cents per subscriber token
   per UTC day — the session that crosses pays only what is left, later roaming data that day is
   0 cents, nothing refunded later.
3. **R10** (parent R10) A `ROAMING_CAP` alert is recorded once per subscriber per UTC day when the
   cap is reached.
4. **R11** (parent R11) One bill per subscriber per UTC calendar month (`YYYY-MM`) has one line
   per type (data, voice, SMS) with charged cents, the roaming part separately, and the total in
   cents; in-bundle usage is not charged and gets no line.
5. **R12** (parent R12) Every bill shows the masked subscriber token (the `sub_` prefix and last 4
   characters kept, the rest starred, e.g. `sub_1a2b3c4d5e` → `sub_******4d5e`), deterministic, and
   the raw token never appears in the bill export.

## Constraints

The parent's RULE-1…RULE-10 all bind this epic; the load-bearing ones here: RULE-2 (the plan sheet,
roaming at €0.25/MB), RULE-3 (UTC calendar days and months), RULE-4 (integer cents, never floats),
RULE-5 (each charge rounded half up), RULE-9 (exactness over speed), RULE-10 (the raw token never
in the bill export, on the web only in the page address).

## Done when

- `sub_bf40ef3935` (L plan, France) charges exactly 500 cents of roaming data on 2026-03-02 (499.8
  MB over 9 sessions, uncapped 12,495 cents) and on 2026-03-04 (873.7 MB over 9 sessions), with one
  `ROAMING_CAP` alert per day at the crossing session's time and every later session that day at
  0 cents; its home allowance is untouched.
- `sub_eb75b27455` (M plan) has one 2026-03 bill whose only line is data at 1,500 cents — three
  capped roaming days at 500 — with the roaming part 1,500 and the total 1,500; its 685.4 MB of
  home data is in-bundle and gets no charge.
- The bill export for 2026-03 contains one `sub_******xxxx` mask per subscriber (500), and no raw
  token — the same subscriber masks to the same string in every month.
- `python -m pytest tests/unit` passes and lint is clean on the pipeline's gates.

## Boundaries

- Belongs to siblings: rating home usage and the allowance alerts (epic-rate-usage); displaying
  bills, usage and alerts on the web (epic-staff-web).
- Must not change: the plan sheet's roaming price, the event schema, the rating of home usage.
- Touch point: `product/roaming.py` and `product/bill.py` (or their modules) are this epic's own
  ground; they consume epic-rate-usage's charges and are consumed by epic-staff-web's pages.

## References

- parent — `_bmad-output/initiative-nimbus-rating/initiative-nimbus-rating.md`, Requirements R8–R12,
  Constraints, Done when
- prd — `_bmad-output/initiative-nimbus-rating/prd-nimbus-rating/prd-nimbus-rating.md`, F3 Roaming
  cap (FR-8, FR-9), F4 Alerts (FR-11), F5 Monthly bills (FR-12, FR-13)

## Notes

- Decision: 2026-11-26 — the roaming cap comes before the bills (2.1 then 2.2): the bills consume
  post-cap charges, so the pair is tightly coupled and delivered together in this epic.
