# Plan review: #1

Verdict: revise
Reviewer: bmad-review (adversarial, edge case), fresh session

## Findings
- [R7] (high) The billing task builds bills "for every (subscriber, month) in `result.rated`", so a subscriber whose events in a month were all refused gets no bill for a month present in the data; R7 asks for one bill per subscriber per month present, and architecture D3 adds `RefusalReport.records` precisely so refusal months reach billing without a feed re-read — plans/3.1.md, Tasks & Acceptance (`product/billing.py`) and I/O & Edge-Case Matrix (no refused-only month)
- [R8] (high) The "Unknown page" row keeps the skeleton's 404 page unchanged, and that page prints the requested path: `/subscribers/<token>` for a token not in the feed (a mistyped or stale link) puts the raw token on screen, while R8 allows it only in the address — plans/3.2.md, I/O & Edge-Case Matrix (Unknown page)
- [R3] (medium) The clean-feed row describes the refused ids as "the ground-truth anomaly union", a set, but the report's `event_ids` holds one entry per refused event: an event_id seen three times is rated once and listed twice. No unit test has a third copy, so a build that refuses only the second occurrence would pass — plans/1.1.md, I/O & Edge-Case Matrix (Clean feed, Duplicate) and the `tests/unit/test_rating.py` task
- [R1] (medium) Nothing says what happens to a repeat whose first occurrence was itself refused (a negative quantity, then the same event_id with a valid quantity); R1 makes every repeat after the first occurrence a duplicate, so the valid copy must be refused `duplicate_event_id`, not rated, but the precedence line reads as if only valid first copies count — plans/1.1.md, Boundaries & Constraints (precedence)
- [R6] (medium) The oneshot plan promises "~6 edge-case tests" without naming them; the inclusive 80% boundary (1638.4 MB on S fires, 1638.39 MB does not), the reset of the once-per-month flags in a new UTC month, and voice/SMS never touching the data counter are the cases a build most likely gets wrong, and none is pinned by a named test — plans/2.2.md, Implementation Notes
