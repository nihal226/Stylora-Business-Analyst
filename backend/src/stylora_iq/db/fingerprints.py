"""Versioned, non-sensitive transaction fingerprints (not a sync engine)."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Sequence
from zoneinfo import ZoneInfo


FINGERPRINT_VERSION = 1
BUSINESS_TIMEZONE = ZoneInfo("Asia/Kolkata")


@dataclass(frozen=True)
class Fingerprint:
    version: int
    digest: str


def _timestamp_key(value: datetime | None) -> str | None:
    if value is None:
        return None
    aware = value.replace(tzinfo=BUSINESS_TIMEZONE) if value.tzinfo is None else value
    return aware.astimezone(timezone.utc).isoformat(timespec="microseconds")


def transaction_fingerprint(
    *,
    branch_id: str,
    transaction_date: date,
    submitted_at: datetime | None,
    bill_amount_inr: Decimal,
    staff_id: str | None,
    service_labels: Sequence[str],
    payment_mode_source: str | None,
    salon_section_source: str | None,
    staff_source: str | None = None,
) -> Fingerprint:
    """Hash stable source facts; customer identity and HMAC config are excluded by API."""
    if not bill_amount_inr.is_finite() or bill_amount_inr < 0:
        raise ValueError("Fingerprint amount must be a finite nonnegative Decimal.")
    amount = bill_amount_inr.quantize(Decimal("0.01"))
    canonical = {
        "branch_id": branch_id,
        "transaction_date": transaction_date.isoformat(),
        "submitted_at_utc": _timestamp_key(submitted_at),
        "bill_amount_inr": format(amount, ".2f"),
        "staff_id": staff_id,
        "staff_source": staff_source,
        "service_labels": list(service_labels),
        "payment_mode_source": payment_mode_source,
        "salon_section_source": salon_section_source,
    }
    serialized = json.dumps(canonical, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return Fingerprint(FINGERPRINT_VERSION, hashlib.sha256(serialized.encode("utf-8")).hexdigest())
