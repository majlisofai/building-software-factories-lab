"""Synthetic Nimbus Mobile usage events.

    python -m generator --seed 42 --days 3

Writes data/usage/usage-YYYY-MM-DD.jsonl and data/usage/ground-truth.json.
Injected anomalies (share of base events): duplicate event_id 1%, negative quantity 0.5%,
unknown plan 0.5%, out-of-order started_at 0.5%.
"""

from __future__ import annotations

import argparse
import json
import random
import uuid
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

PLAN_MIX = (("S", 30), ("M", 35), ("L", 25), ("UNL", 10))
TYPE_MIX = (("data", 60), ("voice", 25), ("sms", 15))
ROAMING_COUNTRIES = ("DE", "BE", "FR", "ES", "IT", "GB", "US")
UNKNOWN_PLANS = ("XL", "PROMO", "")
ANOMALY_RATES = {
    "duplicate_event_id": 0.01,
    "negative_quantity": 0.005,
    "unknown_plan": 0.005,
    "out_of_order_started_at": 0.005,
}


def _pick(rng: random.Random, mix: tuple[tuple[str, int], ...]) -> str:
    return rng.choices([k for k, _ in mix], weights=[w for _, w in mix])[0]


def _quantity(rng: random.Random, event_type: str) -> float:
    if event_type == "data":
        return round(min(rng.lognormvariate(3.5, 1.2), 2_000.0), 2)
    if event_type == "voice":
        return float(rng.randint(5, 1_800))
    return 1.0


def generate(seed: int, days: int, subscribers: int, start: date) -> tuple[dict[str, list[dict]], dict]:
    rng = random.Random(seed)
    subs = []
    for _ in range(subscribers):
        token = f"sub_{rng.getrandbits(40):010x}"
        travels = rng.random() < 0.08
        subs.append((token, _pick(rng, PLAN_MIX), rng.choice(ROAMING_COUNTRIES) if travels else None))

    by_day: dict[str, list[dict]] = {}
    for d in range(days):
        day = start + timedelta(days=d)
        midnight = datetime(day.year, day.month, day.day, tzinfo=timezone.utc)
        events = []
        for token, plan, abroad in subs:
            for _ in range(rng.randint(3, 17)):
                event_type = _pick(rng, TYPE_MIX)
                country = abroad if abroad and rng.random() < 0.7 else "NL"
                events.append({
                    "event_id": str(uuid.UUID(int=rng.getrandbits(128), version=4)),
                    "subscriber": token,
                    "plan": plan,
                    "type": event_type,
                    "started_at": midnight + timedelta(seconds=rng.randrange(86_400)),
                    "country": country,
                    "quantity": _quantity(rng, event_type),
                })
        events.sort(key=lambda e: e["started_at"])
        by_day[day.isoformat()] = events

    base = [(day, i) for day, evs in by_day.items() for i in range(len(evs))]
    counts = {name: round(rate * len(base)) for name, rate in ANOMALY_RATES.items()}
    chosen = rng.sample(base, sum(counts.values()))
    truth: dict[str, list[str]] = {}
    pos = 0
    for name, n in counts.items():
        picked, pos = chosen[pos:pos + n], pos + n
        truth[name] = []
        for day, i in picked:
            ev = by_day[day][i]
            truth[name].append(ev["event_id"])
            if name == "negative_quantity":
                ev["quantity"] = -ev["quantity"]
            elif name == "unknown_plan":
                ev["plan"] = rng.choice(UNKNOWN_PLANS)
            elif name == "out_of_order_started_at":
                # Earlier than its file position, still on the same UTC day.
                midnight = ev["started_at"].replace(hour=0, minute=0, second=0)
                ev["started_at"] = midnight + (ev["started_at"] - midnight) / 4
    # Insert copies from the end so earlier indices stay valid.
    for day, i in sorted(chosen[:counts["duplicate_event_id"]], reverse=True):
        evs = by_day[day]
        evs.insert(rng.randrange(i + 1, len(evs) + 1), dict(evs[i]))

    total = sum(len(evs) for evs in by_day.values())
    ground_truth = {
        "seed": seed,
        "days": days,
        "subscribers": subscribers,
        "base_events": len(base),
        "total_events": total,
        "anomaly_counts": counts,
        "anomalies": truth,
    }
    return by_day, ground_truth


def write(out: Path, by_day: dict[str, list[dict]], ground_truth: dict) -> None:
    out.mkdir(parents=True, exist_ok=True)
    for day, events in by_day.items():
        with (out / f"usage-{day}.jsonl").open("w", encoding="utf-8") as fh:
            for ev in events:
                row = dict(ev, started_at=ev["started_at"].strftime("%Y-%m-%dT%H:%M:%SZ"))
                fh.write(json.dumps(row) + "\n")
    (out / "ground-truth.json").write_text(json.dumps(ground_truth, indent=2) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m generator", description=__doc__.split("\n")[0])
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--days", type=int, default=3)
    p.add_argument("--subscribers", type=int, default=500)
    p.add_argument("--start", type=date.fromisoformat, default=date(2026, 3, 2))
    p.add_argument("--out", type=Path, default=Path("data/usage"))
    args = p.parse_args(argv)
    by_day, truth = generate(args.seed, args.days, args.subscribers, args.start)
    write(args.out, by_day, truth)
    print(f"wrote {truth['total_events']} events ({truth['base_events']} base) for "
          f"{args.subscribers} subscribers over {args.days} days to {args.out}/")
    print("anomalies: " + ", ".join(f"{k}={v}" for k, v in truth["anomaly_counts"].items()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
