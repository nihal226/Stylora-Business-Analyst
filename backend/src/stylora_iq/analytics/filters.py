"""Validated branch, date-range and reporting-granularity filters."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from enum import Enum

from stylora_iq.analytics.config import AnalyticsConfig
from stylora_iq.analytics.errors import InvalidAnalyticsFilter


class Granularity(str, Enum):
    DAILY = "day"
    WEEKLY = "week"
    MONTHLY = "month"
    QUARTERLY = "quarter"
    YEARLY = "year"


@dataclass(frozen=True)
class DateRange:
    """Inclusive business-date range."""

    start_date: date
    end_date: date

    def __post_init__(self) -> None:
        if type(self.start_date) is not date or type(self.end_date) is not date:
            raise InvalidAnalyticsFilter()
        if self.start_date > self.end_date:
            raise InvalidAnalyticsFilter()


@dataclass(frozen=True)
class AnalyticsFilters:
    branch_id: str
    date_range: DateRange
    granularity: Granularity = Granularity.MONTHLY

    def __post_init__(self) -> None:
        if not isinstance(self.branch_id, str) or not re.fullmatch(r"[A-Z0-9]{2,32}", self.branch_id):
            raise InvalidAnalyticsFilter()
        try:
            object.__setattr__(self, "granularity", Granularity(self.granularity))
        except (TypeError, ValueError):
            raise InvalidAnalyticsFilter() from None

    def validate(self, config: AnalyticsConfig) -> None:
        if self.date_range.start_date < config.data_start_date:
            raise InvalidAnalyticsFilter()


@dataclass(frozen=True)
class BranchAnalyticsFilters:
    branch_ids: tuple[str, ...]
    date_range: DateRange
    granularity: Granularity = Granularity.MONTHLY

    def __post_init__(self) -> None:
        if (
            not isinstance(self.branch_ids, tuple)
            or not self.branch_ids
            or len(set(self.branch_ids)) != len(self.branch_ids)
            or any(
                not isinstance(branch_id, str)
                or not re.fullmatch(r"[A-Z0-9]{2,32}", branch_id)
                for branch_id in self.branch_ids
            )
        ):
            raise InvalidAnalyticsFilter()
        try:
            object.__setattr__(self, "granularity", Granularity(self.granularity))
        except (TypeError, ValueError):
            raise InvalidAnalyticsFilter() from None

    def validate(self, config: AnalyticsConfig) -> None:
        if self.date_range.start_date < config.data_start_date:
            raise InvalidAnalyticsFilter()
