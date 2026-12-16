"""Shared analytics settings, independent of OAuth and ingestion configuration."""

from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from stylora_iq.analytics.errors import AnalyticsConfigurationInvalid


@dataclass(frozen=True)
class AnalyticsConfig:
    data_start_date: date = date(2026, 1, 1)
    default_timezone: str = "Asia/Kolkata"
    customer_recent_days: int = 30
    customer_inactive_days: int = 90
    customer_dormant_days: int = 180
    customer_cohort_horizon_months: int = 3
    trend_rolling_periods: int = 3
    anomaly_min_history: int = 7
    anomaly_mad_threshold: Decimal = Decimal("3.5")

    def __post_init__(self) -> None:
        if type(self.data_start_date) is not date:
            raise AnalyticsConfigurationInvalid()
        try:
            ZoneInfo(self.default_timezone)
        except (ZoneInfoNotFoundError, TypeError):
            raise AnalyticsConfigurationInvalid() from None
        thresholds = (
            self.customer_recent_days,
            self.customer_inactive_days,
            self.customer_dormant_days,
        )
        if (
            any(type(value) is not int or value < 0 for value in thresholds)
            or not (
                self.customer_recent_days
                < self.customer_inactive_days
                < self.customer_dormant_days
            )
            or type(self.customer_cohort_horizon_months) is not int
            or self.customer_cohort_horizon_months < 0
            or type(self.trend_rolling_periods) is not int
            or self.trend_rolling_periods < 1
            or type(self.anomaly_min_history) is not int
            or self.anomaly_min_history < 2
            or type(self.anomaly_mad_threshold) is not Decimal
            or not self.anomaly_mad_threshold.is_finite()
            or self.anomaly_mad_threshold <= 0
        ):
            raise AnalyticsConfigurationInvalid()

    @classmethod
    def from_environment(cls) -> "AnalyticsConfig":
        """Load only analytics settings; never require Google OAuth configuration."""
        start_text = os.getenv("DATA_START_DATE", "2026-01-01")
        timezone_name = os.getenv("BUSINESS_TIMEZONE", "Asia/Kolkata")
        recent_text = os.getenv("CUSTOMER_RECENT_DAYS", "30")
        inactive_text = os.getenv("CUSTOMER_INACTIVE_DAYS", "90")
        dormant_text = os.getenv("CUSTOMER_DORMANT_DAYS", "180")
        horizon_text = os.getenv("CUSTOMER_COHORT_HORIZON_MONTHS", "3")
        rolling_text = os.getenv("TREND_ROLLING_PERIODS", "3")
        history_text = os.getenv("ANOMALY_MIN_HISTORY", "7")
        threshold_text = os.getenv("ANOMALY_MAD_THRESHOLD", "3.5")
        try:
            start_date = date.fromisoformat(start_text)
            recent_days = int(recent_text)
            inactive_days = int(inactive_text)
            dormant_days = int(dormant_text)
            horizon_months = int(horizon_text)
            rolling_periods = int(rolling_text)
            min_history = int(history_text)
            mad_threshold = Decimal(threshold_text)
        except (TypeError, ValueError, InvalidOperation):
            raise AnalyticsConfigurationInvalid() from None
        return cls(
            data_start_date=start_date,
            default_timezone=timezone_name,
            customer_recent_days=recent_days,
            customer_inactive_days=inactive_days,
            customer_dormant_days=dormant_days,
            customer_cohort_horizon_months=horizon_months,
            trend_rolling_periods=rolling_periods,
            anomaly_min_history=min_history,
            anomaly_mad_threshold=mad_threshold,
        )
