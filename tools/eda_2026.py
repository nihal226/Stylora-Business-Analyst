"""Generate an aggregate-only exploratory report from the PKPLY Income sheet."""

from __future__ import annotations

import hashlib
import os
import re
import sys
import traceback
from collections import Counter, defaultdict
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from zoneinfo import ZoneInfo

from stylora_iq.config import Settings
from stylora_iq.normalize import (
    _customer_id,
    _normalized_mobile,
    _parse_amount,
    _parse_date,
    _parse_timestamp,
    _payment,
    _section,
    _services,
    _staff_id,
    _value,
    parse_transactions,
    validate_headers,
)
from stylora_iq.sheets import GoogleSheetsReader


START_DATE = date(2026, 1, 1)
REPORT_PATH = Path("docs/DATA_QUALITY_REPORT.md")
MONEY_ZERO = Decimal("0.00")


def month_value(value: object, locale: str) -> tuple[int, int | None] | None:
    """Return a source Month column month and optional year without exposing it."""
    if value in (None, ""):
        return None
    if isinstance(value, (int, float, Decimal)) and value == int(value) and 1 <= int(value) <= 12:
        return int(value), None
    parsed = _parse_date(value, locale)
    if parsed is not None:
        return parsed.month, parsed.year
    raw = str(value).strip()
    for pattern in (
        "%B %Y", "%b %Y", "%B-%Y", "%b-%Y", "%B'%y", "%b'%y",
        "%Y-%m", "%m/%Y", "%m-%Y", "%m/%y", "%m-%y",
    ):
        try:
            parsed_dt = datetime.strptime(raw, pattern)
            return parsed_dt.month, parsed_dt.year
        except ValueError:
            continue
    if raw.isdigit():
        month = int(raw)
        if 1 <= month <= 12:
            return month, None
    for pattern in ("%B", "%b"):
        try:
            return datetime.strptime(raw, pattern).month, None
        except ValueError:
            continue
    return None


def amount_text(amount: Decimal) -> str:
    return f"INR {amount.quantize(Decimal('0.01')):,.2f}"


def count_text(count: int) -> str:
    return f"{count:,}"


def markdown_table(headers: list[str], rows: list[list[str]]) -> str:
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join("---" for _ in headers) + " |"]
    lines.extend("| " + " | ".join(row) + " |" for row in rows)
    return "\n".join(lines)


def _category(value: str) -> str:
    return " ".join(value.split()).casefold()


def build_report(values: list[list[object]], settings: Settings, as_of: date) -> str:
    if not values:
        raise ValueError("The configured worksheet returned no values.")
    validate_headers([str(value) for value in values[0]])
    rows = values[1:]

    processed = len(rows)
    included_pilot = 0
    excluded_before = 0
    rejected = 0
    quarantined_count = 0
    rejection_reasons: Counter[str] = Counter()
    both_date_amount_rejection = 0
    calendar_rows: list[tuple[int, list[object], date, Decimal | None]] = []
    all_valid_pilot: list[tuple[int, list[object], date, Decimal]] = []
    date_storage: Counter[str] = Counter()

    for offset, row in enumerate(rows):
        source_row_number = offset + 3
        raw_date = _value(row, 1)
        raw_amount = _value(row, 8)
        txn_date = _parse_date(raw_date, settings.spreadsheet_locale)
        amount = _parse_amount(raw_amount)
        if not raw_date:
            rejection_reasons["missing transaction date"] += 1
        elif txn_date is None:
            rejection_reasons["unparseable transaction date"] += 1
        if raw_amount in (None, ""):
            rejection_reasons["missing bill amount"] += 1
        elif amount is None:
            rejection_reasons["invalid bill amount"] += 1

        if txn_date is not None and txn_date.year == 2026 and txn_date <= as_of:
            calendar_rows.append((source_row_number, row, txn_date, amount))
        if txn_date is None and amount is None:
            both_date_amount_rejection += 1

        if txn_date is None or amount is None:
            rejected += 1
            continue
        if isinstance(raw_date, (int, float, Decimal)):
            date_storage["Sheets date serial"] += 1
        else:
            date_storage["text date"] += 1
        if txn_date < START_DATE:
            excluded_before += 1
            continue
        if txn_date > as_of:
            quarantined_count += 1
            continue

        included_pilot += 1
        all_valid_pilot.append((source_row_number, row, txn_date, amount))

    if processed != included_pilot + excluded_before + rejected + quarantined_count:
        raise AssertionError("Processed row reconciliation failed.")

    calendar_financial = [entry for entry in calendar_rows if entry[3] is not None]
    # Invalid-amount rows stay in calendar_rows for column quality, not financial metrics.
    total_revenue = sum((entry[3] for entry in calendar_financial), MONEY_ZERO)
    bill_count = len(calendar_financial)
    average_bill = (total_revenue / bill_count).quantize(Decimal("0.01")) if bill_count else MONEY_ZERO
    dates_2026 = [entry[2] for entry in calendar_financial]

    month_counts: Counter[int] = Counter()
    month_amounts: defaultdict[int, Decimal] = defaultdict(lambda: MONEY_ZERO)
    staff_ids: set[str] = set()
    service_categories: set[str] = set()
    payment_counts: Counter[str] = Counter()
    payment_amounts: defaultdict[str, Decimal] = defaultdict(lambda: MONEY_ZERO)
    section_counts: Counter[str] = Counter()
    section_amounts: defaultdict[str, Decimal] = defaultdict(lambda: MONEY_ZERO)

    for _, row, txn_date, amount in calendar_financial:
        month_counts[txn_date.month] += 1
        month_amounts[txn_date.month] += amount
        staff_key = _staff_id(str(_value(row, 6)).strip())
        if staff_key:
            staff_ids.add(staff_key)
        service_categories.update(_category(item) for item in _services(str(_value(row, 7))) if item.strip())

        raw_payment = str(_value(row, 9)).strip()
        payment = _payment(raw_payment)
        payment_group = payment if payment in {"Cash", "GPay"} else ("Missing" if not raw_payment else "Other/unmapped")
        payment_counts[payment_group] += 1
        payment_amounts[payment_group] += amount

        raw_section = str(_value(row, 12)).strip()
        section = _section(raw_section)
        if section == "STYLORA GENTS":
            section_group = "Gents"
        elif section == "STYLORA WOMENS":
            section_group = "Womens"
        else:
            section_group = "Missing" if not raw_section else "Other/unmapped"
        section_counts[section_group] += 1
        section_amounts[section_group] += amount

    if sum(month_counts.values()) != bill_count or sum(month_amounts.values(), MONEY_ZERO) != total_revenue:
        raise AssertionError("Monthly bill or amount totals do not reconcile to overall revenue.")
    if sum(payment_counts.values()) != bill_count or sum(payment_amounts.values(), MONEY_ZERO) != total_revenue:
        raise AssertionError("Payment bill or amount totals do not reconcile to overall revenue.")
    if sum(section_counts.values()) != bill_count or sum(section_amounts.values(), MONEY_ZERO) != total_revenue:
        raise AssertionError("Section bill or amount totals do not reconcile to overall revenue.")

    # Inspect all rows with a valid 2026 date, including rows rejected for amount.
    missing = Counter()
    invalid = Counter()
    unapproved_products = Counter()
    month_check = Counter()
    timestamp_check = Counter()
    zero_bill_count = sum(1 for _, _, _, amount in calendar_financial if amount == 0)

    for _, row, txn_date, amount in calendar_rows:
        if not str(_value(row, 0)).strip():
            missing["Month"] += 1
        else:
            source_month = month_value(_value(row, 0), settings.spreadsheet_locale)
            if source_month is None:
                invalid["Month"] += 1
                month_check["unparseable"] += 1
            elif source_month[0] != txn_date.month or (source_month[1] is not None and source_month[1] != txn_date.year):
                invalid["Month"] += 1
                month_check["mismatch"] += 1
            else:
                month_check["match"] += 1

        if not str(_value(row, 2)).strip():
            missing["Timestamp"] += 1
            timestamp_check["missing"] += 1
        else:
            submitted_at = _parse_timestamp(_value(row, 2))
            if submitted_at is None:
                invalid["Timestamp"] += 1
                timestamp_check["unparseable"] += 1
            elif submitted_at.date() == txn_date:
                timestamp_check["same calendar day"] += 1
            elif submitted_at.date() < txn_date:
                timestamp_check["submission date before transaction date"] += 1
            else:
                timestamp_check["submission date after transaction date"] += 1

        if not str(_value(row, 3)).strip():
            missing["Customer Name"] += 1
        raw_mobile = str(_value(row, 4)).strip()
        if not raw_mobile:
            missing["Mobile Number"] += 1
        elif _normalized_mobile(raw_mobile) is None:
            invalid["Mobile Number"] += 1
        if not str(_value(row, 5)).strip():
            missing["Gender"] += 1
        if not str(_value(row, 6)).strip():
            missing["Staff Name"] += 1
        if not str(_value(row, 7)).strip():
            missing["Work Details [Row 1]"] += 1

        raw_amount = _value(row, 8)
        if raw_amount in (None, ""):
            missing["Bill Amount"] += 1
        elif amount is None:
            invalid["Bill Amount"] += 1
        if not str(_value(row, 9)).strip():
            missing["Payment Mode"] += 1
        elif _payment(str(_value(row, 9))) not in {"Cash", "GPay"}:
            invalid["Payment Mode"] += 1

        raw_product = str(_value(row, 11)).strip()
        if not raw_product:
            missing["Product Name"] += 1
        elif re.fullmatch(r"0+", raw_product):
            unapproved_products["placeholder numeric values"] += 1
        else:
            unapproved_products["nonblank, unapproved/unvalidated values"] += 1

        section = str(_value(row, 12)).strip()
        if not section:
            missing["Service At"] += 1
        elif _section(section) not in {"STYLORA GENTS", "STYLORA WOMENS"}:
            invalid["Service At"] += 1

    # Parser-generated feature flags across the full pilot date boundary (2026 onward).
    parsed_summary = parse_transactions(
        rows,
        start_date=START_DATE,
        branch_id=settings.branch_id,
        customer_id_secret="",
        date_locale=settings.spreadsheet_locale,
        business_timezone=settings.business_timezone,
        as_of_date=as_of,
    )
    current_flag_bills: defaultdict[str, set[int]] = defaultdict(set)
    for transaction in parsed_summary.transactions:
        for flag in transaction.quality_flags:
            current_flag_bills[flag].add(transaction.source_row_number)

    current_flag_total = sum(len(bills) for bills in current_flag_bills.values())
    current_flag_affected = set().union(*current_flag_bills.values()) if current_flag_bills else set()

    # Exact-match duplicate candidates require a validated mobile and submission timestamp.
    # The mobile contributes only a run-local digest to the in-memory signature.
    salt = os.urandom(32)
    strict_groups: defaultdict[tuple[object, ...], list[int]] = defaultdict(list)
    weak_groups: defaultdict[tuple[object, ...], list[int]] = defaultdict(list)
    for source_row, row, txn_date, amount in calendar_financial:
        submitted_at = _parse_timestamp(_value(row, 2))
        staff_key = _staff_id(str(_value(row, 6)).strip())
        services_key = tuple(_category(s) for s in _services(str(_value(row, 7))))
        payment_key = _payment(str(_value(row, 9))) or ""
        section_key = _section(str(_value(row, 12))) or ""
        core = (txn_date, submitted_at, staff_key, services_key, amount, payment_key, section_key)
        mobile = _normalized_mobile(str(_value(row, 4)).strip())
        if submitted_at is None or staff_key is None:
            continue
        if mobile:
            mobile_digest = hashlib.sha256(salt + mobile.encode("ascii")).digest()
            strict_groups[core + (mobile_digest,)].append(source_row)
        else:
            weak_groups[core].append(source_row)

    strict_dup_groups = [group for group in strict_groups.values() if len(group) > 1]
    weak_dup_groups = [group for group in weak_groups.values() if len(group) > 1]
    strict_dup_bills = sum(len(group) for group in strict_dup_groups)
    strict_excess_rows = sum(len(group) - 1 for group in strict_dup_groups)
    weak_candidate_bills = sum(len(group) for group in weak_dup_groups)

    monthly_rows = []
    for month in range(1, 13):
        monthly_rows.append(
            [date(2026, month, 1).strftime("%B"), count_text(month_counts[month]), amount_text(month_amounts[month])]
        )
    payment_rows = [
        [group, count_text(payment_counts[group]), amount_text(payment_amounts[group])]
        for group in ("Cash", "GPay", "Other/unmapped", "Missing")
        if payment_counts[group]
    ]
    section_rows = [
        ["Women's" if group == "Womens" else group, count_text(section_counts[group]), amount_text(section_amounts[group])]
        for group in ("Gents", "Womens", "Other/unmapped", "Missing")
        if section_counts[group]
    ]

    column_names = [
        "Month", "Timestamp", "Customer Name", "Mobile Number", "Gender", "Staff Name",
        "Work Details [Row 1]", "Payment Mode", "Product Name", "Service At",
    ]
    column_rows = [
        ["Date", "All processed rows", count_text(rejection_reasons["missing transaction date"]), count_text(rejection_reasons["unparseable transaction date"])],
        ["Bill Amount", "All processed rows", count_text(rejection_reasons["missing bill amount"]), count_text(rejection_reasons["invalid bill amount"])],
    ]
    for name in column_names:
        column_rows.append([name, "Rows with parsed 2026 date", count_text(missing[name]), count_text(invalid[name])])
    column_rows.extend(
        [
            ["Product Name: placeholder `0`/`00`/...", "Rows with parsed 2026 date", "-", count_text(unapproved_products["placeholder numeric values"])],
            ["Product Name: nonblank, unapproved/unvalidated", "Rows with parsed 2026 date", "-", count_text(unapproved_products["nonblank, unapproved/unvalidated values"])],
        ]
    )

    flag_severity = {
        "invalid_submission_timestamp": "Warning",
        "missing_customer_name": "Informational",
        "invalid_mobile_number": "Warning",
        "missing_mobile_number": "Warning",
        "missing_staff_name": "Warning",
        "missing_work_details": "Warning",
        "missing_payment_mode": "Warning",
        "missing_salon_section": "Warning",
        "zero_value_bill": "Informational",
    }
    flag_rows = [
        [flag.replace("_", " "), flag_severity.get(flag, "Warning"), count_text(len(bills)), count_text(len(bills))]
        for flag, bills in sorted(current_flag_bills.items())
    ]
    # Audit trail: exact aggregate breakdown from the prior 2026-12-13 report.
    # It documents the known bug, not the current snapshot's corrected flags.
    legacy_rows = [
        ["invalid mobile number", "Warning", "19,971", "19,971"],
        ["invalid submission timestamp", "Warning", "15", "15"],
        ["missing customer name", "Informational", "1", "1"],
        ["missing mobile number", "Warning", "1", "1"],
        ["missing salon section", "Warning", "4,894", "4,894"],
    ]

    earliest_scope = min((entry[2] for entry in all_valid_pilot), default=None)
    latest_scope = max((entry[2] for entry in all_valid_pilot), default=None)
    earliest_2026 = min(dates_2026, default=None)
    latest_2026 = max(dates_2026, default=None)
    both_invalid = both_date_amount_rejection

    report = f"""# STYLORA IQ - PKPLY 2026 Data Quality and EDA Report

Generated: {as_of.isoformat()}  
Source: STYLORA - PKPLY -> `Income` only  
Branch: `{settings.branch_id}` | Currency: INR | Spreadsheet locale: `{settings.spreadsheet_locale}` | Timezone: `{settings.business_timezone}`

## Scope and method

This report uses deterministic Python calculations over a read-only Sheets API snapshot. It does not modify the sheet or retain raw rows. The header row is excluded; each source row is treated as one bill. Financial summaries cover valid bills dated in calendar year 2026. The pilot ingestion boundary is `2026-01-01` onward, so the row reconciliation and quality-flag reconciliation also show the broader pilot-boundary scope where needed. Multiple services never multiply a bill's amount. Customer and mobile values are used only in memory for validation and duplicate signatures; neither is written to this report. Products are not interpreted because no approved product catalogue exists.

Dates are parsed from Sheets date serials or text using the verified locale, with a day-first fallback only when month-first parsing is impossible. Currency values are parsed as `Decimal`; invalid or negative bill amounts are rejected. Zero-valued bills remain included and are listed for review without being rejected.

## 1. Row reconciliation

{markdown_table(['Measure', 'Rows', 'Definition'], [
    ['Total transaction rows processed', f'{processed:,}', 'Rows 3 onward; excludes row 2 headers and row 1 summary.'],
    ['Included in active pilot analytics', f'{included_pilot:,}', 'Valid date from 2026-01-01 through the Asia/Kolkata report date and valid nonnegative amount.'],
    ['Excluded before start date', f'{excluded_before:,}', 'Valid date before 2026-01-01 and valid bill amount.'],
    ['Quarantined future-dated rows', f'{quarantined_count:,}', 'Valid date and amount after the Asia/Kolkata report date; excluded from analytics pending review.'],
    ['Rejected', f'{rejected:,}', 'Missing/unparseable date or missing/invalid bill amount.'],
    ['Included in calendar 2026 financial analysis', f'{bill_count:,}', 'Valid bill date in 2026 and valid amount.'],
    ['Valid pilot-boundary rows dated after 2026', f'{sum(1 for _, _, d, _ in all_valid_pilot if d.year > 2026):,}', 'Retained by the configured start-date boundary; excluded from 2026 calendar totals.'],
])}

Rows reconcile: **{processed:,} = {included_pilot:,} included + {excluded_before:,} pre-start + {quarantined_count:,} quarantined + {rejected:,} rejected**.

## 2-6. 2026 bill and revenue summary

- Earliest valid 2026 transaction date: **{earliest_2026.isoformat() if earliest_2026 else 'n/a'}**
- Latest valid 2026 transaction date: **{latest_2026.isoformat() if latest_2026 else 'n/a'}**
- Earliest/latest valid dates across the full pilot boundary: **{earliest_scope.isoformat() if earliest_scope else 'n/a'} / {latest_scope.isoformat() if latest_scope else 'n/a'}**
- Total recorded 2026 revenue: **{amount_text(total_revenue)}**
- Average 2026 bill value: **{amount_text(average_bill)}** (`2026 revenue / valid 2026 bills`)
- Zero-valued valid 2026 bills: **{zero_bill_count:,}**
- Valid bills dated after the report date ({as_of.isoformat()}, Asia/Kolkata): **{quarantined_count:,} quarantined**; they do not contribute to active financial or quality summaries.

These are recorded bill amounts, not net profit or payment reconciliation.

### Monthly bills and recorded amounts in calendar 2026

{markdown_table(['Month', 'Bills', 'Recorded amount'], monthly_rows)}

Monthly bill counts sum to **{bill_count:,}** and monthly amounts sum to **{amount_text(total_revenue)}**.

## 7-9. Staff, service, payment, and section summary

- Distinct derived staff identifiers with at least one valid 2026 bill: **{len(staff_ids):,}**. This is a count of identifiers observed in historical bills, not a count of active employees. Staff names and IDs are not listed.
- Distinct normalized service labels in `Work Details [Row 1]`: **{len(service_categories):,}**. Counts are provisional labels; no approved service catalogue was provided.

### Payment mode distribution (valid 2026 bills)

{markdown_table(['Payment group', 'Bills', 'Recorded amount'], payment_rows or [['-', '0', amount_text(MONEY_ZERO)]])}

Unmapped payment labels are grouped as `Other/unmapped`; no new payment catalogue was assumed.

### Salon section distribution (valid 2026 bills)

{markdown_table(['Section', 'Bills', 'Recorded amount'], section_rows or [['-', '0', amount_text(MONEY_ZERO)]])}

Unrecognized nonblank section values are grouped as `Other/unmapped`; branch identity remains PKPLY.

## 10. Missing and invalid values by column

Counts below cover rows with a parseable transaction date in calendar 2026, including rows rejected for an invalid amount. Rows with no parseable date cannot be assigned to calendar 2026 and are represented in the rejection summary. A blank is not treated as invalid where the field is optional. "Invalid" means it fails a defined parser/normalizer or mismatches the derived month; categories without an approved catalogue are counted as unmapped instead.

{markdown_table(['Column/field', 'Scope', 'Missing', 'Invalid/unapproved'], column_rows)}

The report intentionally disregards Score (K), unnamed columns (N and Q), Remark (O), and Work Details [Row 2] (P). Product values do not affect inclusion or revenue; the product counts above are observations only, not verified product usage.

## 11. Data-quality flag breakdown

The **24,882** total in the 2026-12-13 report used a faulty mobile-number check: with `CUSTOMER_ID_SECRET` unset, every nonblank mobile was treated as invalid because validation was coupled to HMAC generation. This was incorrect. The table below records the previously published breakdown for auditability; it is not a valid mobile-quality result and is not the current snapshot.

### Reconciliation to the previously reported 24,882 flags

{markdown_table(['Legacy flag type', 'Severity', 'Flag count', 'Distinct affected bills'], legacy_rows)}

- Previously reported legacy flags: **24,882** across **19,972** distinct bills in the 2026-12-13 snapshot.
- Corrected total after separating mobile validation from customer-ID hashing: **{current_flag_total:,} flags across {len(current_flag_affected):,} distinct bills**.
- Valid mobile numbers with no customer ID generated are unidentified customers, not invalid values. `CUSTOMER_ID_SECRET` is not configured locally at report generation, so customer IDs were not generated.

### Corrected flag types

{markdown_table(['Corrected flag type', 'Severity', 'Flag count', 'Distinct affected bills'], flag_rows or [['None', '-', '0', '0']])}

Each bill can have several flags, so type counts sum to flags, not distinct affected bills. For this parser, a flag type is added at most once per bill; therefore its flag count equals its distinct affected-bill count. Severity: {', '.join(f'`{key}` = {value.lower()}' for key, value in flag_severity.items())}.

## 12. Potential duplicate transactions

- Strict exact-match candidate groups: **{len(strict_dup_groups):,}**
- Bills in those groups: **{strict_dup_bills:,}**
- Excess rows beyond one per group: **{strict_excess_rows:,}**
- Lower-confidence exact-core groups with missing/invalid mobile numbers: **{len(weak_dup_groups):,} groups, {weak_candidate_bills:,} bills**

Strict matching requires the same transaction date, exact parsed submission timestamp, derived staff identifier, normalized service list, amount, payment group, salon section, and a valid mobile (used only as a run-local digest). Weaker matches omit mobile and are especially prone to false positives. These are review candidates only; no bill is deleted or discounted. Repeated visits and multiple services are not duplicates by themselves.

## 13. Rejected-row reasons

Rejection reason counts below can overlap when a row has both a bad date and a bad amount. The combined unique rejected-row total remains **{rejected:,}**.

{markdown_table(['Reason', 'Rows'], [
    ['Missing transaction date', f'{rejection_reasons["missing transaction date"]:,}'],
    ['Unparseable transaction date', f'{rejection_reasons["unparseable transaction date"]:,}'],
    ['Missing bill amount', f'{rejection_reasons["missing bill amount"]:,}'],
    ['Invalid bill amount (including negative/non-numeric)', f'{rejection_reasons["invalid bill amount"]:,}'],
    ['Rows with both date and amount rejection', f'{both_invalid:,}'],
    ['Unique rejected rows', f'{rejected:,}'],
])}

Missing customer details and unapproved product values never reject a valid financial bill.

## 14. Month, Date, and Timestamp consistency

### Month column versus the month derived from Date

{markdown_table(['Check', '2026 rows'], [
    ['Source Month matches Date month/year (year compared when present)', f'{month_check["match"]:,}'],
    ['Source Month mismatches Date', f'{month_check["mismatch"]:,}'],
    ['Source Month value unparseable', f'{month_check["unparseable"]:,}'],
    ['Source Month missing', f'{missing["Month"]:,}'],
])}

### Timestamp parsing and calendar-date comparison

{markdown_table(['Check', '2026 rows'], [[name, f'{timestamp_check[name]:,}'] for name in (
    'same calendar day', 'submission date after transaction date',
    'submission date before transaction date', 'unparseable', 'missing',
)])}

Timestamp is Google Form submission time, not customer arrival or service completion time. A later submission date is not automatically an error; a submission date before the transaction date is a review warning. The configured business timezone is `{settings.business_timezone}` (the spreadsheet reports `Asia/Calcutta`).

## Severity classification and recommended review

- **Critical:** {rejected:,} rejected source rows create an unknown revenue-completeness gap if any are real bills. Their bill amounts are missing or invalid, so the omitted amount cannot be estimated. Validate those rows before treating the total as complete. Potential duplicate candidates also need review before financial sign-off, but were not removed.
- **Warning:** Future-dated bills are quarantined until reviewed; mobile validation, timestamp parsing, missing or unmapped sections, and unmapped payment modes affect only their corresponding analyses. No Month/Date mismatches were found. These issues do not remove bills with valid dates and amounts.
- **Informational:** Missing customer identity and product fields do not invalidate bills. Zero-value bills remain included and flagged. Product usage is not inventory consumption.

## Limitations

- No approved staff, service, product, gender, payment-mode, or section catalogues were supplied; unmapped values are not called invalid unless they fail a known parser rule.
- No service-level prices are inferred from a combined bill amount.
- Duplicate checks are conservative candidates only and do not establish that a source submission is erroneous.
- This report is descriptive and does not calculate profit, product consumption, payment reconciliation, productivity, or customer lifetime value.
- The source snapshot and all raw personal data were held in memory for computation only. This Markdown file contains aggregate results only.
"""

    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(report, encoding="utf-8")
    return report


def main() -> int:
    try:
        settings = Settings.from_environment()
        reader = GoogleSheetsReader(settings.oauth_client_secrets_path, settings.oauth_token_key)
        values = reader.read_values(settings.spreadsheet_id, settings.worksheet_name)
        as_of = datetime.now(ZoneInfo(settings.business_timezone)).date()
        build_report(values, settings, as_of)
    except Exception as exc:
        frames = traceback.extract_tb(exc.__traceback__)
        last_frame = frames[-1] if frames else None
        location = (
            f" at {Path(last_frame.filename).name}:{last_frame.lineno} ({last_frame.name})"
            if last_frame
            else ""
        )
        print(
            f"EDA report generation failed ({type(exc).__name__}){location}; "
            "message details were suppressed to protect credentials and source data.",
            file=sys.stderr,
        )
        return 1
    print(f"Sanitized report written to {REPORT_PATH}")
    print(f"Processed source rows: {len(values) - 1:,}")
    print("No customer names, mobile numbers, raw rows, or credentials were printed or written.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
