"""Privacy-conscious parsing and validation for Income worksheet rows."""

from __future__ import annotations

import hashlib
import hmac
import math
import re
import unicodedata
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from typing import Mapping
from zoneinfo import ZoneInfo


@dataclass(frozen=True)
class ParsedTransaction:
    """One source bill. Personal contact details are never retained here."""

    source_row_number: int  # Diagnostic location in this snapshot, never a transaction key.
    branch_id: str
    transaction_date: date
    submitted_at: datetime | None
    customer_id: str | None
    gender: str | None
    staff_name: str | None
    staff_id: str | None
    services: tuple[str, ...]  # Source labels, trimmed only at the edges.
    normalized_services: tuple[str, ...]  # Approved aliases can canonicalize this later.
    bill_amount_inr: Decimal
    payment_mode_source: str | None
    payment_mode: str | None
    salon_section_source: str | None
    salon_section: str | None
    quality_flags: tuple[str, ...]


@dataclass(frozen=True)
class QuarantinedTransaction:
    """Safe review metadata for a future-dated bill; excludes all personal fields."""

    source_row_number: int  # Volatile source position for review only, not identity.
    transaction_date: date
    bill_amount_inr: Decimal
    reason_code: str = "future_transaction_date"


@dataclass(frozen=True)
class RejectedTransaction:
    """Sanitized rejection metadata; deliberately contains no source cell values."""

    source_row_number: int
    reason_codes: tuple[str, ...]


@dataclass(frozen=True)
class ParseSummary:
    transactions: tuple[ParsedTransaction, ...]
    quarantined_transactions: tuple[QuarantinedTransaction, ...]
    ignored_before_start_date: int
    invalid_rows: int
    quality_issue_count: int
    rejected_transactions: tuple[RejectedTransaction, ...]


def _value(row: list[object], index: int) -> object:
    return row[index] if index < len(row) and row[index] is not None else ""


def _cell(row: list[object], index: int) -> str:
    return str(_value(row, index)).strip()


def validate_headers(header: list[str]) -> None:
    """Check required fields by position without relying on summary rows."""
    required = {
        1: "Date",
        2: "Timestamp",
        4: "Mobile Number",
        5: "Gender",
        6: "Staff Name",
        7: "Work Details",
        8: "Bill Amount",
        9: "Payment Mode",
        12: "Service At",
    }
    for index, expected in required.items():
        actual = _cell(header, index).casefold()
        if expected.casefold() not in actual:
            column = chr(ord("A") + index)
            raise ValueError(f"Worksheet schema mismatch at column {column}; expected a {expected} header.")


def _parse_date(value: object, locale: str = "en_US") -> date | None:
    """Parse ISO dates, Sheets serials, and locale-specific text deterministically."""
    if not value:
        return None
    if isinstance(value, (int, float, Decimal)):
        try:
            serial = float(value)
            if not math.isfinite(serial) or serial < 0:
                return None
            return (datetime(1899, 12, 30) + timedelta(days=int(serial))).date()
        except (OverflowError, ValueError):
            return None

    text_value = str(value).strip()
    country = locale.replace("-", "_").split("_")[-1].upper()
    if country in {"US", "PH"}:
        regional_patterns = ("%m/%d/%Y", "%m-%d-%Y", "%m/%d/%y", "%m-%d-%y")
        fallback_patterns = ("%d/%m/%Y", "%d-%m-%Y", "%d/%m/%y", "%d-%m-%y")
    else:
        regional_patterns = ("%d/%m/%Y", "%d-%m-%Y", "%d/%m/%y", "%d-%m-%y")
        fallback_patterns = ()

    for pattern in ("%Y-%m-%d", "%Y/%m/%d", *regional_patterns):
        try:
            return datetime.strptime(text_value, pattern).date()
        except ValueError:
            continue
    # The PKPLY source includes text-entered day-first values. Only use this fallback
    # when the configured month-first order is impossible (e.g. month 24).
    for pattern in fallback_patterns:
        try:
            return datetime.strptime(text_value, pattern).date()
        except ValueError:
            continue
    try:
        return datetime.fromisoformat(text_value.replace("Z", "+00:00")).date()
    except ValueError:
        return None


def _parse_timestamp(value: object) -> datetime | None:
    if not value:
        return None
    if isinstance(value, (int, float, Decimal)):
        try:
            serial = float(value)
            if not math.isfinite(serial) or serial < 0:
                return None
            return datetime(1899, 12, 30) + timedelta(days=serial)
        except (OverflowError, ValueError):
            return None
    text_value = str(value).strip()
    try:
        return datetime.fromisoformat(text_value.replace("Z", "+00:00"))
    except ValueError:
        pass
    for pattern in ("%d/%m/%Y %H:%M:%S", "%d/%m/%Y %H:%M", "%Y-%m-%d %H:%M:%S"):
        try:
            return datetime.strptime(text_value, pattern)
        except ValueError:
            continue
    return None


def _parse_amount(value: object) -> Decimal | None:
    cleaned = str(value).strip().replace("\u20b9", "").replace("INR", "").replace(",", "").strip()
    if not cleaned:
        return None
    try:
        amount = Decimal(cleaned)
    except InvalidOperation:
        return None
    if not amount.is_finite() or amount < 0 or amount > Decimal("9999999999.99"):
        return None
    rounded = amount.quantize(Decimal("0.01"))
    if amount != rounded:
        return None
    return rounded


def _normalized_mobile(mobile: str) -> str | None:
    cleaned = mobile.strip()
    if not cleaned or re.fullmatch(r"\+?[0-9\s().-]+", cleaned) is None:
        return None
    digits = re.sub(r"\D", "", cleaned)
    if digits.startswith("91") and len(digits) == 12:
        digits = digits[2:]
    elif digits.startswith("0") and len(digits) == 11:
        digits = digits[1:]
    if len(digits) != 10 or digits[0] not in "6789":
        return None
    return digits


def _customer_id(mobile: str, secret: str) -> str | None:
    """Return stable full-length HMAC-SHA256 identity; never return the mobile."""
    digits = _normalized_mobile(mobile)
    if digits is None or not secret:
        return None
    digest = hmac.new(secret.encode("utf-8"), digits.encode("ascii"), hashlib.sha256).hexdigest()
    return f"cust_{digest}"


def _staff_id(name: str) -> str | None:
    normalized = " ".join(unicodedata.normalize("NFKC", name).split()).casefold()
    if not normalized:
        return None
    digest = hashlib.sha256(normalized.encode("utf-8")).hexdigest()[:16]
    return f"staff_{digest}"


def _service_key(label: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", label).split()).casefold()


def _services(value: str) -> tuple[str, ...]:
    """Split multi-service text while retaining each trimmed source label and order."""
    return tuple(item.strip() for item in re.split(r"[,;\n]+", value) if item.strip())


def normalize_service_aliases(aliases: Mapping[str, str] | None) -> dict[str, str]:
    """Normalize an approved alias map without changing the source labels."""
    if not aliases:
        return {}
    return {_service_key(alias): canonical.strip() for alias, canonical in aliases.items() if alias.strip() and canonical.strip()}


def _section(value: str) -> str | None:
    """Normalize only known section aliases; unknown labels remain unmapped."""
    normalized = _service_key(value)
    if normalized in {"stylora gents", "gents", "stylora gents section"}:
        return "STYLORA GENTS"
    if normalized in {"stylora womens", "stylora women's", "womens", "women's", "stylora womens section", "ladies"}:
        return "STYLORA WOMENS"
    return None


def _payment(value: str) -> str | None:
    """Map only known payment labels; unknown source labels stay available separately."""
    normalized = _service_key(value)
    if normalized in {"cash", "cash payment"}:
        return "Cash"
    if normalized in {"gpay", "google pay", "googlepay", "g pay"}:
        return "GPay"
    return None


def parse_transactions(
    rows: list[list[object]],
    *,
    start_date: date,
    branch_id: str,
    customer_id_secret: str = "",
    date_locale: str = "en_US",
    business_timezone: str = "Asia/Kolkata",
    as_of_date: date | None = None,
    service_aliases: Mapping[str, str] | None = None,
    first_source_row_number: int = 3,
) -> ParseSummary:
    """Parse snapshot rows, quarantining future-dated valid bills without PII."""
    cutoff_date = as_of_date or datetime.now(ZoneInfo(business_timezone)).date()
    approved_aliases = normalize_service_aliases(service_aliases)
    transactions: list[ParsedTransaction] = []
    quarantined: list[QuarantinedTransaction] = []
    ignored_before_start_date = 0
    invalid_rows = 0
    quality_issue_count = 0
    rejected: list[RejectedTransaction] = []

    for offset, row in enumerate(rows):
        source_row_number = first_source_row_number + offset
        transaction_date = _parse_date(_value(row, 1), date_locale)
        amount = _parse_amount(_value(row, 8))
        if transaction_date is None or amount is None:
            invalid_rows += 1
            reasons: list[str] = []
            if transaction_date is None:
                reasons.append("missing_transaction_date" if not _cell(row, 1) else "invalid_transaction_date")
            if amount is None:
                amount_cell = _cell(row, 8)
                reasons.append("missing_bill_amount" if not amount_cell else "invalid_bill_amount")
            rejected.append(RejectedTransaction(source_row_number, tuple(reasons)))
            continue
        if transaction_date < start_date:
            ignored_before_start_date += 1
            continue
        if transaction_date > cutoff_date:
            quarantined.append(
                QuarantinedTransaction(source_row_number, transaction_date, amount)
            )
            continue

        timestamp_value = _value(row, 2)
        timestamp = _parse_timestamp(timestamp_value)
        flags: list[str] = []
        if timestamp_value and timestamp is None:
            flags.append("invalid_submission_timestamp")
        if not _cell(row, 3):
            flags.append("missing_customer_name")
        if _cell(row, 4) and _normalized_mobile(_cell(row, 4)) is None:
            flags.append("invalid_mobile_number")
        if not _cell(row, 4):
            flags.append("missing_mobile_number")
        if not _cell(row, 6):
            flags.append("missing_staff_name")
        if not _cell(row, 7):
            flags.append("missing_work_details")
        if not _cell(row, 9):
            flags.append("missing_payment_mode")
        if not _cell(row, 12):
            flags.append("missing_salon_section")
        if amount == 0:
            flags.append("zero_value_bill")

        service_labels = _services(_cell(row, 7))
        canonical_services = tuple(approved_aliases.get(_service_key(label), label) for label in service_labels)
        source_payment = _cell(row, 9) or None
        source_section = _cell(row, 12) or None

        # Product column L is intentionally not interpreted without an approved catalogue.
        # Customer Name and Mobile Number are transiently used; neither is returned or logged.
        transactions.append(
            ParsedTransaction(
                source_row_number=source_row_number,
                branch_id=branch_id,
                transaction_date=transaction_date,
                submitted_at=timestamp,
                customer_id=_customer_id(_cell(row, 4), customer_id_secret),
                gender=_cell(row, 5) or None,
                staff_name=_cell(row, 6) or None,
                staff_id=_staff_id(_cell(row, 6)),
                services=service_labels,
                normalized_services=canonical_services,
                bill_amount_inr=amount,
                payment_mode_source=source_payment,
                payment_mode=_payment(source_payment or ""),
                salon_section_source=source_section,
                salon_section=_section(source_section or ""),
                quality_flags=tuple(flags),
            )
        )
        quality_issue_count += len(flags)

    return ParseSummary(
        transactions=tuple(transactions),
        quarantined_transactions=tuple(quarantined),
        ignored_before_start_date=ignored_before_start_date,
        invalid_rows=invalid_rows,
        quality_issue_count=quality_issue_count,
        rejected_transactions=tuple(rejected),
    )
