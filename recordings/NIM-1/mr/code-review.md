# Code review: NIM-1 (good build, stories 1.1-3.1)

## High
- No findings.

## Medium
- product/web.py:83 — every request re-reads and re-rates the whole data dir; fine for the 3-day sample, slow on a month of data. Cache per data-dir mtime if the page is used on real volumes.

## Low
- product/rating.py:72 — duplicate detection keys on the raw event_id before validation, so a malformed first copy also blocks a valid later copy; matches R3 ("every occurrence after the first") but worth a comment.
- product/bill.py:20 — mask() of a token shorter than 8 characters still shows its last 4 characters; generator tokens are 14 long, so no impact today.
- product/alerts.py:45 — alert detail formats MB with :.0f, so 1638.4 MB reads as 1638; cosmetic.
