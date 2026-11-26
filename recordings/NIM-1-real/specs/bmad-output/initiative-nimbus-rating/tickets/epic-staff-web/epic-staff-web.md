---
type: epic
title: "Staff can look up every subscriber"
parent: initiative-nimbus-rating
covers: ["R13", "R14", "R15"]
after: ["epic-rate-usage", "epic-roaming-bills"]
refined: true
risk: low
---

# Staff can look up every subscriber

## Description

The staff surface. When this epic is done, the web view on port 8000 lists every subscriber in the
sample data masked with their rated event count and the total refused events, and each links to a
page showing that subscriber's rated usage (after the roaming cap), alerts and bills. Its source is
the initiative's Requirements R13–R15; it consumes everything the first two epics produce.

## Outcome

Ops staff, billing operations and customer care can check the service is working and answer "why
was I charged this?" from one internal page, without seeing who the subscriber is.

## Requirements

1. **R13** (parent R13) The web index lists the subscribers in the sample data masked, with their
   number of rated events plus the total refused events.
2. **R14** (parent R14) Each index entry links to a subscriber page showing rated usage (after
   the roaming cap), the alerts, and the bill for each month present.
3. **R15** (parent R15) The web view runs on port 8000 by default and answers `/healthz`.

## Constraints

The parent's RULE-1…RULE-10 all bind this epic; the load-bearing ones here: RULE-7 (standard
library only, no network calls), RULE-8 (`product/web.py` keeps `/healthz`, `create_app(data_dir)`
and `main()`), RULE-10 (the raw token appears only in the page address).

## Done when

- `python -m product.web --port 8000 --data data/usage` serves the view, and `/healthz` answers
  `ok`.
- The index lists 500 masked subscriber tokens, each with its rated event count, plus a total of
  299 refused events, and no raw token on the page.
- Following `sub_95e5d7b875`'s link shows its `ALLOWANCE_80` and `ALLOWANCE_100` alerts at
  2026-03-03T15:08:01Z, its over-allowance usage and its 2026-03 bill; the raw token appears only
  in the page address.
- `python -m pytest tests/unit` passes and lint is clean on the pipeline's gates.

## Boundaries

- Belongs to siblings: everything the pages display is computed by epic-rate-usage and
  epic-roaming-bills; this epic adds no rating, capping or billing behaviour.
- Must not change: the rating, roaming and bill modules' behaviour; the event schema; the sample
  data.
- Touch point: `product/web.py` — the existing skeleton is extended in place, keeping
  `create_app(data_dir)`, `/healthz` and `main()` as they are.

## References

- parent — `_bmad-output/initiative-nimbus-rating/initiative-nimbus-rating.md`, Requirements
  R13–R15, Constraints, Done when
- prd — `_bmad-output/initiative-nimbus-rating/prd-nimbus-rating/prd-nimbus-rating.md`, F6 Web view
  (FR-14…FR-16), Quality and constraints (RULE-10)

## Notes

- Decision: 2026-11-26 — one story serves the whole view (index, drill-down and `/healthz`):
  the pages are one capability — look a subscriber up — and splitting them would be shrinking a
  story, not slicing one.
