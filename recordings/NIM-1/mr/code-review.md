<!-- placeholder: hand-written, the real run stopped before the mr stage -->
# Code review: #1 (stories 1.1, 1.2, 2.1, 2.2, 3.1, 3.2)

Reviewer: bmad-code-review, fresh session, no code changed. Diff: `main...HEAD`, product/ and tests/unit/.

## High
- No findings.

## Medium
- product/rating.py:90 — an event missing a schema field (`started_at`, `plan`, `quantity`) or carrying an unparsable timestamp raises `KeyError`/`ValueError` and stops the whole run instead of being reported; the seed-42 feed has none, but R1 says no event is ever dropped silently, and a crash drops all of them. Decide with the requester whether a malformed line is a fifth refusal reason or a hard failure, and test it (R1, R3).
- product/rating.py:175 — `_utc` accepts a timestamp without an offset and treats it as UTC; the schema fixes `started_at` as UTC ISO 8601, so a naive stamp is a feed error that is silently guessed at, and a wrong guess moves events across a UTC day or month boundary (R2, R5).

## Low
- product/web.py:46 — `create_app` rates the whole feed once and keeps it in memory; right for the 3-day sample (15061 events), but a month of production data would make start-up slow. Note it before the service reads more than the sample (R8).
- product/web.py:90 — the index renders all 299 refused event ids in one paragraph inside `<details>`; fine for the sample, unreadable at volume. A refusal page per reason would scale better (R3).
- product/masking.py:16 — a token with 4 characters or fewer after `sub_` is starred completely; generator tokens are always 10 characters after the prefix, so no impact today, and the unit test pins the behaviour (R8).
- product/billing.py:49 — months are emitted in sorted order but subscribers in first-seen order; the export is deterministic for one feed, yet two exports of the same data in different arrival order list subscribers differently. Sort the outer dict if the export is diffed (R7).
