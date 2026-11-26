# Architecture: Nimbus Mobile usage-rating service

Source: the architecture spine
`_bmad-output/initiative-nimbus-usage-rating/architecture-nimbus-usage-rating/architecture-nimbus-usage-rating.md`
(headless run, Winston; gate reviews in its `reviews/`). Requirement ids below cite `specs.md`.

## Stack

- **Python 3.11, standard library only** — `dataclasses`, `fractions`, `datetime`, `pathlib`,
  `json`, `wsgiref`. No third-party dependencies, no network calls, nothing to install.
- **Money** is integer euro cents (`*_cents`); all intermediate arithmetic is `fractions.Fraction`.
- **Timestamps** are timezone-aware UTC `datetime` (parsed with `datetime.fromisoformat`, which
  accepts the feed's `Z` suffix on 3.11+); days and months are UTC calendar days and months.
- **Web view** is the existing `wsgiref` skeleton in `product/web.py`: single process, port 8000,
  no framework, no auth (internal staff tool per intent A3).
- **Input** is the generator's feed in `data_dir` (`usage-YYYY-MM-DD.jsonl`), read-only; no
  persistence, no state between runs.

## Modules

| Module | Story | Responsibility |
| --- | --- | --- |
| `product/plans.py` | 1.1, 1.2 | The pinned plan sheet as data: plan validity (S, M, L, UNL), monthly allowances (UNL home data = unlimited), out-of-bundle unit prices, roaming price and daily cap. Consulted, never changed. |
| `product/rating.py` | 1.1, 1.2, 2.1, 2.2 | The rating engine: read events, resolve duplicates in arrival order, sort by `started_at`, one stateful walk per subscriber — allowances per UTC month, roaming cap per UTC day, exact per-event charges, alerts — producing one `RatingResult`. Private half-up rounding helper lives here. |
| `product/masking.py` | 3.1 | The single deterministic token mask (`sub_` prefix and last 4 kept, rest starred). |
| `product/billing.py` | 3.1 | Aggregate a `RatingResult` into one bill per subscriber per month present: per-type lines, the roaming part, the total, and the JSON-serialisable export. |
| `product/web.py` | 3.2 | The WSGI app: `/healthz`, the masked index (rated + refused counts per subscriber), and the subscriber page (rated usage after the cap, alerts, bills). Rates the feed once at `create_app` and serves from memory. |

Imports flow one way: `web → rating, billing, masking`; `billing → rating, masking`;
`rating → plans`. Nothing re-reads the feed after rating.

## Interfaces

Frozen by the acceptance tests; the record shapes below are the contract every story builds on
(the tests pin the attributes used, so extra fields are additive, never breaking).

```python
# product/rating.py
def rate_events(events: Iterable[dict[str, Any]]) -> RatingResult: ...
def rate_feed(data_dir: Path) -> RatingResult: ...   # usage-*.jsonl in sorted-filename order

@dataclass(frozen=True)
class RatedEvent:
    event_id: str
    subscriber: str          # raw token
    type: str                # "data" | "voice" | "sms"
    country: str             # ISO 3166 alpha-2
    started_at: datetime     # tz-aware UTC
    charge_cents: int        # already rounded, per event

@dataclass(frozen=True)
class Refusal:
    event_id: str
    subscriber: str          # raw token — the web index needs per-subscriber refused counts
    reason: str              # "duplicate_event_id" | "unknown_plan" | "unknown_event_type" | "negative_quantity"
    started_at: datetime

@dataclass(frozen=True)
class RefusalReport:
    counts: dict[str, int]   # all four reasons, zeros included
    event_ids: list[str]
    total: int
    records: list[Refusal]   # per-refusal attribution (also fixes the bill's months)

@dataclass(frozen=True)
class Alert:
    subscriber: str
    kind: str                # "ALLOWANCE_80" | "ALLOWANCE_100" | "ROAMING_CAP"
    at: datetime             # tz-aware UTC: the crossing session's own time

@dataclass(frozen=True)
class RatingResult:
    rated: list[RatedEvent]
    refusals: RefusalReport
    alerts: list[Alert]
```

```python
# product/billing.py
def build_bills(result: RatingResult) -> dict[str, dict[str, Bill]]: ...
# outer dict keyed by the RAW token ("sub_eb75b27455"), inner by month ("2026-03");
# Bill.subscriber inside is masked.

@dataclass(frozen=True)
class BillLine:
    type: str                # "data" | "voice" | "sms"; only types with nonzero charges
    charged_cents: int

@dataclass(frozen=True)
class Bill:
    subscriber: str          # masked token
    month: str               # "YYYY-MM"
    lines: list[BillLine]
    roaming_cents: int       # the roaming subset of the data line
    total_cents: int         # sum of lines
    def to_dict(self) -> dict[str, Any]: ...   # JSON-serialisable, raw token never present
```

```python
# product/masking.py
def mask_token(token: str) -> str: ...
# "sub_1a2b3c4d5e" -> "sub_******4d5e"; deterministic; display/export only, never a key
```

```python
# product/plans.py — the pinned plan sheet as data (no behaviour beyond lookups)
PLANS: dict[str, Plan]               # "S", "M", "L", "UNL" -> allowances and unit prices
ROAMING_PER_MB_CENTS: Fraction       # 25 (EUR 0.25/MB)
ROAMING_DAILY_CAP_CENTS: int         # 500
def plan(name: str) -> Plan | None   # None = unknown plan (refusal reason)
```

```python
# product/web.py (existing skeleton's surface, kept)
def create_app(data_dir: Path) -> Callable[[dict, StartResponse], Iterable[bytes]]: ...
def main(argv: list[str] | None = None) -> int: ...
# routes: "/healthz" -> "ok"; "/" -> masked index (one row per subscriber, rated + refused
# counts, links to /subscribers/<raw-token>); "/subscribers/<token>" -> subscriber page
```

## Decisions

### D1 Rate as one globally sorted, stateful walk

- **Context:** Events arrive as per-day files with 75 late events whose `started_at` order differs
  from arrival order, and every charge depends on the allowance state at the event's real time
  (R1, R2; AD-1). The natural file-by-file or streaming read rates each event against whatever
  state happens to be current when it shows up.
- **Options:** (a) rate each day file as it is read; (b) stream events in arrival order, adjusting
  charges retroactively when a late event arrives; (c) read everything, resolve duplicates in
  arrival order, sort survivors by `started_at`, and walk once with per-subscriber state.
- **Decision:** (c). `rate_feed`/`rate_events` gather all events first (files in sorted-filename
  order), keep the first occurrence of each `event_id`, then sort by `started_at` — a stable sort
  tie-broken by `event_id` — and rate in one pass. Never per-file, never refuse a late event.
- **Consequences:** The whole feed sits in memory (15 061 events, a few MB — fine by intent);
  rating is deterministic and reproducible; the walk sees every allowance transition in true
  time order, so late events charge correctly with no retroactive fixes.

### D2 Exact rational money, per-event half-up rounding to integer cents

- **Context:** Charges must be exact to the cent, no tolerance (R4; RULE-1), and quantities are
  2-decimal floats in the feed (e.g. 2048.25 MB → 0.5 cent → 1 cent; 60003 s → 10000.5 → 10001).
  Each **individual** charge rounds on its own — rounding a sum gives a different answer
  (`test_story_1_2` pins this), and binary floats make `Fraction(4.18)` disagree with the decimal
  value by a cent on real roaming charges.
- **Options:** (a) float arithmetic with `round()`; (b) `decimal.Decimal` with a rounding context;
  (c) `fractions.Fraction` everywhere, converted via the decimal string, rounded half up per event.
- **Decision:** (c). Every quantity becomes `Fraction(str(quantity))` at the boundary; each charge
  is `Fraction × price` rounded half up to an `int`; allowance counters and threshold comparisons
  also stay in exact `Fraction`s; totals sum already-rounded ints.
- **Consequences:** Cent-exact results on every case the tests pin, including half-cent round-ups
  and pro-rata voice seconds; a private rounding helper in `rating.py` (single consumer, no
  `money` module); slightly unusual types (Fraction) localised to `rating.py` and `plans.py`.

### D3 One shared `RatingResult` contract, with refusal attribution

- **Context:** Three consumers need rated data: the refusal report (R3), the bills (R7), and the
  web index with per-subscriber rated **and refused** counts (R8). The frozen tests pin
  `RefusalReport` as `.counts`/`.event_ids`/`.total` — no subscriber — yet the web view must not
  re-read the feed to attribute refusals, and a month present only in refused events still needs
  a bill.
- **Options:** (a) let billing and web re-read `data/usage/` and re-derive what they need;
  (b) a shared result object for charges only, with the web re-reading the feed for refusal
  attribution; (c) one immutable result carrying rated records, the refusal report **plus**
  per-refusal records (`event_id`, `subscriber`, `reason`, `started_at`), and alerts.
- **Decision:** (c). `rating.py` is the only module that touches the feed; `billing.py` and
  `web.py` consume the frozen-dataclass `RatingResult` alone. The extra refusal fields are
  additive — the frozen acceptance surface tolerates them.
- **Consequences:** One rating implementation, so bills and pages can never disagree with the
  report; the web index is a pure aggregation over the contract; refusal months flow into billing
  without a feed re-read; the record shapes above become the naming every story imports.

### D4 The plan sheet is data; UNL is unlimited by construction; only data splits home/roaming

- **Context:** The plan sheet is pinned (RULE-4) and its edge semantics carry most of the risk:
  UNL home data is never charged and never alerted (fair use out of scope), roaming data never
  draws the bundle and is capped per UTC day (R5, R6), and voice/SMS abroad are **not** roaming
  data — they draw the home allowances.
- **Options:** (a) prices and allowances inline in the walk's branch logic, where each event type
  is handled; (b) one data table module (`plans.py`) the walk consults, with UNL's data allowance
  `None` and roaming defined as `country != "NL"` for data events only.
- **Decision:** (b). One table for allowances and unit prices; `None` allowance = unlimited by
  construction (nothing to charge or alert against); the walk's state keys are
  `(subscriber, "YYYY-MM" from started_at UTC)` for allowances and once-per-month alert flags, and
  `(subscriber, UTC date)` for the roaming cap and once-per-day `ROAMING_CAP` flag; crossings are
  inclusive (`>=`) on exact counters, and a session jumping past 80% and 100% records both alerts
  at its own time.
- **Consequences:** The pinned sheet has exactly one home, diff-checked against the brief; a
  plan-sheet change is a data edit, not a logic edit; UNL cannot accidentally charge or alert;
  UTC month/day keying and inclusive thresholds are decided once instead of per story.

### D5 One deterministic mask, display-only — the raw token is the key everywhere

- **Context:** Tokens must be masked on every bill and on screen, raw only in the page address
  (R8; RULE-7). But the mask is lossy: on the real feed it **collides** (498 distinct masks for
  500 subscribers), while `build_bills` is pinned to be keyed by the raw token with the masked
  name inside, and the index must link each row to `subscribers/<raw token>`.
- **Options:** (a) mask early — key bills and index rows by the masked token, raw token kept
  aside; (b) keep the raw token as every key (`build_bills` outer dict, index rows, subscriber
  page URL, link hrefs) and apply one `mask_token` only where content is shown or exported:
  `Bill.subscriber`, `to_dict()`, and every rendered text on screen.
- **Decision:** (b). `product/masking.py` holds the only `mask_token` (`sub_` prefix and last 4
  kept, the rest starred, deterministic); billing and web both call it; the raw token appears in
  the URL and link `href`s (the index test requires `subscribers/<token>` in the body) but never
  in rendered text and never in `to_dict()`.
- **Consequences:** No two subscribers can ever share a bill or an index row; bill and screen
  always agree because there is one mask; the export is safe to hand to customer care as-is;
  masking is a presentation concern that rating never touches.
