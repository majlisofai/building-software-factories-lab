"""Records flowing through the rating service."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from rating.plans import HOME_COUNTRY


def parse_utc(value: str) -> datetime:
    """Parse an ISO 8601 timestamp ('Z' or offset) into an aware UTC datetime."""
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


@dataclass(frozen=True)
class UsageEvent:
    event_id: str
    subscriber: str
    plan: str
    type: str  # data | voice | sms
    started_at: datetime  # aware, UTC
    country: str  # ISO 3166 alpha-2
    quantity: float  # MB, seconds, or 1 for SMS

    @property
    def roaming(self) -> bool:
        return self.country != HOME_COUNTRY

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> UsageEvent:
        return cls(
            event_id=d["event_id"],
            subscriber=d["subscriber"],
            plan=d["plan"],
            type=d["type"],
            started_at=parse_utc(d["started_at"]),
            country=d["country"],
            quantity=float(d["quantity"]),
        )


@dataclass(frozen=True)
class RatedCharge:
    event_id: str
    subscriber: str
    type: str
    started_at: datetime
    country: str
    quantity: float
    amount_cents: int

    @property
    def roaming(self) -> bool:
        return self.country != HOME_COUNTRY


@dataclass(frozen=True)
class Alert:
    subscriber: str
    kind: str  # e.g. ALLOWANCE_80, ALLOWANCE_100, ROAMING_CAP
    at: datetime
    detail: str = ""
