"""Base rating: usage outside the monthly allowance is charged at the plan's price."""

from __future__ import annotations

import json
import math
from collections import defaultdict
from collections.abc import Iterable
from decimal import Decimal
from pathlib import Path

from rating.models import RatedCharge, UsageEvent
from rating.plans import EVENT_TYPES, PLANS, ROAMING_DATA_CENTS_PER_MB


class InvalidEvent(ValueError):
    """An event the rating service refuses to rate."""


def validate(event: UsageEvent) -> None:
    if event.plan not in PLANS:
        raise InvalidEvent(f"{event.event_id}: unknown plan {event.plan!r}")
    if event.type not in EVENT_TYPES:
        raise InvalidEvent(f"{event.event_id}: unknown type {event.type!r}")
    if event.quantity < 0:
        raise InvalidEvent(f"{event.event_id}: negative quantity {event.quantity}")


def _unit_price_cents(event: UsageEvent) -> Decimal:
    plan = PLANS[event.plan]
    if event.type == "data":
        return Decimal(plan.data_cents_per_mb)
    if event.type == "voice":
        return Decimal(plan.voice_cents_per_min) / 60
    return Decimal(plan.sms_cents)


def rate_events(events: Iterable[UsageEvent]) -> list[RatedCharge]:
    """Rate events in started_at order; one charge per event.

    Home usage first consumes the monthly allowance (per subscriber, month, and type);
    only the part above it is charged. Roaming data is always charged per MB.
    """
    used: dict[tuple[str, str, str], Decimal] = defaultdict(Decimal)
    charges: list[RatedCharge] = []
    for event in sorted(events, key=lambda e: e.started_at):
        validate(event)
        qty = Decimal(str(event.quantity))
        if event.roaming and event.type == "data":
            amount = qty * ROAMING_DATA_CENTS_PER_MB
        else:
            key = (event.subscriber, event.started_at.strftime("%Y-%m"), event.type)
            before, after = used[key], used[key] + qty
            used[key] = after
            allowance = PLANS[event.plan].allowance(event.type)
            if allowance is None:
                billable = Decimal(0)
            else:
                billable = max(Decimal(0), after - allowance) - max(Decimal(0), before - allowance)
            amount = billable * _unit_price_cents(event)
        charges.append(
            RatedCharge(
                event_id=event.event_id,
                subscriber=event.subscriber,
                type=event.type,
                started_at=event.started_at,
                country=event.country,
                quantity=event.quantity,
                amount_cents=math.ceil(amount),
            )
        )
    return charges


def load_events(path: Path) -> list[UsageEvent]:
    """Read a JSON Lines usage file."""
    with path.open(encoding="utf-8") as fh:
        return [UsageEvent.from_dict(json.loads(line)) for line in fh if line.strip()]
