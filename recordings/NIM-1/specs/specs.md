# Specs: Nimbus Mobile usage-rating service

Source: intent.md

## Requirements

- **R1** Every usage event from the sample feed is rated against its subscriber's plan (S, M, L, UNL) or refused with exactly one of four reasons — unknown plan, unknown event type, negative quantity, duplicate event_id (every repeat of an event_id after its first occurrence) — never dropped silently (source: intent Requirements 1)
- **R2** Events are rated in `started_at` order using the allowance at the event's real time; late events are never refused and there is no arrival cutoff (source: intent Requirements 3)
- **R3** Refused events are reported as a count for each of the 4 reasons plus the list of refused event ids (source: intent Requirements 2)
- **R4** Home usage above the monthly allowance charges at the plan sheet's out-of-bundle prices — data S/M €0.02/MB, L €0.01/MB (UNL home data never charged); voice per started second, pro rata of S €0.20, M €0.15, L/UNL €0.10 per minute; SMS S €0.10, M €0.08, L/UNL €0.05 per event — with every individual charge rounded half up to whole cents (source: intent Requirements 4, 5, 6)
- **R5** Roaming data (country other than NL) charges €0.25/MB, never out of the bundle allowance, capped at exactly 500 cents per subscriber token per UTC day: the session that crosses pays only what is left, later roaming data that day charges 0 cents, nothing refunded later (source: intent Requirements 9)
- **R6** Alerts are recorded with the subscriber, kind, and crossing time: `ALLOWANCE_80` and `ALLOWANCE_100` once per subscriber per UTC month at the first event crossing 80% / 100% of the home data allowance (both at that session's time if one session jumps past both; home data only — never roaming, never UNL), and `ROAMING_CAP` once per subscriber per UTC day when the cap is reached (source: intent Requirements 7, 8)
- **R7** One bill per subscriber per UTC calendar month (`YYYY-MM`) present in the data: one line per type (data, voice, SMS) with charged cents, the roaming part separately, and the total in cents; in-bundle usage is not charged and gets no line (source: intent Requirements 10)
- **R8** An internal web view (port 8000 by default, `/healthz` live) lists the sample data's subscribers masked, each with its number of rated events plus total refused events, each linking to a subscriber page showing rated usage (after the roaming cap), the alerts, and the bill for each month present; the subscriber token is masked on every bill and on screen (`sub_1a2b3c4d5e` → `sub_******4d5e`, deterministic), the raw token never in the bill export, on the web page only in the address (source: intent Requirements 11, 12)

## Constraints

- The usage event schema (`event_id`, `subscriber`, `plan`, `type` data|voice|sms, `started_at` UTC ISO 8601, `country` ISO 3166 alpha-2, `quantity`) is fixed as in `briefs/nimbus-rating.md` / `generator` (source: intent Must not change 1)
- The plan sheet is fixed: allowances, out-of-bundle prices, and roaming data at €0.25/MB (source: intent Must not change 2)
- Timestamps are timezone-aware UTC; days and months are UTC calendar days and months (source: intent Must not change 3)
- Standard library only in `product/`; no new dependencies, no network calls, no keys or tokens in code (source: intent Must not change 4)
- `product/web.py` keeps `/healthz`, `create_app(data_dir)`, and `main()` (source: intent Must not change 5)
- Money is integer euro cents (`*_cents`); never floats for money (source: intent Requirements 6)

## Done when

- Over the seed-42 3-day feed (15061 events, 500 subscribers): rated + refused = `15061`, with refused = 299 — 149 `duplicate_event_id`, 75 `unknown_plan`, 75 `negative_quantity` — matching `data/usage/ground-truth.json`, and the 75 `out_of_order_started_at` events rated in `started_at` order, not refused
- An M subscriber with 10 GB (10240 MB) used and then a 300 MB session charges exactly `600` cents for that session, and an `ALLOWANCE_100` alert exists
- A subscriber roaming in France with 3 GB on one UTC day charges exactly `500` cents of roaming data that day
- Every one of the `500` subscribers has a bill for `2026-03` (the month present), masked, with per-type lines, the roaming part, and the total in cents
- `python -m pytest tests/unit` passes and lint is clean on changed files

## Boundaries

- Out of scope: sending alerts via the SMS gateway (this service decides which alerts are due, nothing more); fair-use enforcement for UNL data (unlimited means never charged, never alerted); any late-event cutoff beyond rating in `started_at` order; login or authentication for the web page; customer-facing channels
- Touched but not changed: the generator's feed in `data/usage/` (`usage-YYYY-MM-DD.jsonl`, `ground-truth.json`) — consumed read-only; the plan sheet in `briefs/nimbus-rating.md` — pinned
- Units the work only touches: `product/` package modules (new rating, alert, and billing modules beside the existing `product/web.py` skeleton), `tests/unit/test_<module>.py`, and each story's `tests/acceptance/test_story_<epic>.<n>.py`

## Stories

### 1.1 Rate every event or refuse it, with the refusal report
- covers: R1, R2, R3
- verify: Over the seed-42 feed (15061 events): rated + refused = 15061 with refused = 299 (149 duplicate_event_id, 75 unknown_plan, 75 negative_quantity); the 75 late events are rated, not refused, each against the allowance at its real `started_at` time; an in-bundle data session of an S subscriber charges 0 cents; the report shows the 4 counts plus the refused event ids
- after: none
- test: tests/acceptance/test_story_1_1.py
- unknown: none

### 1.2 Charge out-of-bundle usage at the plan sheet's prices
- covers: R4
- verify: An M subscriber with 10 GB (10240 MB) used and then a 300 MB session charges exactly 300 × 2 = 600 cents for that session; an L subscriber's data above allowance charges 1 cent per MB; a voice event 9000 s above the M allowance charges 9000 × 0.25 = 2250 cents (per started second, pro rata of €0.15/min); an SMS above the M allowance charges 8 cents; a charge of half a cent rounds up to 1 cent
- after: 1.1
- test: tests/acceptance/test_story_1_2.py
- unknown: none

### 2.1 Cap roaming data at 500 cents per day, with the ROAMING_CAP alert
- covers: R5, R6
- verify: A subscriber roaming in France with 3 GB on one UTC day charges exactly 500 cents that day with one ROAMING_CAP alert; in the sample feed `sub_eb75b27455` (M) charges exactly 500 cents on each of 2026-03-02 (336 MB), 2026-03-03 (1860 MB), and 2026-03-04 (21 MB), one ROAMING_CAP alert per day, later roaming data that day 0 cents; voice and SMS events abroad are not roaming data and draw no cap or bundle
- after: 1.2
- test: tests/acceptance/test_story_2_1.py
- unknown: none

### 2.2 Record the 80% and 100% home allowance alerts
- covers: R6
- verify: `sub_8b2e326567` (S, 2043 MB of a 2048 MB home allowance) has exactly one ALLOWANCE_80 alert and no ALLOWANCE_100; `sub_576c307511` (S, 2930 MB home) has an ALLOWANCE_100 alert; a UNL subscriber has no allowance alert; one session jumping past both thresholds records both alerts at that session's time; roaming data never triggers an allowance alert
- after: 2.1
- test: tests/acceptance/test_story_2_2.py
- unknown: none

### 3.1 Bill each subscriber per month, behind the mask
- covers: R7, R8
- verify: Every one of the 500 subscribers has a bill for 2026-03; `sub_eb75b27455`'s shows the roaming part 1500 cents (500 on each of 2026-03-02, 03-03, 03-04), total 1500 cents, no voice or SMS line (1634 s and 1 SMS in bundle), addressed to `sub_******7455` with the raw token absent from the export; in-bundle usage gets no line
- after: 2.1
- test: tests/acceptance/test_story_3_1.py
- unknown: none

### 3.2 Serve the index and subscriber pages on port 8000
- covers: R8
- verify: `python -m product.web --port 8000 --data data/usage` serves `/healthz` OK; the index lists the 500 subscribers masked, each with its rated-event count and total refused events; `sub_eb75b27455`'s page shows its rated usage (after the roaming cap), its alerts, and its 2026-03 bill; the raw token appears only in the page address, masked everywhere on screen
- after: 2.2, 3.1
- test: tests/acceptance/test_story_3_2.py
- unknown: none

## Evidence scenarios

- **E1** The index of the sample feed, masked (R8) — path: `/` — look for: the 500 subscribers as masked tokens (`sub_` prefix, starred middle, last 4 kept, e.g. `sub_******7455`), each with its number of rated events and its total refused events, no raw token anywhere on the page
- **E2** A subscriber at 80% of the home data allowance (R6) — path: `/subscribers/sub_8b2e326567` — look for: exactly one `ALLOWANCE_80` alert with its crossing time in 2026-03, no `ALLOWANCE_100` (2043 MB of a 2048 MB S allowance)
- **E3** A subscriber past 100% of the allowance, charged out of bundle (R4, R6) — path: `/subscribers/sub_576c307511` — look for: an `ALLOWANCE_100` alert and the bill's data line charging 2 cents per MB above the 2048 MB S allowance
- **E4** A roaming day at the cap (R5, R6) — path: `/subscribers/sub_eb75b27455` — look for: `ROAMING_CAP` alerts on 2026-03-02, 03-03 and 03-04 and the 2026-03 bill's roaming part of 1500 cents (exactly 500 per roaming day), the total 1500 cents, and no voice or SMS line (1634 s and 1 SMS in bundle)
- **E5** A masked bill for a second capped roamer (R7, R8) — path: `/subscribers/sub_8d4f8d5238` — look for: the subscriber as `sub_******5238` on the bill and the page, the raw token only in the page address, and 500 cents of roaming data on 2026-03-04 (1669 MB capped)

## Notes

- Open question: whether alert records need a short detail text (intent A4: nice to have, not required — kind, subscriber, crossing time are) — waits on Dana Okafor
- Open question: whether care needs the refusal reasons on the subscriber page or only in the refusal report (the intent asks for the report and per-subscriber refused totals) — waits on Dana Okafor
- Assumption: the sample feed from `python -m generator --seed 42 --days 3` is the acceptance dataset and the only runtime input (intent A1); "per customer" in the roaming cap means per subscriber token (intent A2); the web page is internal staff only, masking on screen is enough protection (intent A3); bills are produced for the months present in the sample data, one (`2026-03`), and the `YYYY-MM` format generalises (intent A5)
- Assumption: the refusal count over the seed-42 feed is 299 (149 + 75 + 75) because the 149 duplicates are extra events on top of the 14912 base events, while the 75 unknown-plan and 75 negative-quantity anomalies replace base events; rated events are the remaining 14762
- Assumption: stories are sliced one complete capability each (rate/refuse, charging, cap, alerts, bills, pages) rather than one per technical layer, per the factory's slicing rule; `sub_eb75b27455` and `sub_8d4f8d5238` are the feed's heaviest roamers and `sub_8b2e326567` / `sub_576c307511` sit just under and just over the S allowance, so they carry the evidence scenarios