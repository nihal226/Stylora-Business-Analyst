"""Timezone-aware reporting period and previous-period utilities."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from stylora_iq.analytics.errors import InvalidAnalyticsFilter
from stylora_iq.analytics.filters import DateRange, Granularity


@dataclass(frozen=True)
class PeriodWindow:
    """Half-open period `[start_date, end_date_exclusive)`."""

    start_date: date
    end_date_exclusive: date

    def __post_init__(self) -> None:
        if type(self.start_date) is not date or type(self.end_date_exclusive) is not date:
            raise InvalidAnalyticsFilter()
        if self.start_date >= self.end_date_exclusive:
            raise InvalidAnalyticsFilter()


def business_date(value: datetime, timezone_name: str = "Asia/Kolkata") -> date:
    """Convert an aware instant to its branch business date."""
    if not isinstance(value, datetime) or value.tzinfo is None:
        raise InvalidAnalyticsFilter()
    try:
        return value.astimezone(ZoneInfo(timezone_name)).date()
    except (ZoneInfoNotFoundError, TypeError):
        raise InvalidAnalyticsFilter() from None


def period_for(value: date, granularity: Granularity) -> PeriodWindow:
    """Return the aligned calendar bucket containing a local business date."""
    if type(value) is not date:
        raise InvalidAnalyticsFilter()
    granularity = _granularity(granularity)
    if granularity is Granularity.DAILY:
        start = value
        end = start + timedelta(days=1)
    elif granularity is Granularity.WEEKLY:
        start = value - timedelta(days=value.weekday())
        end = start + timedelta(days=7)
    elif granularity is Granularity.MONTHLY:
        start = value.replace(day=1)
        end = _shift_month(start, 1)
    elif granularity is Granularity.QUARTERLY:
        quarter_month = ((value.month - 1) // 3) * 3 + 1
        start = value.replace(month=quarter_month, day=1)
        end = _shift_month(start, 3)
    else:
        start = value.replace(month=1, day=1)
        end = start.replace(year=start.year + 1)
    return PeriodWindow(start, end)


def previous_period(value: date, granularity: Granularity) -> PeriodWindow:
    """Return the full calendar bucket immediately before the bucket containing value."""
    current = period_for(value, granularity)
    granularity = _granularity(granularity)
    if granularity is Granularity.DAILY:
        start = current.start_date - timedelta(days=1)
    elif granularity is Granularity.WEEKLY:
        start = current.start_date - timedelta(days=7)
    elif granularity is Granularity.MONTHLY:
        start = _shift_month(current.start_date, -1)
    elif granularity is Granularity.QUARTERLY:
        start = _shift_month(current.start_date, -3)
    else:
        start = current.start_date.replace(year=current.start_date.year - 1)
    return PeriodWindow(start, current.start_date)


def previous_comparable_period(date_range: DateRange) -> PeriodWindow:
    """Return the immediately preceding range with the same inclusive duration."""
    if not isinstance(date_range, DateRange):
        raise InvalidAnalyticsFilter()
    duration_days = (date_range.end_date - date_range.start_date).days + 1
    return PeriodWindow(
        date_range.start_date - timedelta(days=duration_days),
        date_range.start_date,
    )


def month_to_date_period(end_date: date) -> PeriodWindow:
    """Return the current month from its first day through end_date inclusive."""
    current = period_for(end_date, Granularity.MONTHLY)
    return PeriodWindow(current.start_date, end_date + timedelta(days=1))


def year_to_date_period(end_date: date) -> PeriodWindow:
    """Return the current year from January 1 through end_date inclusive."""
    current = period_for(end_date, Granularity.YEARLY)
    return PeriodWindow(current.start_date, end_date + timedelta(days=1))


def _granularity(value: Granularity) -> Granularity:
    try:
        return Granularity(value)
    except (TypeError, ValueError):
        raise InvalidAnalyticsFilter() from None


def _shift_month(value: date, months: int) -> date:
    month_index = value.year * 12 + (value.month - 1) + months
    year, zero_based_month = divmod(month_index, 12)
    return date(year, zero_based_month + 1, 1)
