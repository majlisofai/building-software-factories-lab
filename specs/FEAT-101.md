# FEAT-101: Allowance alerts

Status: ready
Owner: rating team

## Intent

Subscribers are surprised by out-of-bundle charges. Warn them when their home data use this
month reaches 80% and 100% of their plan's data allowance, so they can top up or slow down
before charges start.

## Interface

`rating/alerts.py`:

```python
def allowance_alerts(events: Iterable[UsageEvent]) -> list[Alert]
```

- Input: usage events in any order. Output: alerts sorted by `at`.
- `Alert(subscriber, kind, at)` with `kind` `ALLOWANCE_80` or `ALLOWANCE_100` and `at` the
  `started_at` of the event that crossed the threshold.
- Plans and allowances come from `rating/plans.py` (`PLANS[code].data_mb`).

## Acceptance criteria

- **AC1 80% alert.** Given an `S` subscriber (2048 MB allowance) with 1600 MB of home data
  used in March, when a 50 MB home data event at 2026-03-10T09:00:00Z brings the total to
  1650 MB (at least 1638.4 MB), then exactly one `ALLOWANCE_80` alert is emitted with
  `at` = 2026-03-10T09:00:00Z.
- **AC2 once per month.** Given an `S` subscriber who already received `ALLOWANCE_80` in March,
  when 3 more home data events of 10 MB each keep the total between 80% and 100%,
  then no further `ALLOWANCE_80` alert is emitted for March (1 in total).
- **AC3 100% alert.** Given an `M` subscriber (10240 MB) with 10000 MB used in March, when a
  300 MB home data event brings the total to 10300 MB, then exactly one `ALLOWANCE_100`
  alert is emitted, and none for the 2 events after it.
- **AC4 both in one event.** Given an `S` subscriber with 0 MB used, when one 2100 MB home data
  event arrives, then 2 alerts are emitted for that event: `ALLOWANCE_80` then `ALLOWANCE_100`.
- **AC5 new month.** Given an `S` subscriber who received both alerts in March, when 1700 MB
  of home data is used on 2026-04-02, then 1 new `ALLOWANCE_80` alert is emitted for April.
- **AC6 what counts.** Given an `S` subscriber, when 2500 MB of roaming data (country `DE`),
  600 minutes of voice, and 200 SMS are used, then 0 alerts are emitted; and given a `UNL`
  subscriber with 50000 MB of home data, then 0 alerts are emitted.

## Constraints

- Pure function: no I/O, no global state, no change to `rate_events`.
- Months are calendar months in UTC (`started_at` is UTC).
- Only home data (`type == "data"` and country `NL`) counts toward the allowance.
- Python 3.11 standard library only.

## Out of scope

- Sending the alert (SMS, push, email).
- Top-ups changing the allowance (FEAT-105).
- Voice and SMS allowance alerts.

## Tasks

- FEAT-101-T1: Implement `allowance_alerts` in `rating/alerts.py` with unit tests. Files: rating/alerts.py, tests/unit/test_alerts.py
