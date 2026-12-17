"""Decimal-preserving Indian Rupee and metric formatting helpers."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from zoneinfo import ZoneInfo


def to_decimal(value: Decimal | int | str | None) -> Decimal | None:
    if value is None:
        return None
    if isinstance(value, Decimal):
        return value
    if isinstance(value, int) and not isinstance(value, bool):
        return Decimal(value)
    if isinstance(value, str):
        try:
            return Decimal(value)
        except InvalidOperation:
            return None
    return None


def _indian_integer_grouping(digits: str) -> str:
    """Group integer digits using the Indian numbering system (xx,xx,xxx)."""
    if len(digits) <= 3:
        return digits
    last_three = digits[-3:]
    leading = digits[:-3]
    groups: list[str] = []
    while len(leading) > 2:
        groups.append(leading[-2:])
        leading = leading[:-2]
    if leading:
        groups.append(leading)
    groups.reverse()
    return ",".join(groups) + "," + last_three


def format_inr(
    value: Decimal | int | str | None,
    *,
    unavailable: str = "Unavailable",
) -> str:
    amount = to_decimal(value)
    if amount is None or not amount.is_finite():
        return unavailable
    quantized = amount.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    sign = "-" if quantized < 0 else ""
    abs_text = format(abs(quantized), "f")
    integer_part, fractional_part = abs_text.split(".")
    grouped = _indian_integer_grouping(integer_part)
    return f"{sign}₹{grouped}.{fractional_part}"


def format_decimal_value(
    value: Decimal | int | str | None,
    *,
    decimals: int = 2,
    suffix: str = "",
    unavailable: str = "Unavailable",
) -> str:
    amount = to_decimal(value)
    if amount is None or not amount.is_finite():
        return unavailable
    quantum = Decimal("1") if decimals == 0 else Decimal("1." + "0" * decimals)
    quantized = amount.quantize(quantum, rounding=ROUND_HALF_UP)
    return f"{format(quantized, 'f')}{suffix}"


def format_percent(
    value: Decimal | int | str | None,
    *,
    signed: bool = False,
    unavailable: str = "Unavailable",
) -> str:
    amount = to_decimal(value)
    if amount is None or not amount.is_finite():
        return unavailable
    quantized = amount.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    prefix = "+" if signed and quantized > 0 else ""
    return f"{prefix}{format(quantized, 'f')}%"


def format_int(
    value: int | None,
    *,
    unavailable: str = "Unavailable",
) -> str:
    if value is None:
        return unavailable
    return f"{value:,}"


def format_duration_seconds(seconds: int | float | None) -> str:
    if seconds is None:
        return "Unavailable"
    total = max(0, int(seconds))
    days, rem = divmod(total, 86400)
    hours, rem = divmod(rem, 3600)
    minutes, secs = divmod(rem, 60)
    if days > 0:
        return f"{days}d {hours}h"
    if hours > 0:
        return f"{hours}h {minutes}m"
    if minutes > 0:
        return f"{minutes}m {secs}s"
    return f"{secs}s"


def format_timestamp(
    value: datetime | None,
    *,
    timezone_name: str = "Asia/Kolkata",
    unavailable: str = "Unavailable",
) -> str:
    if value is None:
        return unavailable
    if value.tzinfo is None:
        return value.strftime("%Y-%m-%d %H:%M:%S")
    local_dt = value.astimezone(ZoneInfo(timezone_name))
    return local_dt.strftime("%Y-%m-%d %H:%M:%S %Z")
