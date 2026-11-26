---
id: 3
type: epic
title: "Bills and the internal web view"
parent: initiative-nimbus-usage-rating
covers: ["R6", "R7", "R8"]
sources: ["_bmad-output/initiative-nimbus-usage-rating/initiative-nimbus-usage-rating.md"]
companions: ["_bmad-output/initiative-nimbus-usage-rating/glossary.md"]
after: ["epic-rate-refuse", "epic-roaming-alerts"] # needs rated events and refusal counts, and recorded alerts and capped roaming charges
refined: true
risk: medium
---

<!-- Refined headless at slicing (2026-11-26): Requirements are the parent lines this epic owns. -->

# Bills and the internal web view

## Description

One bill per subscriber per UTC calendar month present in the data (`YYYY-MM`): one line per type
(data, voice, SMS) with charged cents, the roaming part separately, and the total in cents —
in-bundle usage gets no line — behind a masked subscriber token. A small internal web view (port
8000 by default, `/healthz`) lists the sample data's subscribers, masked, each with its number of
rated events and total refused events, each linking to a subscriber page showing rated usage
(after the roaming cap), the alerts, and the bill for each month present.

## Outcome

Billing operations release the month's bills and customer care reads one subscriber's bill and
alerts without ever seeing who the subscriber is; ops checks the service is alive on `/healthz`.

## Requirements

1. **R6** (parent R6) One bill per subscriber per UTC calendar month (`YYYY-MM`) present in the
   data: one line per type (data, voice, SMS) with charged cents, the roaming part separately, and
   the total in cents; in-bundle usage is not charged and gets no line.
2. **R7** (parent R7) The subscriber token is masked on every bill and on screen — keep the `sub_`
   prefix and last 4 characters, star the rest (`sub_1a2b3c4d5e` → `sub_******4d5e`),
   deterministic — and the raw token never appears in the bill export, on the web page only in the
   address.
3. **R8** (parent R8) An internal web view (port 8000 by default, `/healthz` live) lists the
   subscribers in the sample data, masked, each with its number of rated events plus total refused
   events, each linking to a subscriber page showing rated usage (after the roaming cap), the
   alerts, and the bill for each month present.

## Constraints

- **RULE-1** (parent RULE-1) Money is integer euro cents everywhere; never floats.
- **RULE-2** (parent RULE-2) Months are UTC calendar months (`YYYY-MM`).
- **RULE-5** (parent RULE-5) `product/` is standard-library-only Python 3.11, type hints on public
  functions; no new dependencies, no network calls, no keys in code.
- **RULE-6** (parent RULE-6) `product/web.py` keeps `/healthz`, `create_app(data_dir)`, and
  `main()`.
- **RULE-7** (parent RULE-7) Subscriber tokens are masked on every bill and on screen; the raw
  token appears on the web page only in the address, never in the bill export.

## Done when

- Every one of the 500 subscribers has a bill for `2026-03` (the month present in the seed-42 feed)
  with per-type lines, the roaming part, and the total in cents.
- `sub_eb75b27455`'s bill for `2026-03` shows the roaming part 1500 cents (500 per day on each of
  2026-03-02, 03-03, 03-04) and total 1500 cents, with voice (1634 s) and SMS (1) in bundle and so
  no line, addressed to `sub_******7455` with the raw token absent from the export.
- `python -m product.web --port 8000 --data data/usage` serves `/healthz`, a masked index of the
  500 subscribers with rated and refused counts, and each subscriber page with rated usage,
  alerts, and bills; `create_app(data_dir)` is importable and `python -m pytest tests/unit` passes.

## Boundaries

- What belongs to siblings: rating, prices, the refusal report (epic 1); roaming pricing and alert
  recording (epic 2). This epic aggregates them into bills and serves the pages.
- Touch point: `product/web.py` (the existing wsgiref skeleton) — kept, not rewritten: `/healthz`,
  `create_app(data_dir)`, `main()` survive (RULE-6); owner: this epic.
- Must not change: the event schema, the plan sheet, `product/web.py`'s public surface.
- Out of scope: login or authentication; customer-facing channels; sending alerts.

## References

- parent — `_bmad-output/initiative-nimbus-usage-rating/initiative-nimbus-usage-rating.md`,
  Requirements R6-R8, Constraints RULE-1, RULE-2, RULE-5..RULE-7
- glossary — `_bmad-output/initiative-nimbus-usage-rating/glossary.md`, bill and masking terms
- prd — `_bmad-output/prd-nimbus-usage-rating/prd-nimbus-usage-rating.md`, FR-6..FR-8

## Notes

- Decision: bills (story 3.1) come before the web view (story 3.2) — the subscriber page shows the
  bills, so the bill export is its input, dated 2026-11-26.