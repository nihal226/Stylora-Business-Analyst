"""Dashboard configuration, date presets, and loopback runtime settings."""

from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import date, timedelta
from zoneinfo import ZoneInfo

from dotenv import load_dotenv

from stylora_iq.analytics.filters import Granularity


DATE_PRESETS: tuple[str, ...] = (
    "All Pilot (2026+)",
    "Year to Date (YTD)",
    "Current Month (MTD)",
    "Last 30 Days",
    "Last 90 Days",
    "Previous Month",
    "Custom",
)

GRANULARITY_OPTIONS: dict[str, Granularity] = {
    "Daily": Granularity.DAILY,
    "Weekly": Granularity.WEEKLY,
    "Monthly": Granularity.MONTHLY,
    "Quarterly": Granularity.QUARTERLY,
    "Yearly": Granularity.YEARLY,
}


@dataclass(frozen=True)
class DashboardConfig:
    app_title: str = "STYLORA IQ"
    app_subtitle: str = "Salon Business Intelligence"
    default_branch_id: str = "PKPLY"
    data_start_date: date = date(2026, 1, 1)
    business_timezone: str = "Asia/Kolkata"
    database_name: str = "stylora_iq"
    sync_interval_seconds: int = 300
    cache_ttl_seconds: int = 300
    cache_max_entries: int = 128
    bind_address: str = "127.0.0.1"

    @classmethod
    def from_environment(cls) -> "DashboardConfig":
        load_dotenv()
        start_text = os.getenv("DATA_START_DATE", "2026-01-01")
        try:
            start_date = date.fromisoformat(start_text)
        except ValueError:
            start_date = date(2026, 1, 1)
        try:
            sync_interval = int(os.getenv("SYNC_INTERVAL_SECONDS", "300"))
        except ValueError:
            sync_interval = 300
        db_name = os.getenv("STYLORA_DASHBOARD_DB") or os.getenv("DATABASE_NAME", "stylora_iq")
        return cls(
            default_branch_id=os.getenv("BRANCH_ID", "PKPLY").strip().upper() or "PKPLY",
            data_start_date=start_date,
            business_timezone=os.getenv("BUSINESS_TIMEZONE", "Asia/Kolkata"),
            database_name=db_name,
            sync_interval_seconds=max(30, sync_interval),
        )

    def today_business_date(self) -> date:
        from datetime import datetime

        return datetime.now(ZoneInfo(self.business_timezone)).date()


def resolve_date_preset(
    preset: str,
    *,
    reference_date: date,
    min_date: date,
) -> tuple[date, date]:
    """Return inclusive (start_date, end_date) clamped to min_date."""
    end_date = max(reference_date, min_date)
    if preset == "Year to Date (YTD)":
        start_date = date(end_date.year, 1, 1)
    elif preset == "Current Month (MTD)":
        start_date = end_date.replace(day=1)
    elif preset == "Last 30 Days":
        start_date = end_date - timedelta(days=29)
    elif preset == "Last 90 Days":
        start_date = end_date - timedelta(days=89)
    elif preset == "Previous Month":
        first_of_month = end_date.replace(day=1)
        prev_end = first_of_month - timedelta(days=1)
        prev_start = prev_end.replace(day=1)
        if prev_end < min_date:
            return min_date, end_date
        return max(prev_start, min_date), prev_end
    else:
        start_date = min_date
    return max(start_date, min_date), end_date
