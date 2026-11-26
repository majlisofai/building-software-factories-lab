# Glossary — Nimbus Mobile usage-rating service

Domain nouns as the PRD (`_bmad-output/prd-nimbus-usage-rating/prd-nimbus-usage-rating.md`) and the
signed intent (`adlc/1/intent.md`) define them; the plan sheet is pinned in
`briefs/nimbus-rating.md`.

- **Usage event** — one recorded data session, call, or SMS: `event_id`, `subscriber`, `plan`,
  `type` (data|voice|sms), `started_at` (UTC ISO 8601), `country` (ISO 3166 alpha-2), `quantity`
  (MB for data, seconds for voice, 1 per SMS). Schema fixed.
- **Subscriber / subscriber token** — the `sub_…` identifier on each event; the unit every
  allowance, cap, alert, and bill is per.
- **Masking** — keep the `sub_` prefix and last 4 characters, star the rest
  (`sub_1a2b3c4d5e` → `sub_******4d5e`), deterministic; the raw token never appears in the bill
  export, on the web page only in the address.
- **Plan** — S, M, L, UNL; sets the monthly home allowances and out-of-bundle prices.
- **Allowance** — the in-bundle quantity per subscriber per UTC calendar month:

| Plan | Data / month | Voice / month | SMS / month | Out of bundle |
|------|--------------|---------------|-------------|---------------|
| S | 2 GB (2048 MB) | 100 min (6000 s) | 100 | data €0.02/MB, voice €0.20/min, SMS €0.10 |
| M | 10 GB (10240 MB) | 300 min | 500 | data €0.02/MB, voice €0.15/min, SMS €0.08 |
| L | 30 GB (30720 MB) | 1000 min | 1000 | data €0.01/MB, voice €0.10/min, SMS €0.05 |
| UNL | unlimited (fair use, out of scope) | 3000 min | 5000 | voice €0.10/min, SMS €0.05; home data never charged |

- **Out-of-bundle** — usage above the allowance, charged per the plan sheet; voice charges per
  started second, pro rata of the per-minute price; 1 GB = 1024 MB.
- **Roaming** — a data event with country other than NL: €0.25/MB, never out of the bundle
  allowance; only data roams — voice and SMS rate the same whatever the country.
- **Refusal** — an event not rated, with exactly one of four reasons: unknown plan, unknown event
  type, negative quantity, duplicate event_id (every repeat of an event_id after its first
  occurrence).
- **Alert** — a due notification recorded with subscriber, kind, and crossing time:
  `ALLOWANCE_80`, `ALLOWANCE_100` (home data, once per subscriber per UTC month), `ROAMING_CAP`
  (once per subscriber per UTC day). Deciding alerts is in scope; sending them is not.
- **Bill** — one per subscriber per UTC calendar month (`YYYY-MM`): one line per type (data,
  voice, SMS) with charged cents, the roaming part separately (the capped roaming data charges),
  and the total in cents; in-bundle usage gets no line.
- **Money** — integer euro cents (`*_cents`); every individual charge (one event's charge of one
  type) is rounded half up to whole cents (0.5 cent becomes 1 cent).