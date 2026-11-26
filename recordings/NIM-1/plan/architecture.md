# Architecture: Nimbus Mobile usage-rating service

## Stack
- Python 3.11, standard library only (json, dataclasses, decimal, datetime, wsgiref).
- pytest for unit and acceptance tests, ruff for lint (pyproject.toml).
- Input: data/usage/usage-YYYY-MM-DD.jsonl from `python -m generator`. No database: every request re-reads and re-rates the data dir (3 days x 500 subscribers rates in well under a second).

## Modules
| module | story | responsibility |
|--------|-------|----------------|
| product/plans.py | 1.1 | Plan sheet: allowances in event units, prices in int cents, HOME_COUNTRY, ROAMING_DATA_CENTS_PER_MB |
| product/models.py | 1.1 | Frozen value types UsageEvent, RatedCharge, Rejection, RatingResult |
| product/rating.py | 1.1 | Load JSONL events, validate, de-duplicate, rate in started_at order against allowances |
| product/alerts.py | 1.2 | Alert type; ALLOWANCE_80 / ALLOWANCE_100 from rated home data charges |
| product/roaming.py | 2.1 | Daily 500-cent roaming data cap over rated charges, ROAMING_CAP alerts |
| product/bill.py | 2.2 | Token masking, monthly Bill per subscriber, JSON export |
| product/web.py | 3.1 | WSGI app: index and subscriber pages over rate -> cap -> alerts -> bills |

## Interfaces
```python
# product/plans.py
HOME_COUNTRY = "NL"
ROAMING_DATA_CENTS_PER_MB = 25
PLANS: dict[str, Plan]  # "S", "M", "L", "UNL"; Plan.allowance(type) -> int | None (None = unlimited)

# product/models.py
@dataclass(frozen=True)
class UsageEvent: event_id: str; subscriber: str; plan: str; type: str; started_at: datetime; country: str; quantity: float
@dataclass(frozen=True)
class RatedCharge: event_id: str; subscriber: str; plan: str; type: str; started_at: datetime; country: str; quantity: float; amount_cents: int
@dataclass(frozen=True)
class Rejection: event_id: str; reason: str
@dataclass(frozen=True)
class RatingResult: charges: list[RatedCharge]; rejected: list[Rejection]
```
```python
# product/rating.py
def load_events(path_or_dir: str | Path) -> list[dict]: ...
def rate(raw_events: Iterable[dict]) -> RatingResult: ...

# product/alerts.py
@dataclass(frozen=True)
class Alert: subscriber: str; kind: str; at: datetime; detail: str = ""
def allowance_alerts(charges: Iterable[RatedCharge]) -> list[Alert]: ...

# product/roaming.py
ROAMING_DAILY_CAP_CENTS = 500
def apply_roaming_cap(charges: Iterable[RatedCharge]) -> tuple[list[RatedCharge], list[Alert]]: ...

# product/bill.py
def mask(token: str) -> str: ...
@dataclass(frozen=True)
class Bill: subscriber_masked: str; month: str; lines: dict[str, int]; roaming_cents: int; total_cents: int
def monthly_bills(charges: Iterable[RatedCharge], month: str) -> list[Bill]: ...
def export_bills(bills: Iterable[Bill]) -> str: ...

# product/web.py (existing API kept)
def create_app(data_dir: Path) -> Callable[[dict, StartResponse], Iterable[bytes]]: ...
def main(argv: list[str] | None = None) -> int: ...
```

## Decisions
### D1 Integer cents with Decimal half-up rounding per charge
- Context: R1 and R2 price fractional MB and seconds; float sums drift and Python's round() is banker's rounding.
- Options: float with round(); Decimal per charge then int cents; integer milli-cents throughout.
- Decision: quantities go through Decimal(str(quantity)), each charge is quantized with ROUND_HALF_UP to an int; all later sums are int.
- Consequences: amounts are exact and reproducible; rounding happens once per charge as the requester asked; quantities stay floats on RatedCharge for display.

### D2 Rating is a pure function over the whole feed
- Context: allowance use depends on started_at order across files (R4), and late events arrive in later positions.
- Options: streaming per file with persisted counters; load everything and sort; a database.
- Decision: `rate()` takes all raw events, de-duplicates in feed order, then sorts valid events by started_at and walks them once with per (subscriber, month, type) counters.
- Consequences: deterministic and easy to test; memory grows with the feed, fine for the sample sizes; no state between runs.

### D3 Cap and alerts are post-processing steps over RatedCharge
- Context: R5 and R6 need rated charges, and the web page and bills need capped amounts.
- Options: build cap and alerts into rate(); separate functions over the charge list.
- Decision: alerts.py and roaming.py consume `list[RatedCharge]`; roaming returns new charges (dataclasses.replace) plus alerts; the web layer composes rate -> apply_roaming_cap -> allowance_alerts -> monthly_bills.
- Consequences: story 1.1's files stay untouched by later stories; each step is unit-testable alone; callers must remember to apply the cap before billing.

### D4 Masking happens in the Bill type
- Context: R8 forbids raw tokens in the bill export.
- Options: mask at export time; store only the masked token in Bill.
- Decision: Bill has only `subscriber_masked`; `export_bills` serialises Bill fields as they are.
- Consequences: a raw token cannot leak through the export by construction; the web page still needs the raw token for its link path and keeps it out of visible text.
