# Nimbus Mobile usage-rating service

## Problem

Nimbus Mobile cannot rate usage today. Every data session, call, and SMS lands as a usage event, but
nothing turns those events into money customers can trust: out-of-bundle and roaming charges arrive
weeks late as one shocking amount, customer care cannot explain them, and billing operations cannot
produce a bill per subscriber. The biggest cost is complaints and write-offs after a heavy roaming
day — last quarter most roaming bills over €50 were credited back.

## Users

- **Billing operations (Dana Okafor's team)** — rate usage, check what was refused and why, produce
  the monthly bills.
- **Customer care** — read a customer's masked bill and the alerts that customer got.
- **Ops staff** — use the lookup web page to check the service works.

Subscribers receive the alerts through the existing SMS gateway later; this service only decides
which alerts are due, it does not send them.

## Outcome

Given the sample event feed (`python -m generator --seed 42 --days 3`, 500 subscribers), every event
is either rated against its subscriber's plan or refused with a reason. Each subscriber gets a
monthly bill (per UTC calendar month `YYYY-MM`) with charged cents per type, the roaming part, and
the total, behind a masked subscriber token. Alerts (80%, 100% home-data allowance, roaming cap) are
recorded with the subscriber, the kind, and the crossing time. A small internal web page (port 8000)
lets staff list subscribers masked, drill into one, and see usage, alerts, and bills.

## Requirements

- Rate every usage event against the subscriber's plan (S, M, L, UNL), or refuse it with exactly one
  of four reasons: **unknown plan**, **unknown event type**, **negative quantity**, **duplicate
  event_id** (every repeat of an event_id after its first occurrence). Never drop silently.
- Report refused events as a count for each of the 4 reasons plus the list of refused event ids.
- Late events are **never** refused: rate in `started_at` order, using the allowance at the event's
  real time. No arrival cutoff.
- Home data allowance per month: S 2 GB, M 10 GB, L 30 GB, UNL unlimited; 1 GB = 1024 MB. Out-of-bundle
  data price: S/M €0.02/MB, L €0.01/MB; UNL home data is never charged.
- Voice allowance per month: S 100, M 300, L 1000, UNL 3000 minutes (quantity in seconds; 100 min =
  6000 s). Above allowance, charge per started second, pro rata of the per-minute price (S €0.20/min
  = 1/3 cent per second; M €0.15, L/UNL €0.10). SMS: 1 per event; allowance S 100, M 500, L 1000,
  UNL 5000; out-of-bundle SMS S €0.10, M €0.08, L/UNL €0.05.
- Every individual charge is rounded half up to whole cents (0.5 cent becomes 1 cent); money is integer
  euro cents everywhere.
- Alerts `ALLOWANCE_80` and `ALLOWANCE_100`: once per subscriber per UTC month at the first event
  crossing 80% / 100% of home data allowance; if one session jumps past both, both are due at that
  session's time. Home data only — never roaming, never UNL.
- Alert `ROAMING_CAP`: once per subscriber per UTC day when the cap is reached.
- Roaming data (country other than NL): €0.25/MB, never out of the bundle allowance; charges capped
  at exactly 500 cents per subscriber token per UTC day — the session that crosses pays only what is
  left, later roaming data that day is 0 cents, nothing refunded later.
- One bill per subscriber per UTC calendar month (`YYYY-MM`): one line per type (data, voice, SMS)
  with charged cents, the roaming part separately, and the total in cents. In-bundle usage is not
  charged and gets no line.
- Masked subscriber token on every bill and on screen: keep the `sub_` prefix and last 4 characters,
  star the rest (`sub_1a2b3c4d5e` → `sub_******4d5e`), deterministic; the raw token never appears in
  the bill export, and on the web page only in the address.
- Web view: an index of the subscribers in the sample data (masked) with their number of rated events
  plus the total refused events, each linking to a subscriber page showing rated usage (after the
  roaming cap), the alerts, and the bill for each month present. Runs on port 8000 by default with
  `/healthz`.

## Must not change

- The usage event schema (`event_id`, `subscriber`, `plan`, `type` data|voice|sms, `started_at` UTC
  ISO 8601, `country` ISO 3166 alpha-2, `quantity`) — as in `briefs/nimbus-rating.md` / `generator`.
- The plan sheet: allowances and out-of-bundle prices, and roaming data at €0.25/MB.
- Timestamps are timezone-aware UTC; days and months are UTC calendar days and months.
- Standard library only in `product/`; no new dependencies, no network calls, no keys in code.
- `product/web.py` keeps `/healthz`, `create_app(data_dir)`, and `main()`.

## Out of scope

- Sending alerts via the SMS gateway (this service decides which alerts are due, nothing more).
- Fair-use enforcement for UNL data (unlimited means never charged, never alerted).
- Any cutoff for late events beyond rating them in `started_at` order.
- Login or authentication for the web page; customer-facing channels.

## Success measures

Against the sample feed (`--seed 42 --days 3`, 500 subscribers):

- Every event is rated or refused; the refused count equals the anomalies in `data/usage/ground-truth.json`,
  except late events, which are rated in time order.
- An M subscriber with 10 GB used and then a 300 MB session: that session charges exactly 300 MB ×
  2 cents = 600 cents, and an `ALLOWANCE_100` alert exists.
- A subscriber roaming in France with 3 GB on one UTC day: that day's roaming data charges are
  exactly 500 cents.
- Money is exact to the cent, no tolerance. Runtime is not a concern for 3 days of data; a few
  seconds is fine.
- `python -m pytest tests/unit` passes and lint is clean.

## Assumptions

- **A1** The sample feed from `python -m generator --seed 42 --days 3` (500 subscribers) is the
  acceptance dataset; the service reads its events from `data/usage/usage-YYYY-MM-DD.jsonl`.
- **A2** "Per customer" in the roaming cap means per subscriber token.
- **A3** The web page is internal staff only for now; masking on screen is enough protection.
- **A4** A short detail text on each alert is nice to have, not required (kind, subscriber, time are).
- **A5** Bills are produced for the months present in the sample data (one month); the format is per
  month so it generalises.

## Open questions

None.

## Interview reference

2026-11-26 — requester (Dana Okafor, Head of Billing Operations) interviewed by Mary, Business Analyst; full transcript in
`intake/interview.md`.