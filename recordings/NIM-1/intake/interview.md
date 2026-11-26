# Interview: NIM-1

Analyst: Mary (bmad-agent-analyst). Requester: Dana Okafor, Head of Billing Operations. Recorded answers, 2026-11-26.

**Q1 (Mary):** The plan sheet gives data allowances in GB and prices per MB. How many MB is 1 GB when we count against the allowance?

**A1 (requester):** 1024 MB. Our network reports MB and we have always used 1 GB = 1024 MB, so S is 2048 MB a month.

**Q2 (Mary):** Voice is priced per minute but events carry seconds. How should a call above the allowance be charged?

**A2 (requester):** Per started second, pro rata of the per-minute price. Round half up to whole cents once per charge, not per second.

**Q3 (Mary):** When a customer is abroad, do roaming calls and SMS use the bundle, and what does roaming data cost?

**A3 (requester):** Roaming calls and SMS are rated exactly like home and use the bundle. Roaming data is EUR 0.25 per MB and never comes out of the bundle.

**Q4 (Mary):** The feed has duplicates, negative quantities and unknown plans. What should happen to each?

**A4 (requester):** Refuse them and say why: unknown plan, unknown type, negative quantity. For a repeated event_id the first one counts and every later copy is refused as a duplicate.

**Q5 (Mary):** Which clock decides the month for the allowance and the day for the roaming cap?

**A5 (requester):** UTC for both. The allowance resets at 00:00 UTC on the 1st, the roaming cap at 00:00 UTC every day. An event belongs to the month and day of its started_at.

**Q6 (Mary):** Who gets the 80% and 100% warnings, and how often?

**A6 (requester):** Home data only, at 80% and at 100% of the monthly allowance, once each per customer per month. If one session jumps past both, send both. UNL customers never get them.

**Q7 (Mary):** How should the EUR 5 roaming cap work on the charge that crosses it?

**A7 (requester):** Total roaming data per customer per UTC day never goes above 500 cents. The session that crosses it pays what is left, later sessions that day are free, and the customer gets one cap notice that day.

**Q8 (Mary):** What may billing and customer care see of the subscriber on the bill?

**A8 (requester):** Only the masked token: keep sub_ and the last 4 characters, stars in between, e.g. sub_******4d5e. The raw token must not appear anywhere in the bill export.

**Q9 (Mary):** What does the lookup page need, and who uses it?

**A9 (requester):** Our ops team, internal only, no login for now. A list of subscribers in the sample data with counts and how many events were refused, and one page per subscriber with usage, alerts and the monthly bill.

