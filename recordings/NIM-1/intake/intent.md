# Nimbus Mobile usage-rating service

## Problem
Nimbus Mobile's network records every data session, call and SMS as a usage event, but nothing turns those events into charges customers can trust. The event feed is messy (duplicates, negative quantities, unknown plans, late events), customers are surprised by out-of-bundle and roaming charges, and billing and customer care cannot share a bill without exposing who the customer is.

## Users
- Billing operations (Dana Okafor's team): rate usage, check refused events, produce monthly bills.
- Customer care: read a masked bill and the alerts a customer received.
- Ops team: look up one subscriber on an internal web page to check the service works.

## Outcome
Every usage event in the feed is either rated against the customer's plan or refused with a reason. Customers get allowance and roaming-cap alerts, each customer gets a monthly bill with a masked token, and one internal page shows a subscriber's usage, alerts and bill.

## Requirements
- Rate home usage against the plan sheet (S, M, L, UNL): the monthly allowance per subscriber, UTC month and type is used first and only the part above it is charged (data per MB with 1 GB = 1024 MB, voice per started second pro rata of the per-minute price, SMS per message), rounded half up to whole cents per charge; UNL data is free.
- Roaming data (any country other than NL) costs 25 cents per MB and never uses the allowance; roaming voice and SMS are rated like home.
- Refuse, with a reason, events with an unknown plan, an unknown type, a quantity below 0, and every repeat of an event_id after the 1st occurrence.
- Rate events in started_at order (UTC, ISO 8601), so a late event uses the allowance in its real time order.
- Alert when home data reaches 80% and 100% of the monthly allowance: once each per subscriber per month, both from one event if it crosses both, never for UNL.
- Cap roaming data at 500 cents per subscriber per UTC day: the crossing charge pays the remainder, later ones are 0, with 1 cap alert per subscriber per day.
- Produce 1 monthly bill per subscriber and month (YYYY-MM) with one line per type (data, voice, sms), the roaming part and the total, in cents.
- Show only the masked token (sub_ + stars + last 4 characters) on bills and in the bill export; the raw token appears 0 times in the export.
- Serve an internal web page on port 8000 by default: an index of subscribers (masked) with counts and the number of refused events, and a page per subscriber with usage after the cap, alerts and the bill for each month.

## Must not change
- The event feed format written by `python -m generator` (data/usage/usage-YYYY-MM-DD.jsonl).
- `product/web.py`: the /healthz route and the `create_app(data_dir)` / `main()` API used by the evidence job.
- Python standard library only in product/; money in integer cents; timestamps as aware UTC datetimes.
- Factory files (CI, prompts, Makefile, factory/) are not part of this change.

## Out of scope
- Invoicing, payment, taxes and currency other than EUR.
- Fair-use limits on UNL data.
- Login or access control on the web page (internal use only for now).
- Sending alerts to customers (SMS/e-mail delivery); the service only produces them.

## Success measures
- On `python -m generator --seed 42 --days 3`, refused events equal the injected duplicates, negative quantities and unknown plans in ground-truth.json.
- No bill export contains a raw subscriber token.
- No subscriber pays more than 500 cents of roaming data in one UTC day.
- The subscriber page loads for every subscriber in the sample.

## Assumptions
- **A1** Quantities arrive in the event's unit (MB, seconds, 1 per SMS) and may be fractional for data.
- **A2** An event belongs entirely to the month and day of its started_at; usage is not split across midnight.
- **A3** The roaming cap applies to rated roaming data charges only; roaming voice and SMS are not capped.
- **A4** Malformed events (missing fields, unreadable timestamp) are refused as malformed rather than stopping the run.

## Open questions
- How should a voice call that starts before midnight UTC on the last day of a month and runs into the next month use the allowance? A2 rates it in the start month until the requester confirms.

## Interview reference
See `interview.md`: interview of Dana Okafor (requester) by Mary (bmad-agent-analyst), recorded 2026-11-26, 9 questions.
