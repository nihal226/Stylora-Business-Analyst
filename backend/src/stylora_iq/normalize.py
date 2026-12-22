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
from stylora_iq.branches import get_branch_config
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



def validate_headers(
    header: list[str],
    branch_id: str = "PKPLY",
) -> None:
    """Validate worksheet headers using branch-specific column mappings."""

    config = get_branch_config(branch_id)
    columns = config.columns

    # Preserve the original PKPLY validation behavior.
    if config.branch_id == "PKPLY":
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
                raise ValueError(
                    f"Worksheet schema mismatch at column "
                    f"{column}; expected a {expected} header."
                )

        return

    # Accepted header names for additional branches.
    required = {
        columns.transaction_date: ("date",),
        columns.timestamp: ("timestamp",),
        columns.customer_name: ("customer name", "name"),
        columns.mobile_number: (
            "mobile number",
            "mobile",
            "number",
        ),
        columns.gender: ("gender", "gender *"),
        columns.staff_name: ("staff name",),
        columns.services: ("work details [row 1]",),
        columns.bill_amount: ("bill amount",),
        columns.payment_mode: (
            "payment mode",
            "mode of payment",
        ),
    }

    # PBVR has gender values in column F but no header.
    if config.branch_id == "PBVR":
        required[columns.gender] = ("", "gender")

    if columns.salon_section is not None:
        required[columns.salon_section] = ("service at",)

    for index, accepted_headers in required.items():
        actual = _cell(header, index).casefold()
        column = chr(ord("A") + index)

        if index >= len(header) or actual not in accepted_headers:
            raise ValueError(
                f"Worksheet schema mismatch for "
                f"{config.branch_id} at column {column}; "
                f"expected one of {accepted_headers}."
            )




def _parse_date(
    value: object,
    locale: str = "en_US",
    date_order: str = "legacy",
) -> date | None:
    """Parse Sheets serials, ISO dates and configured text dates."""

    if date_order not in {"legacy", "DMY", "MDY"}:
        raise ValueError("Unsupported date order.")

    if not value:
        return None

    # Google Sheets numeric serial dates.
    if isinstance(value, (int, float, Decimal)):
        try:
            serial = float(value)

            if not math.isfinite(serial) or serial < 0:
                return None

            return (
                datetime(1899, 12, 30)
                + timedelta(days=int(serial))
            ).date()

        except (OverflowError, ValueError):
            return None

    text_value = str(value).strip()

    dmy_patterns = (
        "%d/%m/%Y",
        "%d-%m-%Y",
        "%d/%m/%y",
        "%d-%m-%y",
    )

    mdy_patterns = (
        "%m/%d/%Y",
        "%m-%d-%Y",
        "%m/%d/%y",
        "%m-%d-%y",
    )

    fallback_patterns = ()

    if date_order == "DMY":
        regional_patterns = dmy_patterns

    elif date_order == "MDY":
        regional_patterns = mdy_patterns

    else:
        # Preserve existing PKPLY locale behavior.
        country = (
            locale.replace("-", "_")
            .split("_")[-1]
            .upper()
        )

        if country in {"US", "PH"}:
            regional_patterns = mdy_patterns
            fallback_patterns = dmy_patterns
        else:
            regional_patterns = dmy_patterns

    for pattern in (
        "%Y-%m-%d",
        "%Y/%m/%d",
        *regional_patterns,
        *fallback_patterns,
    ):
        try:
            return datetime.strptime(
                text_value, pattern
            ).date()

        except ValueError:
            continue

    try:
        return datetime.fromisoformat(
            text_value.replace("Z", "+00:00")
        ).date()

    except ValueError:
        return None




def _parse_timestamp(
    value: object,
    timestamp_order: str = "legacy",
) -> datetime | None:
    """Parse Sheets serials and configured timestamp formats."""

    if timestamp_order not in {"legacy", "DMY", "MDY"}:
        raise ValueError("Unsupported timestamp order.")

    if not value:
        return None

    if isinstance(value, (int, float, Decimal)):
        try:
            serial = float(value)

            if not math.isfinite(serial) or serial < 0:
                return None

            return (
                datetime(1899, 12, 30)
                + timedelta(days=serial)
            )

        except (OverflowError, ValueError):
            return None

    text_value = str(value).strip()

    # ISO timestamps.
    try:
        return datetime.fromisoformat(
            text_value.replace("Z", "+00:00")
        )
    except ValueError:
        pass

    if timestamp_order == "legacy":
        # Preserve existing PKPLY behavior.
        patterns = (
            "%d/%m/%Y %H:%M:%S",
            "%d/%m/%Y %H:%M",
            "%Y-%m-%d %H:%M:%S",
        )

    else:
        date_patterns = (
            ("%d/%m/%Y", "%d-%m-%Y",
             "%d/%m/%y", "%d-%m-%y")
            if timestamp_order == "DMY"
            else
            ("%m/%d/%Y", "%m-%d-%Y",
             "%m/%d/%y", "%m-%d-%y")
        )

        time_patterns = (
            "%H:%M:%S",
            "%H:%M",
            "%I:%M:%S %p",
            "%I:%M %p",
        )

        patterns = tuple(
            f"{date_pattern} {time_pattern}"
            for date_pattern in date_patterns
            for time_pattern in time_patterns
        )

    for pattern in patterns:
        try:
            return datetime.strptime(
                text_value, pattern
            )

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
    first_source_row_number: int | None = None,
) -> ParseSummary:
    """Parse branch-specific snapshot rows without retaining customer PII."""

    config = get_branch_config(branch_id)
    columns = config.columns
    branch_id = config.branch_id

    if first_source_row_number is None:
        first_source_row_number = config.first_source_row_number

    cutoff_date = (
        as_of_date
        or datetime.now(ZoneInfo(business_timezone)).date()
    )

    approved_aliases = normalize_service_aliases(
        service_aliases
    )

    transactions: list[ParsedTransaction] = []
    quarantined: list[QuarantinedTransaction] = []
    rejected: list[RejectedTransaction] = []

    ignored_before_start_date = 0
    invalid_rows = 0
    quality_issue_count = 0

    for offset, row in enumerate(rows):

        source_row_number = first_source_row_number + offset

        # Transaction date and bill amount.
        transaction_date = _parse_date(
            _value(row, columns.transaction_date),
            date_locale,
            config.date_order,
        )

        amount = _parse_amount(
            _value(row, columns.bill_amount)
        )

        # Reject invalid transaction dates or amounts.
        if transaction_date is None or amount is None:

            invalid_rows += 1
            reasons: list[str] = []

            if transaction_date is None:
                reasons.append(
                    "missing_transaction_date"
                    if not _cell(row, columns.transaction_date)
                    else "invalid_transaction_date"
                )

            if amount is None:
                reasons.append(
                    "missing_bill_amount"
                    if not _cell(row, columns.bill_amount)
                    else "invalid_bill_amount"
                )

            rejected.append(
                RejectedTransaction(
                    source_row_number,
                    tuple(reasons),
                )
            )

            continue

        # Ignore historical transactions before the start date.
        if transaction_date < start_date:
            ignored_before_start_date += 1
            continue

        # Quarantine future-dated transactions.
        if transaction_date > cutoff_date:

            quarantined.append(
                QuarantinedTransaction(
                    source_row_number,
                    transaction_date,
                    amount,
                )
            )

            continue

        # Extract branch-specific source fields.
        timestamp_value = _value(row, columns.timestamp)

        timestamp = _parse_timestamp(
            timestamp_value,
            config.timestamp_order,
        )

        customer_name = _cell(row, columns.customer_name)
        mobile = _cell(row, columns.mobile_number)
        gender = _cell(row, columns.gender)
        staff_name = _cell(row, columns.staff_name)
        work_details = _cell(row, columns.services)
        payment_source = _cell(row, columns.payment_mode)

        section_source = (
            _cell(row, columns.salon_section)
            if columns.salon_section is not None
            else ""
        )

        # Data quality validation.
        flags: list[str] = []

        if timestamp_value and timestamp is None:
            flags.append("invalid_submission_timestamp")

        if not customer_name:
            flags.append("missing_customer_name")

        if mobile and _normalized_mobile(mobile) is None:
            flags.append("invalid_mobile_number")

        if not mobile:
            flags.append("missing_mobile_number")

        if not staff_name:
            flags.append("missing_staff_name")

        if not work_details:
            flags.append("missing_work_details")

        if not payment_source:
            flags.append("missing_payment_mode")

        # Only flag missing sections when the source
        # actually provides a salon section column.
        if (
            columns.salon_section is not None
            and not section_source
        ):
            flags.append("missing_salon_section")

        if amount == 0:
            flags.append("zero_value_bill")

        # Normalize services using approved aliases.
        service_labels = _services(work_details)

        canonical_services = tuple(
            approved_aliases.get(
                _service_key(label),
                label,
            )
            for label in service_labels
        )

        # Create standardized transaction.
        transactions.append(
            ParsedTransaction(
                source_row_number=source_row_number,
                branch_id=branch_id,
                transaction_date=transaction_date,
                submitted_at=timestamp,
                customer_id=_customer_id(
                    mobile,
                    customer_id_secret,
                ),
                gender=gender or None,
                staff_name=staff_name or None,
                staff_id=_staff_id(staff_name),
                services=service_labels,
                normalized_services=canonical_services,
                bill_amount_inr=amount,
                payment_mode_source=payment_source or None,
                payment_mode=_payment(payment_source),
                salon_section_source=section_source or None,
                salon_section=_section(section_source),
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
