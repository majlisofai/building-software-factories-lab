# Intake interview — Nimbus Mobile usage-rating service

2026-11-26. Mary (Business Analyst) interviewing the requester. Brief: `briefs/nimbus-rating.md`.

**Q1 (Mary):** Today, before this service exists, what actually goes wrong — what is the single cost or failure that hurts Nimbus most? Bills that are wrong, customers surprised by out-of-bundle charges, staff unable to answer "why was I charged this?", or something else?

**A1 (requester):** Customers being surprised. Today we cannot rate usage at all, so out-of-bundle and roaming charges arrive weeks late as one shocking amount, and care cannot explain them. The biggest cost is complaints and write-offs after a heavy roaming day: last quarter we credited back most roaming bills over EUR 50.

**Q2 (Mary):** Who exactly will use this service day to day? Is it billing operations and customer care only, or do subscribers themselves ever see the alerts and bill through some channel (app, SMS, email), or is this purely an internal back-office service for staff?

**A2 (requester):** Internal staff only for now: billing operations (my team) rate usage, check what was refused and produce the monthly bills; customer care reads a customer's masked bill and the alerts they got; the ops team uses the lookup page to check the service works. Customers receive the alerts through our existing SMS gateway later, but sending them is not part of this service: it only decides which alerts are due.

**Q3 (Mary):** When this service is finished, what must be observably true — walk me through one concrete end-to-end check Dana's team would perform to say "yes, this works"? What numbers, tolerances, and timing make it pass?

**A3 (requester):** Take the sample feed from make generate (seed 42, 3 days, 500 subscribers). Every event is either rated or refused with a reason, and the refused count equals the anomalies in ground-truth.json except late events, which are rated in time order. For one M subscriber with 10 GB used and then a 300 MB session, the bill charges exactly 300 MB at 2 cents = 600 cents and an ALLOWANCE_100 alert exists. For a subscriber roaming in France with 3 GB on one UTC day, roaming data on that day is exactly 500 cents. Money must be exact to the cent: no tolerance. Timing is not a concern for 3 days of data; a few seconds is fine.

**Q4 (Mary):** What exactly does one bill line look like — per customer per UTC calendar month, I assume — and what does "masked subscriber token" mean concretely? Is it a deterministic pseudonym (so care can look up the same customer across months) that hides the subscriber ID we use in events, and must the bill show a breakdown by bundle vs out-of-bundle vs roaming, or just totals?

**A4 (requester):** One bill per subscriber per UTC calendar month (YYYY-MM). Masked means: keep the sub_ prefix and the last 4 characters of the token and replace the rest with stars, for example sub_1a2b3c4d5e becomes sub_******4d5e. That is deterministic, so care can match months, and the raw token must never appear in the bill export. The bill shows one line per type (data, voice, SMS) with the charged cents, the roaming part separately, and the total in cents. Usage inside the bundle is not charged, so it does not need its own line.

**Q5 (Mary):** The alerts: warn at 80% and 100% of the home data allowance — once per subscriber per month at each threshold (first time crossed), or every time an event crosses? What does an alert look like: just a type like ALLOWANCE_80, or type + message + the usage/allowance values at that moment? And confirm: alerts apply to home data only, never roaming?

**A5 (requester):** Once per subscriber per month at each threshold, the first time it is crossed; if one session jumps past both, both alerts are due at that session's time. Home data only, never roaming, and never for UNL. An alert is the subscriber, the kind (ALLOWANCE_80, ALLOWANCE_100, and ROAMING_CAP for the cap) and the time of the event that crossed it; a short detail text is nice to have. The roaming cap alert is due once per subscriber per UTC day when the cap is reached.

**Q6 (Mary):** The messy feed: duplicates, negative quantities, unknown plans, and late events. Which does the service refuse (exclude from rating and record with a reason), and which does it accept and handle? Duplicates by event_id dropped silently or refused with a reason? And late events — I understand those are not refused but rated in time order; is that right, and is there any cutoff at all beyond the month boundary?

**A6 (requester):** Refuse with a reason, never silently: unknown plan, unknown event type, negative quantity, and every repeat of an event_id after its first occurrence (reason: duplicate event_id). Late events are not refused: they are rated in started_at order, so they use the allowance at their real time. No cutoff for now; the sample feed covers 3 days in one month. We need a count of refused events per reason, and the list of refused event ids.

**Q7 (Mary):** Voice and SMS: confirm the monthly bill rates voice seconds → minutes and SMS at quantity 1 per event, and out-of-bundle voice/SMS charges accumulate on the bill the same way data does — anything special there, like rounding seconds to minutes, or fractional minute charges?

**A7 (requester):** Voice quantity is in seconds. The allowance is in minutes, so 100 minutes = 6000 seconds of allowance. Above the allowance we charge per started second, pro rata of the per-minute price (20 cents per minute = 1/3 cent per second), and round each charge half up to whole cents. SMS is 1 per event. Data: 1 GB = 1024 MB, price per MB, each charge rounded half up to whole cents. All of it accumulates on the bill the same way as data.

**Q8 (Mary):** The lookup web page: what must it show when staff look up one subscriber — their rated usage per type, alerts, and bill for the month in one view? Anything beyond that (multiple months, filtering, a list of all subscribers)? And masked or unmasked on this internal page?

**A8 (requester):** Internal, no login for now. An index page that lists the subscribers in the sample data (shown masked) with their number of rated events, plus the total number of refused events; each one links to a subscriber page. The subscriber page shows their rated usage (after the roaming cap), the alerts they got, and the bill for each month present. Masked everywhere on screen; the raw token only appears in the page address. It runs on port 8000 by default.

**Q9 (Mary):** Two boundary questions. First: UNL's "unlimited (fair use)" home data — never out of bundle and never alerts, or is there a fair-use ceiling after which we charge or warn? Second: the €5 roaming cap is per customer per UTC day — confirm "per customer" means per subscriber token, and that the cap means rated roaming data charges for that day are capped at €5.00 (500 cents), with the excess simply not charged, never refunded later?

**A9 (requester):** UNL home data is never charged and never alerts; fair use is out of scope for this service. The cap is per subscriber token per UTC day, at exactly 500 cents of roaming data charges: the session that crosses it pays only what is left, later roaming data that day is 0 cents, and nothing is refunded later. Please write the intent now.