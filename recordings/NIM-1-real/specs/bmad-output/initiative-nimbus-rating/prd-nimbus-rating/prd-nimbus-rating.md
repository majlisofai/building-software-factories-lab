---
title: "Nimbus Mobile usage-rating service PRD"
template: prd
version: 1.1.0
status: final
created: "2026-11-26"
updated: "2026-11-26"
---

# Nimbus Mobile usage-rating service

## Table of Contents

- [Document purpose](#document-purpose) — who reads this, and the signed inputs it stands on
- [Vision](#vision) — why rating usage is worth building now
- [Users and journeys](#users-and-journeys) — billing ops, customer care, ops staff
- [Glossary](#glossary) — event, plan, allowance, refusal, alert, bill, masked token
- [Features and requirements](#features-and-requirements) — intake and refusal, rating, roaming cap, alerts, bills, web view (FR-1…FR-16)
- [Rules](#rules) — schema, plan sheet, UTC, integer cents, stdlib (RULE-1…RULE-8)
- [Non-goals](#non-goals) — no gateway sending, no fair use, no auth
- [MVP scope](#mvp-scope) — the seed-42 sample feed, one month
- [Success metrics](#success-metrics) — every event accounted for, exact cents (SM-1…SM-5)
- [Quality and constraints](#quality-and-constraints) — exactness, runtime, masking
- [Stakeholders, risks and rollout](#stakeholders-risks-and-rollout) — Dana's team, care, ops
- [Integrations and operations](#integrations-and-operations) — the event feed, the SMS gateway boundary
- [Data and compliance](#data-and-compliance) — masked tokens, raw token never exported
- [Decisions](#decisions) — deterministic mask, closed refusal set, time-order rating
- [Open questions](#open-questions) — OQ-1 refusal precedence
- [Assumptions](#assumptions) — charge granularity, roaming voice/SMS, first occurrence

## Document purpose

Requirements the team builds the rating service from. It stands on the requester's signed intent
`adlc/1/intent.md` (Dana Okafor, Head of Billing Operations, GitLab issue #1), which is the source of
every requirement here; `briefs/nimbus-rating.md` and the intake interview `intake/interview.md`
(2026-11-26) are its background. Sofia's initiative ticket lifts the capabilities below into
Requirements and the rules into Constraints, citing the ids here. The PRD is revisited after each
epic lands: what was learned retires assumptions and open questions through an Update.

## Vision

Nimbus Mobile cannot rate usage today. Every data session, call and SMS lands as a usage event, but
nothing turns those events into money customers can trust: out-of-bundle and roaming charges arrive
weeks late as one shocking amount, customer care cannot explain them, and billing operations cannot
produce a bill per subscriber. The biggest cost is complaints and write-offs after a heavy roaming
day — last quarter most roaming bills over €50 were credited back.

This service rates every event against its subscriber's plan, or refuses it with a reason nothing
hides. It warns at 80% and 100% of the home data allowance so nobody is surprised, caps roaming data
charges at exactly €5 per subscriber per UTC day, and produces one monthly bill per subscriber
behind a masked token that billing and care can share without exposing who the customer is. A small
internal web page lets staff look up a subscriber and see usage, alerts and bill, so the service can
be checked working. Subscribers receive the alerts through the existing SMS gateway later; this
service only decides which alerts are due.

## Users and journeys

Internal back-office service; three staff audiences, no consumer surface in this version.
Subscribers are the beneficiaries (legible bills, warnings before surprises) but never its users.

- **Billing operations (Dana Okafor's team)** rate usage, check what was refused and why, produce
  the monthly bills.
- **Customer care** read a customer's masked bill and the alerts that customer got, to answer
  "why was I charged this?".
- **Ops staff** use the lookup web page to check the service works.

**UJ-1.** Dana closes the month. Dana, head of billing operations, has the sample feed generated
(`--seed 42 --days 3`, 500 subscribers) in `data/usage/`. She runs the service, opens the web index
on port 8000, sees every subscriber listed masked with rated-event counts and the total refused
events, checks the refused counts per reason against `ground-truth.json`, and has a bill for every
subscriber for the month. Value landed when the refused count equals the injected anomalies except
late events, and no event is missing.

**UJ-2.** A care agent explains a bill. A customer calls about a heavy roaming day. The agent opens
the subscriber page for the customer's masked token, sees the day's roaming charges capped at 500
cents, the `ROAMING_CAP` alert at the crossing time, and the bill's roaming part matching the total.
Value landed when the agent can read the charge, the alert and the bill in one place, with the raw
token never on screen.

**UJ-3.** Ops checks the service is alive. An ops engineer hits `/healthz`, then the index, then one
subscriber page, and sees current usage, alerts and the month's bill. Failure: `/healthz` is gone
or the index is empty — the check fails.

## Glossary

- **Usage event** — one recorded session/call/SMS: `event_id`, `subscriber`, `plan`, `type`
  (data|voice|sms), `started_at` (UTC ISO 8601), `country` (ISO 3166 alpha-2), `quantity` (MB,
  seconds, or 1 per SMS). Schema fixed by `briefs/nimbus-rating.md`/`generator`; never changed.
- **Plan** — S, M, L or UNL, with monthly allowances and out-of-bundle prices from the plan sheet.
- **Allowance** — per subscriber per UTC calendar month: home data (S 2 GB, M 10 GB, L 30 GB, UNL
  unlimited), voice minutes (100/300/1000/3000), SMS count (100/500/1000/5000).
- **Roaming** — any usage event whose country is other than NL. Roaming data never comes out of the
  bundle.
- **Rated event** — an event charged against its plan's allowance or out-of-bundle prices.
- **Refused event** — an event excluded from rating with exactly one reason: unknown plan, unknown
  event type, negative quantity, or duplicate event_id (every repeat of an event_id after its first
  occurrence). Never dropped silently.
- **Alert** — a due warning: `ALLOWANCE_80`, `ALLOWANCE_100` (home data thresholds) or
  `ROAMING_CAP`; recorded as subscriber, kind, crossing time.
- **Roaming cap** — roaming data charges capped at exactly 500 cents per subscriber token per UTC
  day; the session that crosses pays only what is left, later roaming data that day is 0 cents.
- **Bill** — one per subscriber per UTC calendar month (`YYYY-MM`): one line per type (data, voice,
  SMS) with charged cents, the roaming part separately, and the total in cents. In-bundle usage is
  not charged and gets no line.
- **Masked token** — the subscriber token with the `sub_` prefix and last 4 characters kept, the
  rest starred (`sub_1a2b3c4d5e` → `sub_******4d5e`), deterministic.
- **Sample feed** — the acceptance dataset from `python -m generator --seed 42 --days 3`, read from
  `data/usage/usage-YYYY-MM-DD.jsonl`, with `data/usage/ground-truth.json` listing the injected
  anomalies.

## Features and requirements

Ordered by dependency: intake before rating, rating before alerts and bills, everything before the
web view that shows it. Each feature is a likely epic.

### F1 Event intake and refusal

The messy feed is handled first, so nothing disappears. Realizes UJ-1.

- **FR-1** The service can rate every usage event in the sample feed against its subscriber's plan,
  or refuse it with exactly one of four reasons — unknown plan, unknown event type, negative
  quantity, duplicate event_id — and never drop an event silently.
- **FR-2** Billing operations can see the refused events as a count for each of the 4 reasons plus
  the list of refused event ids.
- **FR-3** The service can rate late events — in `started_at` order, using the allowance at the
  event's real time, with no arrival cutoff; late events are never refused.

### F2 Rating against the plan

Money customers can trust. Realizes UJ-1 and UJ-2.

- **FR-4** The service can charge out-of-bundle home data at the plan's per-MB price (S/M €0.02/MB,
  L €0.01/MB; UNL home data never charged) against the monthly home allowance (S 2 GB, M 10 GB,
  L 30 GB, UNL unlimited; 1 GB = 1024 MB).
- **FR-5** The service can charge voice above the monthly minute allowance (S 100, M 300, L 1000,
  UNL 3000 minutes; quantity in seconds, 100 min = 6000 s) per started second, pro rata of the
  per-minute price (S €0.20/min, M €0.15, L/UNL €0.10).
- **FR-6** The service can charge SMS above the monthly allowance (S 100, M 500, L 1000, UNL 5000;
  1 per event) at the plan's out-of-bundle price (S €0.10, M €0.08, L/UNL €0.05).
- **FR-7** The service can round every individual charge — one event's charge, its out-of-bundle
  quantity times its price — half up to whole cents (0.5 cent becomes 1 cent).

### F3 Roaming cap

The write-off driver, capped. Realizes UJ-2.

- **FR-8** The service can charge roaming data (country other than NL) at €0.25/MB, never out of the
  bundle allowance. Roaming prices apply to data only: voice and SMS draw their home allowances at
  home prices whatever the country.
- **FR-9** The service can cap roaming data charges at exactly 500 cents per subscriber token per
  UTC day: the session that crosses pays only what is left, later roaming data that day is 0 cents,
  nothing refunded later.

### F4 Alerts

Nobody surprised. Realizes UJ-1 and UJ-2.

- **FR-10** The service can record `ALLOWANCE_80` and `ALLOWANCE_100` alerts once per subscriber
  per UTC month at the first event crossing 80% / 100% of the home data allowance — both due at
  that session's time when one session jumps past both; home data only, never roaming, never UNL.
  A short detail text on each alert is nice to have, not required; the kind, subscriber and crossing
  time are.
- **FR-11** The service can record a `ROAMING_CAP` alert once per subscriber per UTC day when the
  cap is reached.

### F5 Monthly bills

One bill per subscriber a care agent can read. Realizes UJ-1 and UJ-2.

- **FR-12** The service can produce one bill per subscriber per UTC calendar month (`YYYY-MM`): one
  line per type (data, voice, SMS) with charged cents, the roaming part separately, and the total
  in cents, for the months present in the data.
- **FR-13** The service can mask the subscriber token on every bill deterministically, so the raw
  token never appears in the bill export.

### F6 Web view

The check-it-works surface. Realizes UJ-1, UJ-2 and UJ-3.

- **FR-14** Ops staff can open an index of the subscribers in the sample data (masked) with their
  number of rated events plus the total refused events.
- **FR-15** Staff can drill from the index into a subscriber page showing rated usage (after the
  roaming cap), the alerts, and the bill for each month present.
- **FR-16** The web view can run on port 8000 by default with `/healthz`.

## Rules

What everything below must obey, whichever feature it touches.

- **RULE-1** The usage event schema is unchanged: `event_id`, `subscriber`, `plan`, `type`
  data|voice|sms, `started_at` UTC ISO 8601, `country` ISO 3166 alpha-2, `quantity`.
- **RULE-2** The plan sheet is unchanged: allowances and out-of-bundle prices as in
  `briefs/nimbus-rating.md`, roaming data at €0.25/MB.
- **RULE-3** Timestamps are timezone-aware UTC; days and months are UTC calendar days and months.
- **RULE-4** Money is integer euro cents everywhere; never floats for money.
- **RULE-5** Every individual charge is rounded half up to whole cents before it accumulates.
- **RULE-6** No event is dropped silently: rated, or refused with exactly one of the four reasons.
- **RULE-7** Product code is Python 3.11 standard library only; no new dependencies, no network
  calls, no keys in code.
- **RULE-8** `product/web.py` keeps `/healthz`, `create_app(data_dir)` and `main()`.

## Non-goals

- Sending alerts via the SMS gateway: this service decides which alerts are due, nothing more.
- Fair-use enforcement for UNL data: unlimited means never charged, never alerted.
- Any cutoff for late events beyond rating them in `started_at` order.
- Login or authentication for the web page; customer-facing channels.
- Any change to the event schema or the plan sheet.

## MVP scope

In scope: everything in Features and requirements, against the sample feed (`--seed 42 --days 3`,
500 subscribers, one UTC month), with the web view on port 8000.

Out of scope, with reasons: multi-month history beyond the months present in the data (the bill
format is per month, so it generalises later); the SMS gateway integration (a later version);
authentication (internal staff only for now, masking on screen is enough protection); performance
beyond a few seconds for 3 days of data.

The signed intent fixes this scope as a mandate; nothing in it is deferred, and nothing was added.

## Success metrics

- **SM-1** Every event in the sample feed is rated or refused; the refused count equals the
  anomalies in `data/usage/ground-truth.json`, except late events, which are rated in time order.
  Current value: no usage is rated today — nothing turns events into money. Counter-metric: no
  valid event refused — the refusal report must not grow by refusing events the ground truth does
  not name.
- **SM-2** An M subscriber with 10 GB used and then a 300 MB session is charged exactly 300 MB ×
  2 cents = 600 cents, and an `ALLOWANCE_100` alert exists. Counter-metric: in-bundle usage is
  charged 0 cents.
- **SM-3** A subscriber roaming in France with 3 GB on one UTC day is charged exactly 500 cents of
  roaming data that day. Counter-metric: UNL home data is never charged, so the cap never masks a
  home-data bug.
- **SM-4** Money is exact to the cent, no tolerance, on every charge and every bill. Counter-metric:
  nothing is approximated to gain speed — RULE-9 keeps the runtime budget, not the money.
- **SM-5** `python -m pytest tests/unit` passes and lint is clean. Counter-metric: no test is
  skipped, xfailed or deleted to make it pass.

## Quality and constraints

- **RULE-9** Exactness over speed: a few seconds of runtime for 3 days of data is fine; no money
  may be approximated to gain it (protects SM-2…SM-4).
- **RULE-10** The raw subscriber token appears in the web view only in the page address, and never
  in the bill export (protects care's ability to share bills, UJ-2).

## Stakeholders, risks and rollout

Owner: Dana Okafor (billing operations). Customer care and ops are read-only consumers of the web
view. Risks: a wrong rating destroys the trust the service exists to build — mitigated by the
ground-truth check (SM-1) and the exactness measures; a weak mask breaks care's cross-month
matching — mitigated by the deterministic mask (FR-13); a silently dropped event becomes an
unexplainable bill — mitigated by RULE-6. Rollout: the service is adopted when the sample feed
verifies (SM-1…SM-5) and Dana's team can produce the month's bills from it. No external launch
gates; internal adoption is the gate.

## Integrations and operations

Reads the sample feed from `data/usage/usage-YYYY-MM-DD.jsonl` as written by
`python -m generator --seed 42 --days 3`. No other inputs, no network calls. The alert records
(subscriber, kind, crossing time) are the handoff to the existing SMS gateway in a later version;
this service produces them, it does not send them. Runs as `python -m product.web --port 8000
--data data/usage` with `/healthz` for liveness.

## Data and compliance

The subscriber token is the only personal identifier in scope. Every bill and every screen shows it
masked (FR-13, RULE-10); the raw token appears in the web view only in the page address. No
residency, retention or audit obligation is named by the requester; none is invented here.

## Decisions

- Deterministic mask over a random pseudonym: care must match the same customer across months, and
  the signed intent fixes the masking formula.
- A closed set of exactly four refusal reasons over free-text: the refusal report stays comparable
  against `ground-truth.json`.
- Rating in `started_at` order rather than arrival order: late events use the allowance at their
  real time, per the signed intent; no cutoff is added.

## Open questions

- **OQ-1** When one event carries more than one defect (say unknown plan and negative quantity),
  which of the four refusal reasons wins, and does an event refused for one defect still count as
  the first occurrence of its event_id for duplicate detection? Owner: Dana's team; needed before
  the refusal report is compared against any feed beyond the acceptance data. It blocks nothing
  here: the sample feed's anomalies carry one defect each, so it never arises on `--seed 42`.

## Assumptions

- `[ASSUMPTION: MVP scope]` The first version reads only the sample feed files under
  `data/usage/`, not a live feed — from intent A1, kept as the acceptance dataset.
- `[ASSUMPTION: FR-7]` "Every individual charge" is one event's charge: an event's out-of-bundle
  quantity (fractional MB and seconds alike) times its price, rounded half up once per event. The
  intent's per-second pro-rata voice price read per-second would round every second to 0 cents,
  which cannot be what it means.
- `[ASSUMPTION: FR-8]` Roaming pricing and the cap apply to data only; the intent singles out
  roaming data, so voice and SMS draw their home allowances at home prices whatever the country.
- `[ASSUMPTION: OQ-1]` Every repeat of an event_id after its first occurrence in rating order is a
  duplicate, whatever the first occurrence's fate; on the acceptance data the two readings agree.
