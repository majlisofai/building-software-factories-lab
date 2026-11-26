# Specs: Nimbus Mobile usage-rating service

Source: intent.md

## Requirements

- **R1** Every usage event is rated against its subscriber's plan or refused with exactly one of four reasons — unknown plan, unknown event type, negative quantity, duplicate event_id (every repeat of an event_id after its first occurrence) — and none is dropped silently. (source: intent Requirements 1)
- **R2** Late events are rated in `started_at` order, using the allowance at the event's real time, with no arrival cutoff. (source: intent Requirements 3)
- **R3** Refused events are reported as a count for each of the four reasons plus the list of refused event ids. (source: intent Requirements 2)
- **R4** Out-of-bundle home data is charged per MB (S/M 2 cents, L 1 cent; 1 GB = 1024 MB; UNL home data never charged), each event's charge rounded half up to whole cents. (source: intent Requirements 4, 6)
- **R5** Voice above the monthly allowance (S 100, M 300, L 1000, UNL 3000 minutes; quantity in seconds, 100 min = 6000 s) is charged per started second, pro rata of the per-minute price (S 1/3, M 1/4, L/UNL 1/6 cent per second), each event's charge rounded half up to whole cents. (source: intent Requirements 5, 6)
- **R6** SMS above the monthly allowance (S 100, M 500, L 1000, UNL 5000; 1 per event) is charged at S 10, M 8, L/UNL 5 cents each. (source: intent Requirements 5)
- **R7** `ALLOWANCE_80` and `ALLOWANCE_100` are recorded once per subscriber per UTC month at the first event crossing 80% / 100% of the home data allowance — both at that session's time when one session jumps past both; home data only, never roaming, never UNL. (source: intent Requirements 7)
- **R8** Roaming data (country other than NL) is charged at 25 cents/MB and never comes out of the bundle allowance; roaming prices apply to data only. (source: intent Requirements 9)
- **R9** Roaming data charges are capped at exactly 500 cents per subscriber token per UTC day: the session that crosses pays only what is left, later roaming data that day is 0 cents, nothing refunded later. (source: intent Requirements 9)
- **R10** A `ROAMING_CAP` alert is recorded once per subscriber per UTC day when the cap is reached. (source: intent Requirements 8)
- **R11** One bill per subscriber per UTC calendar month (`YYYY-MM`) has one line per type (data, voice, SMS) with charged cents, the roaming part separately, and the total in cents; in-bundle usage is not charged and gets no line. (source: intent Requirements 10)
- **R12** Every bill shows the masked subscriber token (the `sub_` prefix and last 4 characters kept, the rest starred, e.g. `sub_1a2b3c4d5e` → `sub_******4d5e`), deterministic, and the raw token never appears in the bill export. (source: intent Requirements 11)
- **R13** The web index lists the subscribers in the sample data masked, with their number of rated events plus the total refused events. (source: intent Requirements 12)
- **R14** Each index entry links to a subscriber page showing rated usage (after the roaming cap), the alerts, and the bill for each month present. (source: intent Requirements 12)
- **R15** The web view runs on port 8000 by default and answers `/healthz`. (source: intent Requirements 12)

## Constraints

- The usage event schema is unchanged: `event_id`, `subscriber`, `plan`, `type` data|voice|sms, `started_at` UTC ISO 8601, `country` ISO 3166 alpha-2, `quantity`. (source: intent Must not change 1)
- The plan sheet is unchanged: allowances and out-of-bundle prices as in `briefs/nimbus-rating.md`, roaming data at €0.25/MB. (source: intent Must not change 2)
- Timestamps are timezone-aware UTC; days and months are UTC calendar days and months. (source: intent Must not change 3)
- Money is integer euro cents everywhere, never floats; every individual charge is rounded half up to whole cents (0.5 cent becomes 1 cent). (source: intent Requirements 6)
- Standard library only in `product/`; no new dependencies, no network calls, no keys in code. (source: intent Must not change 4)
- `product/web.py` keeps `/healthz`, `create_app(data_dir)`, and `main()`. (source: intent Must not change 5)

## Done when

- On the seed-42 sample feed, all 15,061 events are rated or refused: 299 refused — 149 `duplicate event_id`, 75 `negative quantity`, 75 `unknown plan`, 0 `unknown event type` — matching `data/usage/ground-truth.json` except its 75 late events, which are rated in `started_at` order.
- An M subscriber with 10 GB used and then a 300 MB session is charged exactly 600 cents for that session, and an `ALLOWANCE_100` alert exists.
- A subscriber's roaming day in France charges exactly 500 cents (`sub_bf40ef395`, 2026-03-02: 499.8 MB over 9 sessions, uncapped 12,495 cents).
- No raw subscriber token appears in the bill export, and the mask is deterministic (`sub_1a2b3c4d5e` → `sub_******4d5e`).
- `python -m pytest tests/unit` passes and lint is clean.

## Boundaries

- Out of scope: sending alerts via the SMS gateway (the service decides which alerts are due, nothing more).
- Out of scope: fair-use enforcement for UNL data (unlimited means never charged, never alerted), and any cutoff for late events beyond rating them in `started_at` order.
- Out of scope: login or authentication for the web page; customer-facing channels.
- Units the work only touches: `data/usage/**` (the generator's output, read only), `product/web.py` (the existing skeleton, extended in place), `tests/unit/**` (each story adds its own).

## Stories

### 1.1 Rate or refuse every event, charging home data

- covers: R1, R2, R3, R4
- verify: Generate the seed-42 sample feed (`python -m generator --seed 42 --days 3`) and run `python -m pytest tests/acceptance/test_story_1_1.py` against the real feed: of the 15,061 events, 14,762 are rated and 299 refused — 149 duplicate event_id, 75 negative quantity, 75 unknown plan, 0 unknown event type — matching `data/usage/ground-truth.json` except its 75 out-of-order events, which are rated at their real `started_at` times; a duplicate event_id is charged once and never consumes allowance; a valid non-NL data event is rated with no charge and no home-allowance use (roaming pricing is story 2.1's); an S subscriber past 2 GB (`sub_95e5d7b875`) is charged only for the over-allowance part of its home data; an M subscriber with 10 GB used and then a 300 MB session is charged exactly 600 cents for that session.
- after: none
- test: tests/acceptance/test_story_1_1.py
- unknown: none

### 1.2 Charge out-of-bundle voice and SMS

- covers: R5, R6
- verify: Run `python -m pytest tests/acceptance/test_story_1_2.py`: an S subscriber whose month includes one 6,100 s call is charged exactly 33 cents for its last 100 s (100 × 1/3 cent, rounded half up once for the event); an S subscriber's 101st SMS charges 10 cents, an M subscriber's 501st 8 cents; in-bundle calls and SMS charge nothing; a UNL subscriber's calls over 3,000 minutes charge at 1/6 cent per second; a call made in France charges the same as one made at home.
- after: 1.1
- test: tests/acceptance/test_story_1_2.py
- unknown: none

### 1.3 Record allowance alerts at 80% and 100%

- covers: R7
- verify: Run `python -m pytest tests/acceptance/test_story_1_3.py` against the seed-42 feed: `sub_95e5d7b875` (S plan) has exactly one `ALLOWANCE_80` and one `ALLOWANCE_100`, both at 2026-03-03T15:08:01Z — the 1,338.53 MB session that jumped past both thresholds from 832.3 MB; `sub_37961d33ba` has exactly one `ALLOWANCE_80` at 2026-03-04T22:05:32Z and no `ALLOWANCE_100` (1,744.6 MB of 2,048); no UNL subscriber and no roaming session has an allowance alert.
- after: 1.1, 1.2
- test: tests/acceptance/test_story_1_3.py
- unknown: none

### 2.1 Cap roaming data at 500 cents a day

- covers: R8, R9, R10
- verify: Run `python -m pytest tests/acceptance/test_story_2_1.py` against the seed-42 feed: `sub_bf40ef3935` (L plan, France) charges exactly 500 cents of roaming data on 2026-03-02 (499.8 MB over 9 sessions, uncapped 12,495 cents) and again on 2026-03-04 (873.7 MB over 9 sessions), each day with one `ROAMING_CAP` alert at the crossing session's time, every session after the crossing at 0 cents, and its 30 GB home allowance untouched; `sub_eb75b27455` (M plan) reaches the cap on each of its three days in ES and its home data stays free.
- after: 1.1
- test: tests/acceptance/test_story_2_1.py
- unknown: none

### 2.2 Produce the monthly masked bill

- covers: R11, R12
- verify: Run `python -m pytest tests/acceptance/test_story_2_2.py` against the seed-42 feed: for 2026-03 every one of the 500 subscribers has one bill; `sub_eb75b27455`'s bill shows a single data line of 1,500 cents with roaming part 1,500 and total 1,500 (three capped roaming days at 500 cents, all home usage in-bundle); `sub_95e5d7b875`'s bill shows its data and voice charges with no in-bundle line; the export masks every token (`sub_eb75b27455` appears only as `sub_******7455`) and searching it for any raw token finds none.
- after: 2.1
- test: tests/acceptance/test_story_2_2.py
- unknown: none

### 3.1 Serve the staff lookup web view

- covers: R13, R14, R15
- verify: Run `python -m product.web --port 8000 --data data/usage`: `/healthz` answers `ok`; the index lists 500 masked subscriber tokens with rated event counts and a total of 299 refused events, and no raw token on screen; following the masked link for `sub_95e5d7b875` shows its `ALLOWANCE_80` and `ALLOWANCE_100` alerts at 2026-03-03T15:08:01Z, its over-allowance home usage, and its 2026-03 bill, with the raw token appearing only in the page address.
- after: 1.3, 2.2
- test: tests/acceptance/test_story_3_1.py
- unknown: none

## Evidence scenarios

- **E1** Every subscriber masked, each with its rated count, and the feed's refusals totalled (R1, R3, R13) — path: `/` — look for: 500 masked tokens like `sub_******7455`, a rated-events count per subscriber, a total of 299 refused events, and no raw token anywhere on the page.
- **E2** A subscriber at 85% of the S-plan data allowance, warned once and not twice (R7) — path: `/subscribers/sub_37961d33ba` — look for: exactly one `ALLOWANCE_80` alert at 2026-03-04T22:05:32Z and no `ALLOWANCE_100` (1,744.6 MB of the 2,048 MB allowance).
- **E3** A subscriber whose single session jumped past both thresholds (R4, R7) — path: `/subscribers/sub_95e5d7b875` — look for: `ALLOWANCE_80` and `ALLOWANCE_100` both recorded at 2026-03-03T15:08:01Z, and a data charge for the over-allowance part of its 2,553.4 MB of home data.
- **E4** A heavy roaming day in France capped at €5, with the sessions after the crossing free (R8, R9, R10) — path: `/subscribers/sub_bf40ef395` — look for: 2026-03-02 roaming data charging exactly 500 cents across 9 sessions with one `ROAMING_CAP` alert that day, the same again on 2026-03-04, and the 30 GB home allowance untouched.
- **E5** A bill whose every cent is roaming, behind a mask (R11, R12) — path: `/subscribers/sub_eb75b27455` — look for: the 2026-03 bill showing one data line of 1,500 cents with the roaming part 1,500 and the total 1,500 (three capped roaming days at 500 cents each, all home usage in-bundle), the page showing `sub_******7455` and never the raw token.

## Notes

- Open question: when one event carries more than one defect (say unknown plan and negative quantity), which of the four refusal reasons wins, and does an event refused for one defect still count as the first occurrence of its event_id? It never arises on the seed-42 feed (its anomalies carry one defect each); any feed beyond the acceptance data waits on the answer.
- Assumption: an individual charge is one event's charge (its out-of-bundle quantity times its price) rounded half up once per event; rounding per second instead would round every voice second to 0 cents.
- Assumption: roaming prices and the daily cap apply to data only; voice and SMS draw their home allowances at home prices whatever the country.
- Assumption: in story 1.1 a valid non-NL data event is rated with no charge and no home-allowance use; story 2.1 prices those events at 25 cents/MB and caps them, so no story ships a "for now" price.
- Assumption: the alert's kind, subscriber and crossing time are the required record; a short detail text is nice to have and not required.
