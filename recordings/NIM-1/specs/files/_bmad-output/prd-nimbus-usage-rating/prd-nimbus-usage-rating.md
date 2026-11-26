---
title: "PRD: Nimbus Mobile usage-rating service"
template: prd
version: 1.1.0
description: "Requirements a team builds from, at any altitude."
not_for: "Deciding whether to build (`opportunity`) or writing down why (`brief`); a very simple project (`prd-light`); one feature for a coding agent (`agent-spec`); a regulated or contracted baseline (`srs`); what a business signs for when the builder is a separate party (`brd`)."
status: final
created: "2026-11-26"
updated: "2026-11-26"
---

# PRD: Nimbus Mobile usage-rating service

## Table of Contents

- [Document purpose](#document-purpose) — who this is for; the signed intent it builds on
- [Vision](#vision) — events become money customers can trust
- [Users and journeys](#users-and-journeys) — Dana's billing ops, customer care, ops staff; UJ-1..UJ-3
- [Glossary](#glossary) — usage event, subscriber token, masking, plan, allowance, out-of-bundle, roaming, bill, alert, refusal
- [Features and requirements](#features-and-requirements) — FR-1..FR-8, one checkable result per capability, in build order
- [Rules](#rules) — RULE-1..RULE-7, what every capability must obey
- [Non-goals](#non-goals) — no SMS sending, no fair-use policing, no login
- [MVP scope](#mvp-scope) — the sample feed is the acceptance dataset
- [Success metrics](#success-metrics) — SM-1..SM-3 and their counter-metrics
- [Quality and constraints](#quality-and-constraints) — cent-exact money, standard library only
- [Data and compliance](#data-and-compliance) — masked tokens on bills and screen
- [Open questions](#open-questions) — OQ-1..OQ-2, non-blocking confirmations for Dana

## Document purpose

This PRD gives the build team the requirements for the Nimbus Mobile usage-rating service. It builds on one source: the requester's signed intent, `adlc/1/intent.md` (Dana Okafor, Head of Billing Operations), which is authoritative where the two differ. `briefs/nimbus-rating.md` — Dana's brief with the plan sheet and the event feed description — is context only; the plan sheet it carries is normative because, and only because, the intent's Must-not-change pins it. Sofia (Product Owner) lifts the capabilities below into the initiative's Requirements and the rules into Constraints; nothing here overrides the intent.

## Vision

Nimbus Mobile's network records every data session, call, and SMS as a usage event, but nothing turns those events into money a customer can trust. Out-of-bundle and roaming charges arrive weeks late as one shocking amount, care cannot explain them, and billing operations cannot produce a bill per subscriber. After a heavy roaming day the charges come back as complaints and write-offs — last quarter most roaming bills over €50 were credited back.

The usage-rating service closes that gap. It rates every event against the subscriber's plan (S, M, L, UNL), refuses the malformed ones with exactly one reason, records the alerts that are due (80% and 100% of home data allowance, roaming cap), and produces a monthly bill per subscriber behind a masked token. A small internal web page lets staff list subscribers, drill into one, and see usage, alerts, and bills — so billing, care, and ops can all check the service is working before a single alert reaches a customer.

Why now: the sample event feed exists (`python -m generator --seed 42 --days 3`, 500 subscribers, with injected anomalies), so the service can be built and accepted against real-shaped data instead of slides.

## Users and journeys

- **Billing operations (Dana Okafor's team)** — rate the month's usage, check what was refused and why, produce the monthly bills. Functional job: a complete, cent-exact bill per subscriber; emotional: no surprises on write-offs.
- **Customer care** — read one customer's masked bill and the alerts that customer got, to explain a charge on the phone. Non-user for now: **subscribers** — they receive alerts through the existing SMS gateway later; this service only decides which alerts are due.
- **Ops staff** — check the service is up and rating (the web page's `/healthz` and index).

UJ-1. Dana closes the month without write-offs. Dana, head of billing operations, opens the web page on the first workday of the month. She sees the subscriber index — masked tokens, each with its count of rated events and total refused events. She drills into the subscriber care just called about, sees that subscriber's rated usage, the alerts recorded (kind and time), and the bill for the month: one line per type, the roaming part, the total in cents. She reads the refusal report — counts per reason and the refused event ids — confirms the anomalies are the feed's known bad records, and releases the bills. FR-1 through FR-8 realize the journey.

UJ-2. Care explains a charge in one call. A care agent, on a call about a roaming day, opens the subscriber's page, sees the roaming charges capped at 500 cents for that day and the `ROAMING_CAP` alert recorded, and explains it from the bill instead of escalating. FR-4, FR-5, FR-8.

UJ-3. Ops checks the service is alive. An ops engineer hits `/healthz`, then the index, and sees rated and refused counts that add up to the day's events. FR-8.

## Glossary

- **Usage event** — one recorded data session, call, or SMS: `event_id`, `subscriber`, `plan`, `type` (data|voice|sms), `started_at` (UTC ISO 8601), `country` (ISO 3166 alpha-2), `quantity` (MB for data, seconds for voice, 1 per SMS). Schema fixed; do not change.
- **Subscriber / subscriber token** — the `sub_…` identifier on each event; the unit every allowance, cap, alert, and bill is per.
- **Masking** — on bills and screen, keep the `sub_` prefix and last 4 characters, star the rest (`sub_1a2b3c4d5e` → `sub_******4d5e`), deterministic.
- **Plan** — S, M, L, or UNL; sets the monthly home allowances and out-of-bundle prices (plan sheet in `briefs/nimbus-rating.md`, fixed).
- **Allowance** — the in-bundle quantity per subscriber per UTC calendar month: data (S 2 GB, M 10 GB, L 30 GB, UNL unlimited; 1 GB = 1024 MB), voice (S 100, M 300, L 1000, UNL 3000 minutes; quantity in seconds), SMS (S 100, M 500, L 1000, UNL 5000; 1 per event).
- **Out-of-bundle** — usage above the allowance, charged per the plan sheet: data S/M €0.02/MB, L €0.01/MB (UNL home data never charged); voice per started second, pro rata of S €0.20/min, M €0.15, L/UNL €0.10; SMS per event at S €0.10, M €0.08, L/UNL €0.05.
- **Roaming** — a data event with country other than NL: €0.25/MB, never out of the bundle allowance, capped at 500 cents per subscriber token per UTC day. Only data roams: voice and SMS rate the same whatever the country.
- **Refusal** — an event not rated, with exactly one of four reasons: unknown plan, unknown event type, negative quantity, duplicate event_id (every repeat of an event_id after its first occurrence).
- **Alert** — a due notification recorded with subscriber, kind, and crossing time: `ALLOWANCE_80`, `ALLOWANCE_100` (home data, once per subscriber per UTC month), `ROAMING_CAP` (once per subscriber per UTC day).
- **Bill** — one per subscriber per UTC calendar month (`YYYY-MM`): one line per type (data, voice, SMS) with charged cents, the roaming part (the capped roaming data charges) separately, and the total in cents; in-bundle usage gets no line.
- **Money** — integer euro cents everywhere; every individual charge (one event's charge of one type) rounded half up to whole cents.

## Features and requirements

In build order; each capability is a likely epic.

- **Rate every event — or refuse it, never drop it.**
  - FR-1: Billing operations can feed every usage event from the sample data (`data/usage/usage-YYYY-MM-DD.jsonl`) and get a rating against the event's subscriber plan, or a refusal with exactly one of the four reasons — never a silent drop. Events are rated in `started_at` order using the allowance at the event's real time; late events are never refused and there is no arrival cutoff. Check: over the seed-42 3-day feed, rated + refused = total events, and the refused count equals the anomalies in `data/usage/ground-truth.json` (late events rated, not refused).
- **Report the refusals.**
  - FR-2: Billing operations can see, per run, a count for each of the 4 refusal reasons plus the list of refused event ids. Check: the 4 counts and the refused ids are visible to the team; nothing refused is hidden.
- **Charge out-of-bundle usage per the plan sheet.**
  - FR-3: The service can charge usage above each allowance at the plan's out-of-bundle prices (data S/M €0.02/MB, L €0.01/MB; voice per started second pro rata of the per-minute price; SMS per event), with every individual charge rounded half up to whole cents. Check: an M subscriber with 10 GB used and then a 300 MB session charges exactly 600 cents for that session.
- **Cap roaming data charges.**
  - FR-4: The service can charge roaming data at €0.25/MB, never against the bundle allowance, capped at exactly 500 cents per subscriber token per UTC day — the session that crosses the cap pays only what is left, later roaming data that day charges 0 cents, nothing is refunded later. Check: a subscriber roaming in France with 3 GB on one UTC day charges exactly 500 cents of roaming data that day.
- **Record the alerts that are due.**
  - FR-5: The service can record `ALLOWANCE_80` and `ALLOWANCE_100` once per subscriber per UTC month at the first event crossing 80% / 100% of the home data allowance (both at once if one session jumps past both; home data only, never roaming, never UNL), and `ROAMING_CAP` once per subscriber per UTC day when the cap is reached — each with subscriber, kind, and crossing time. Check: the crossing events in the sample feed produce exactly those alerts, once each. Deciding which alerts are due is this service's whole job; sending them is not (see Non-goals).
- **Produce a monthly bill per subscriber.**
  - FR-6: Billing operations can get one bill per subscriber per UTC calendar month present in the data (`YYYY-MM`), with one line per type (data, voice, SMS) of charged cents, the roaming part separately, and the total in cents; in-bundle usage is not charged and gets no line. Check: every one of the 500 subscribers has a bill for each month present in the sample data.
- **Mask the subscriber on every bill and screen.**
  - FR-7: Anyone reading a bill or the web page can verify the subscriber is masked (`sub_` prefix and last 4 characters kept, rest starred, deterministic), and the raw token never appears in the bill export — on the web page only in the address. Check: `sub_1a2b3c4d5e` renders as `sub_******4d5e` wherever it lands.
- **Show it on an internal web page.**
  - FR-8: Ops and care can open a small internal web view (port 8000 by default, `/healthz` live) that lists the subscribers in the sample data, masked, each with its number of rated events and total refused events, each linking to a subscriber page showing rated usage (after the roaming cap), the alerts, and the bill for each month present. Check: the index and subscriber pages render for the sample feed, and `/healthz` responds.

## Rules

- RULE-1: Money is integer euro cents everywhere (`*_cents`); never floats; every individual charge is rounded half up to whole cents (0.5 cent becomes 1 cent).
- RULE-2: Timestamps are timezone-aware UTC; days and months are UTC calendar days and months.
- RULE-3: No event is ever dropped silently or refused without exactly one of the four reasons; late events are rated in `started_at` order, never refused, with no arrival cutoff.
- RULE-4: The usage event schema and the plan sheet (allowances, out-of-bundle prices, roaming €0.25/MB) are fixed — the service rates against them, never changes them.
- RULE-5: `product/` is standard-library-only Python 3.11 with type hints on public functions; no new dependencies, no network calls, no keys or tokens in code.
- RULE-6: `product/web.py` keeps `/healthz`, `create_app(data_dir)`, and `main()`.
- RULE-7: Subscriber tokens are masked (`sub_` prefix and last 4 kept, rest starred) on every bill and on screen; the raw token appears on the web page only in the address, never in the bill export.

## Non-goals

- Sending alerts through the SMS gateway — this service decides which alerts are due, nothing more.
- Fair-use enforcement for UNL data — unlimited means never charged, never alerted.
- Any cutoff for late events beyond rating them in `started_at` order.
- Login or authentication for the web page, and any customer-facing channel — it is internal staff only.
- Changing the event feed, the generator, or the plan sheet.

## MVP scope

In scope: rating and refusal of the sample feed (FR-1, FR-2), out-of-bundle charging (FR-3), the roaming cap (FR-4), alerts (FR-5), monthly bills with masking (FR-6, FR-7), and the internal web view (FR-8), all against the seed-42 3-day feed of 500 subscribers. The sample feed is the acceptance dataset (intent A1); "per customer" in the roaming cap means per subscriber token (A2); the web page is internal staff only, masking on screen is enough protection (A3); a short detail text on each alert is nice to have, not required — kind, subscriber, time are (A4); bills are produced for the months present in the sample data, and the format generalises (A5).

Out of scope, with reasons: SMS gateway integration (the gateway exists and decides delivery later); fair-use policing (business decision, not requested); auth (internal tool, A3). Nothing is deferred to a later release.

## Success metrics

- SM-1: Every event from the seed-42 3-day feed is rated or refused — currently 0% rated (no service exists), target 100% with the refused count equal to the ground-truth anomalies except late events. Validates FR-1, FR-2. Counter-metric: refusal rate on well-formed events — the service is not refusing its way to completeness (unknown-plan refusals match the feed's injected anomalies, nothing else).
- SM-2: Money is cent-exact on the intent's named scenarios (the M subscriber's 300 MB session → 600 cents with an `ALLOWANCE_100` alert; the France 3 GB day → exactly 500 cents), no tolerance. Validates FR-3, FR-4, FR-5. Counter-metric: overcharging — spot-checked bills must not exceed the plan sheet's prices.
- SM-3: `python -m pytest tests/unit` passes and lint is clean on changed files. Validates RULE-5 and the story gate. Counter-metric: gate edits — no test is skipped or deleted to pass (protected by the factory's gates).

Runtime is not a concern for 3 days of data; a few seconds is fine (intent).

## Quality and constraints

- Cent-exact money everywhere (RULE-1): a half-cent error anywhere is a defect, not a tolerance issue. Protects the customer's trust in the bill.
- Standard library only in `product/`, no network calls at runtime (RULE-5): protects ops — no dependency or endpoint to break in an internal tool.
- Runtime of a few seconds for the 3-day feed is acceptable; no SLO is set.

## Data and compliance

The service reads the sample usage events (subscriber tokens are personal identifiers) and renders them on an internal page. Protection is masking: RULE-7 on every bill and screen; the raw token appears only in the web page's address, never in the bill export (intent). No login is added (A3, Non-goals); no data leaves the machine — no network calls (RULE-5).

## Open questions

None blocking. The intent answers its own open questions (assumptions A1–A5; open questions: none). Two judgement calls to confirm as the work lands, both non-blocking:

- OQ-1: Whether the alert records need a short detail text (A4 says nice to have). Owner: Dana; needed by the alerts story at the latest; blocks nothing — kind, subscriber, crossing time are required and detail text may be added.
- OQ-2: Whether care needs the refusal reasons visible on the subscriber page or only in the refusal report. Owner: Dana; the intent asks for the report (FR-2) and the index shows per-subscriber refused totals. Blocks nothing; a later story can add it if care asks.