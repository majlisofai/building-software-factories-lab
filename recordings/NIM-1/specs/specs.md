# Specs: Nimbus Mobile usage-rating service

Source: intent.md

## Requirements
- **R1** Home usage uses the plan's monthly allowance per subscriber, UTC month and type first; only the part above it is charged: data per MB (1 GB = 1024 MB), voice per started second at the per-minute price / 60, SMS per message, each charge rounded half up to whole cents; UNL data is 0 cents. (source: intent Requirements 1)
- **R2** Roaming data (country other than NL) is charged 25 cents per MB and never uses the allowance; roaming voice and SMS are rated like home. (source: intent Requirements 2)
- **R3** Events with an unknown plan, an unknown type or a negative quantity, and every occurrence of an event_id after the first, are rejected with reasons "unknown plan", "unknown type", "negative quantity", "duplicate event_id". (source: intent Requirements 3)
- **R4** Valid events are rated in started_at order, whatever their position in the feed. (source: intent Requirements 4)
- **R5** ALLOWANCE_80 and ALLOWANCE_100 alerts are raised for home data at the started_at of the crossing charge, at most once each per subscriber per UTC month, both from one charge if it crosses both, never for UNL. (source: intent Requirements 5)
- **R6** Roaming data charges per subscriber per UTC day total at most 500 cents: the charge that reaches 500 is reduced to the remainder, later ones are 0, and one ROAMING_CAP alert is raised at that charge's started_at. (source: intent Requirements 6)
- **R7** A monthly bill per subscriber and month has lines data/voice/sms, roaming_cents and total_cents in integer cents, bills sorted by masked token. (source: intent Requirements 7)
- **R8** Bills and the JSON export carry only mask(token) = "sub_" + "*" * (len - 8) + last 4 characters; no raw token appears in the export. (source: intent Requirements 8)
- **R9** The web app lists subscribers of the data dir as masked links to /subscribers/<token> with rated-event counts and the rejected-event count, and each subscriber page shows usage after the roaming cap, alerts and the bill of each month present. (source: intent Requirements 9)

## Constraints
- Event feed format of `python -m generator` is read as is. (source: intent Must not change 1)
- /healthz, `create_app(data_dir)` and `main()` in product/web.py keep working. (source: intent Must not change 2)
- Standard library only in product/, money in int cents, aware UTC datetimes. (source: intent Must not change 3)
- No change to CI, prompts, Makefile or factory/. (source: intent Must not change 4)

## Done when
- `pytest tests/unit tests/acceptance` passes and `ruff check product tests` is clean.
- On `python -m generator --seed 42 --days 3` data, the rejected count equals the injected duplicates + negative quantities + unknown plans in ground-truth.json.
- The bill export contains 0 raw subscriber tokens.
- `python -m product.web --data data/usage` serves / and /subscribers/<token> with status 200 for a listed subscriber.

## Boundaries
- Out of scope: payment, taxes, UNL fair use, login on the web page, delivering alerts to customers.
- Touch point: product/web.py is extended, not replaced.
- Touch point: data/usage/*.jsonl from the generator is the only input.

## Stories
### 1.1 Rate usage events against plans
- covers: R1, R2, R3, R4
- verify: tests/acceptance/test_story_1_1.py rates M-plan data/voice/SMS around the allowance, FR roaming data at 25 c/MB, rejects unknown plan/type and negative quantity with reasons, and rates a late event first
- after: none
- test: tests/acceptance/test_story_1_1.py
### 1.2 Allowance alerts
- covers: R5
- verify: tests/acceptance/test_story_1_2.py checks one ALLOWANCE_80 and one ALLOWANCE_100 on the crossing days for an S subscriber, none for UNL or roaming
- after: 1.1
- test: tests/acceptance/test_story_1_2.py
### 2.1 Roaming daily cap
- covers: R6
- verify: tests/acceptance/test_story_2_1.py caps a DE subscriber at 300/200/0 cents on one day with one ROAMING_CAP alert, and charges the next day again
- after: 1.1
- test: tests/acceptance/test_story_2_1.py
### 2.2 Masked monthly bill
- covers: R7, R8
- verify: tests/acceptance/test_story_2_2.py checks lines, roaming and total for one month, mask("sub_9f8e7d6c5b") == "sub_******6c5b" and no raw token in the export
- after: 2.1
- test: tests/acceptance/test_story_2_2.py
### 3.1 Subscriber web page
- covers: R9
- verify: tests/acceptance/test_story_3_1.py generates seed 42 data, gets / (masked links, rejected count) and one /subscribers/<token> page with a bill
- after: 1.2, 2.2
- test: tests/acceptance/test_story_3_1.py
