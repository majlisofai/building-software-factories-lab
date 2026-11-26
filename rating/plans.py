"""Nimbus Mobile plans: monthly allowances and out-of-bundle prices.

Money is in euro cents (int). Data in MB, voice in seconds, SMS in messages.
"""

from __future__ import annotations

from dataclasses import dataclass

HOME_COUNTRY = "NL"
EVENT_TYPES = ("data", "voice", "sms")

# Roaming data never uses the bundle; every MB is charged at this price.
ROAMING_DATA_CENTS_PER_MB = 25


@dataclass(frozen=True)
class Plan:
    code: str
    data_mb: int | None  # None = unlimited (fair use)
    voice_s: int
    sms: int
    data_cents_per_mb: int
    voice_cents_per_min: int
    sms_cents: int

    def allowance(self, event_type: str) -> int | None:
        """Monthly allowance for an event type; None means unlimited."""
        return {"data": self.data_mb, "voice": self.voice_s, "sms": self.sms}[event_type]


PLANS: dict[str, Plan] = {
    "S": Plan("S", data_mb=2_048, voice_s=6_000, sms=100,
              data_cents_per_mb=2, voice_cents_per_min=20, sms_cents=10),
    "M": Plan("M", data_mb=10_240, voice_s=18_000, sms=500,
              data_cents_per_mb=2, voice_cents_per_min=15, sms_cents=8),
    "L": Plan("L", data_mb=30_720, voice_s=60_000, sms=1_000,
              data_cents_per_mb=1, voice_cents_per_min=10, sms_cents=5),
    "UNL": Plan("UNL", data_mb=None, voice_s=180_000, sms=5_000,
                data_cents_per_mb=0, voice_cents_per_min=10, sms_cents=5),
}
