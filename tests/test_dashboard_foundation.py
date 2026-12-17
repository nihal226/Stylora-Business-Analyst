from __future__ import annotations

import os
import tomllib
import unittest
import uuid
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from dashboard.config import DashboardConfig, resolve_date_preset
from dashboard.formatting import (
    format_decimal_value,
    format_duration_seconds,
    format_inr,
    format_int,
    format_percent,
    format_timestamp,
)
from stylora_iq.analytics.schemas import BranchSummaryOption, DataFreshness


class FakeFoundationService:
    def list_branches(self) -> tuple[BranchSummaryOption, ...]:
        return (
            BranchSummaryOption(
                branch_id="PKPLY",
                branch_code="PKPLY",
                branch_name="STYLORA_PKPLY",
                business_timezone="Asia/Kolkata",
                currency_code="INR",
                latest_observed_sync_run_id=uuid.UUID("ef39e785-d4d1-4d76-9082-aab86337aaf0"),
                latest_applied_sync_run_id=uuid.UUID("ef39e785-d4d1-4d76-9082-aab86337aaf0"),
                applied_status="no_change",
                applied_at=datetime(2026, 12, 14, 10, 0, tzinfo=timezone.utc),
            ),
        )

    def get_freshness(self, branch_id: str) -> DataFreshness:
        _ = branch_id
        return DataFreshness(
            available=True,
            reason_code=None,
            applied_sync_run_id=uuid.UUID("ef39e785-d4d1-4d76-9082-aab86337aaf0"),
            applied_status="no_change",
            applied_at=datetime(2026, 12, 14, 10, 0, tzinfo=timezone.utc),
            age_seconds=120,
        )


class DashboardFoundationTests(unittest.TestCase):
    def test_streamlit_config_binds_localhost_only(self) -> None:
        config_path = Path(".streamlit/config.toml")
        self.assertTrue(config_path.is_file())
        data = tomllib.loads(config_path.read_text(encoding="utf-8"))
        self.assertEqual(data["server"]["address"], "127.0.0.1")
        self.assertTrue(data["server"]["headless"])
        self.assertTrue(data["server"]["enableCORS"])
        self.assertEqual(
            data["server"]["corsAllowedOrigins"],
            ["http://127.0.0.1:8501", "http://localhost:8501"],
        )
        self.assertTrue(data["server"]["enableXsrfProtection"])
        self.assertFalse(data["browser"]["gatherUsageStats"])

    def test_inr_and_metric_formatting_preserves_decimal_precision(self) -> None:
        self.assertEqual(format_inr(Decimal("6994415.00")), "₹69,94,415.00")
        self.assertEqual(format_inr("349.755"), "₹349.76")
        self.assertEqual(format_inr(Decimal("-1250.50")), "-₹1,250.50")
        self.assertEqual(format_inr(Decimal("0.00")), "₹0.00")
        self.assertEqual(format_inr(None), "Unavailable")
        self.assertEqual(format_percent(Decimal("12.345"), signed=True), "+12.35%")
        self.assertEqual(format_percent(None), "Unavailable")
        self.assertEqual(format_decimal_value("2.345"), "2.35")
        self.assertEqual(format_int(19998), "19,998")
        self.assertEqual(format_duration_seconds(3665), "1h 1m")
        self.assertIn("IST", format_timestamp(datetime(2026, 12, 14, 10, 0, tzinfo=timezone.utc)))

    def test_date_presets_respect_minimum_pilot_date(self) -> None:
        ref = date(2026, 12, 16)
        min_d = date(2026, 1, 1)
        self.assertEqual(resolve_date_preset("All Pilot (2026+)", reference_date=ref, min_date=min_d), (date(2026, 1, 1), ref))
        self.assertEqual(resolve_date_preset("Current Month (MTD)", reference_date=ref, min_date=min_d), (date(2026, 12, 1), ref))
        self.assertEqual(resolve_date_preset("Last 30 Days", reference_date=ref, min_date=min_d), (date(2026, 11, 17), ref))
        self.assertEqual(resolve_date_preset("Previous Month", reference_date=ref, min_date=min_d), (date(2026, 11, 1), date(2026, 11, 30)))

    def test_dashboard_config_from_environment(self) -> None:
        with patch("dashboard.config.load_dotenv"), patch.dict(
            os.environ,
            {"BRANCH_ID": "pkply", "DATA_START_DATE": "2026-01-01", "DATABASE_NAME": "stylora_iq_test"},
            clear=True,
        ):
            cfg = DashboardConfig.from_environment()
        self.assertEqual(cfg.default_branch_id, "PKPLY")
        self.assertEqual(cfg.database_name, "stylora_iq_test")
        self.assertEqual(cfg.bind_address, "127.0.0.1")

    def test_apptest_renders_foundation_with_synthetic_service(self) -> None:
        app_path = Path(__file__).resolve().parents[1] / "dashboard" / "app.py"
        at = AppTest.from_file(str(app_path))
        at.session_state["_stylora_service_factory"] = lambda _db: FakeFoundationService()
        at.session_state["_stylora_dashboard_config"] = DashboardConfig(database_name="stylora_iq_test")
        at.run(timeout=15)
        self.assertFalse(at.exception)
        self.assertEqual(at.session_state["_active_filters"].branch_id, "PKPLY")


if __name__ == "__main__":
    unittest.main()
