
from __future__ import annotations

import unittest
from pathlib import Path

from streamlit.testing.v1 import AppTest

from dashboard.config import DashboardConfig
from tests.dashboard_fixtures import FakeDashboardService


APP_PATH = str(
    Path(__file__).resolve().parents[1] / "dashboard" / "app.py"
)


class DashboardPagesTests(unittest.TestCase):

    def _run_app(
        self,
        *,
        available: bool = True,
        empty: bool = False,
        page_path: str | None = None,
    ) -> AppTest:

        at = AppTest.from_file(APP_PATH)

        at.session_state["_stylora_service_factory"] = (
            lambda _db: FakeDashboardService(
                available=available,
                empty=empty,
            )
        )

        at.session_state["_stylora_dashboard_config"] = (
            DashboardConfig(database_name="stylora_iq_test")
        )

        at.run(timeout=20)

        if page_path:
            at.switch_page(page_path)
            at.run(timeout=20)

        return at

    def test_overview_renders_kpis_and_handles_unavailable_checkpoint(
        self,
    ) -> None:

        at = self._run_app()

        at.radio(
            key="overview_reporting_scope"
        ).set_value("Selected Branch").run(timeout=20)

        self.assertFalse(at.exception)
        print("\n--- CONSOLIDATED OVERVIEW DEBUG ---")
        print("Metrics:", [(m.label, m.value) for m in at.metric])
        print("Errors:", [e.value for e in at.error])
        print("Warnings:", [w.value for w in at.warning])
        print("Info:", [i.value for i in at.info])

        metric_values = {
            m.label: m.value for m in at.metric
        }

        self.assertEqual(
            metric_values["Recorded Revenue"],
            "\u20b912,000.00",
        )

        self.assertEqual(
            metric_values["Total Bills"],
            "12",
        )

        self.assertEqual(
            metric_values["Repeat Customers"],
            "3",
        )

        unavailable = self._run_app(available=False)

        unavailable.radio(
            key="overview_reporting_scope"
        ).set_value("Selected Branch").run(timeout=20)

        self.assertFalse(unavailable.exception)

        self.assertTrue(
            any(
                "unavailable" in w.value.casefold()
                for w in unavailable.warning
            )
        )

    def test_consolidated_overview_renders_kpis(self) -> None:

        at = self._run_app()

        at.radio(
            key="overview_reporting_scope"
        ).set_value("All Branches").run(timeout=20)

        self.assertFalse(at.exception)

        metric_values = {
            m.label: m.value for m in at.metric
        }

        self.assertEqual(
            metric_values["Total Recorded Revenue"],
            "\u20b912,000.00",
        )

        self.assertEqual(
            metric_values["Total Bills"],
            "12",
        )

        self.assertEqual(
            metric_values["Average Bill Value"],
            "\u20b91,000.00",
        )

        self.assertEqual(
            metric_values["Available Branches"],
            "1/1",
        )

    def test_consolidated_overview_handles_unavailable_data(
        self,
    ) -> None:

        at = self._run_app(available=False)

        at.radio(
            key="overview_reporting_scope"
        ).set_value("All Branches").run(timeout=20)

        self.assertFalse(at.exception)

        self.assertTrue(
            any(
                "no synchronized branch data" in w.value.casefold()
                for w in at.warning
            )
        )

    def test_revenue_page_renders_and_handles_empty_period(
        self,
    ) -> None:

        at = self._run_app(
            page_path="pages/revenue.py"
        )

        self.assertFalse(at.exception)

        metric_values = {
            m.label: m.value for m in at.metric
        }

        self.assertEqual(
            metric_values["MTD Revenue"],
            "\u20b94,000.00",
        )

        self.assertEqual(
            metric_values["YTD Revenue"],
            "\u20b912,000.00",
        )

        self.assertEqual(
            metric_values["Unidentified-Customer Revenue"],
            "\u20b91,500.00",
        )

        empty_at = self._run_app(
            empty=True,
            page_path="pages/revenue.py",
        )

        self.assertFalse(empty_at.exception)

        self.assertTrue(
            any(
                "no active revenue" in item.value.casefold()
                for item in empty_at.info
            )
        )

    def test_customers_and_rfm_pages_render_without_exposing_pseudonyms(
        self,
    ) -> None:

        cust_at = self._run_app(
            page_path="pages/customers.py"
        )

        self.assertFalse(cust_at.exception)

        cust_metrics = {
            m.label: m.value for m in cust_at.metric
        }

        self.assertEqual(
            cust_metrics["Distinct Identified Customers"],
            "6",
        )

        self.assertEqual(
            cust_metrics["Period Retention Rate"],
            "40.00%",
        )

        self.assertNotIn(
            "cust_",
            " ".join(
                m.value for m in cust_at.markdown
            ),
        )

        rfm_at = self._run_app(
            page_path="pages/rfm.py"
        )

        self.assertFalse(rfm_at.exception)

        rfm_metrics = {
            m.label: m.value for m in rfm_at.metric
        }

        self.assertEqual(
            rfm_metrics["Eligible Identified Customers"],
            "6",
        )

        self.assertEqual(
            rfm_metrics["Eligible Recorded Revenue"],
            "\u20b910,500.00",
        )

        self.assertEqual(
            rfm_metrics["Scoring Method"],
            "distinct_value_rank",
        )

    def test_services_staff_and_payments_pages_render_and_preserve_restrictions(
        self,
    ) -> None:

        svc_at = self._run_app(
            page_path="pages/services.py"
        )

        self.assertFalse(svc_at.exception)

        svc_metrics = {
            m.label: m.value for m in svc_at.metric
        }

        self.assertEqual(
            svc_metrics["Total Service Occurrences"],
            "15",
        )

        self.assertEqual(
            svc_metrics["Total Active Bills"],
            "12",
        )

        staff_at = self._run_app(
            page_path="pages/staff.py"
        )

        self.assertFalse(staff_at.exception)

        staff_metrics = {
            m.label: m.value for m in staff_at.metric
        }

        self.assertEqual(
            staff_metrics["Observed Staff Identifiers"],
            "2",
        )

        self.assertEqual(
            staff_metrics["Staff-Associated Revenue"],
            "\u20b912,000.00",
        )

        pay_at = self._run_app(
            page_path="pages/payments.py"
        )

        self.assertFalse(pay_at.exception)

        pay_metrics = {
            m.label: m.value for m in pay_at.metric
        }

        self.assertEqual(
            pay_metrics["Payment-Associated Revenue"],
            "\u20b912,000.00",
        )

        self.assertEqual(
            pay_metrics["Unmapped Payment Labels"],
            "2",
        )


if __name__ == "__main__":
    unittest.main()
