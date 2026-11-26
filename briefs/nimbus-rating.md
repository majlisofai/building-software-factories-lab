# Brief: Nimbus Mobile usage-rating service

From: Dana Okafor, Head of Billing Operations, Nimbus Mobile (fictional operator)

Our network writes every data session, call, and SMS as a usage event, but nothing turns those
events into money our customers can trust. We want a new usage-rating service. It rates usage
events against the customer's plan (S, M, L, UNL), warns customers when their home data reaches
80% and 100% of the monthly allowance so nobody is surprised by out-of-bundle charges, caps
roaming data charges at €5 per customer per UTC day, and produces a monthly bill per customer
that billing and customer care can share without exposing who the customer is (masked
subscriber token). We also want a small web page where we can look up one subscriber and see
their usage, alerts, and bill, so we can check the service is working. The event feed is messy
(duplicates, negative quantities, unknown plans, late events), and we need to see what the
service refused and why.

## Attached: current plan sheet

| Plan | Data / month | Voice / month | SMS / month | Out of bundle |
|------|--------------|---------------|-------------|---------------|
| S | 2 GB | 100 min | 100 | data €0.02/MB, voice €0.20/min, SMS €0.10 |
| M | 10 GB | 300 min | 500 | data €0.02/MB, voice €0.15/min, SMS €0.08 |
| L | 30 GB | 1000 min | 1000 | data €0.01/MB, voice €0.10/min, SMS €0.05 |
| UNL | unlimited (fair use) | 3000 min | 5000 | voice €0.10/min, SMS €0.05 |

Roaming data (any country other than NL) is €0.25/MB and never comes out of the bundle.

## Attached: event feed

Sample events come from `make generate` (`data/usage/usage-YYYY-MM-DD.jsonl`, one JSON object
per line: `event_id`, `subscriber`, `plan`, `type` data|voice|sms, `started_at` UTC ISO 8601,
`country` ISO 3166 alpha-2, `quantity` MB, seconds, or 1 per SMS). `data/usage/ground-truth.json`
lists the anomalies injected into the sample.
