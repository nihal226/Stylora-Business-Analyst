"""Synthetic PostgreSQL integration checks; never point these at stylora_iq."""

from __future__ import annotations

import os
import unittest
import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import text
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.orm import Session
from types import SimpleNamespace

from stylora_iq.db.connection import create_app_engine, create_migration_engine
from stylora_iq.db.models import (
    Branch,
    Customer,
    DataQualityIssue,
    PaymentMode,
    SalonSection,
    Service,
    Staff,
    RejectedRow,
    SyncReviewCandidate,
    SyncRun,
    Transaction,
    TransactionService,
)
from stylora_iq.analytics import (
    AnalyticsConfig,
    AnalyticsFilters,
    AnalyticsService,
    BranchAnalyticsFilters,
    DateRange,
    Granularity,
)
from stylora_iq.analytics.service import read_only_connection
from stylora_iq.pipeline import prepare_snapshot, persist_initial_snapshot
from datetime import date as dt_date


TEST_DATABASE = "stylora_iq_test"
RUN_TESTS = os.getenv("STYLORA_RUN_DB_TESTS") == "1"


@unittest.skipUnless(RUN_TESTS, "Set STYLORA_RUN_DB_TESTS=1 to run against the isolated PostgreSQL test database.")
class PostgreSQLIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app_engine = create_app_engine(database_name=TEST_DATABASE)
        cls.migration_engine = create_migration_engine(database_name=TEST_DATABASE)
        with cls.app_engine.connect() as connection:
            current = connection.execute(text("SELECT current_database() ")).scalar_one()
            if current != TEST_DATABASE:
                raise RuntimeError("Integration test target is not stylora_iq_test; refusing to continue.")
            exists = connection.execute(text("SELECT to_regclass('stylora.transactions') IS NOT NULL")).scalar_one()
            if not exists:
                raise RuntimeError("Test schema is not migrated; run the test-database upgrade first.")

    def setUp(self) -> None:
        self.connection = self.app_engine.connect()
        self.outer_transaction = self.connection.begin()
        self.session = Session(bind=self.connection)

    def tearDown(self) -> None:
        self.session.close()
        if self.outer_transaction.is_active:
            self.outer_transaction.rollback()
        self.connection.close()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.app_engine.dispose()
        cls.migration_engine.dispose()

    def _sync_run(self) -> SyncRun:
        run = SyncRun(branch_id="PKPLY", status="succeeded")
        self.session.add(run)
        self.session.flush()
        return run

    def _add_transaction(
        self,
        run: SyncRun,
        *,
        transaction_date: date,
        amount: Decimal,
        is_active: bool = True,
        customer_id: str | None = None,
    ) -> Transaction:
        transaction = Transaction(
            branch_id="PKPLY",
            transaction_date=transaction_date,
            bill_amount_inr=amount,
            sync_run_id=run.sync_run_id,
            source_fingerprint=uuid.uuid4().hex + uuid.uuid4().hex,
            occurrence_id=1,
            is_active=is_active,
            customer_id=customer_id,
        )
        self.session.add(transaction)
        return transaction

    def _cleanup_catalogue_rows(
        self,
        payment_mode_id: uuid.UUID,
        salon_section_id: uuid.UUID,
    ) -> None:
        with self.migration_engine.begin() as cleanup:
            cleanup.execute(
                PaymentMode.__table__.delete().where(
                    PaymentMode.payment_mode_id == payment_mode_id,
                ),
            )
            cleanup.execute(
                SalonSection.__table__.delete().where(
                    SalonSection.section_id == salon_section_id,
                ),
            )

    def _cleanup_branch(self, branch_id: str) -> None:
        with self.migration_engine.begin() as cleanup:
            cleanup.execute(
                Branch.__table__.delete().where(Branch.branch_id == branch_id),
            )

    def _cleanup_dimension_catalogue_rows(
        self,
        service_ids: tuple[uuid.UUID, ...],
        payment_mode_ids: tuple[uuid.UUID, ...],
        salon_section_ids: tuple[uuid.UUID, ...],
    ) -> None:
        with self.migration_engine.begin() as cleanup:
            cleanup.execute(
                Service.__table__.delete().where(
                    Service.service_id.in_(service_ids),
                ),
            )
            cleanup.execute(
                PaymentMode.__table__.delete().where(
                    PaymentMode.payment_mode_id.in_(payment_mode_ids),
                ),
            )
            cleanup.execute(
                SalonSection.__table__.delete().where(
                    SalonSection.section_id.in_(salon_section_ids),
                ),
            )

    def test_initial_persistence_is_atomic_and_reconciles_one_bill_with_multiple_services(self) -> None:
        headers = [""] * 17
        for index, label in {1:"Date",2:"Timestamp",4:"Mobile Number",5:"Gender",6:"Staff Name",7:"Work Details [Row 1]",8:"Bill Amount",9:"Payment Mode",12:"Service At"}.items():
            headers[index] = label
        row = [""] * 17
        row[1], row[2], row[3], row[4] = "02/04/2026", "02/04/2026 10:15:00", "Synthetic Customer", "9876543210"
        row[5], row[6], row[7], row[8], row[9], row[12] = "Female", "Synthetic Staff", "Synthetic A, Synthetic B", "18.95", "Unmapped synthetic tender", "Unknown synthetic section"
        settings = SimpleNamespace(branch_id="PKPLY", data_start_date=dt_date(2026,1,1), customer_id_secret="synthetic-test-key", spreadsheet_locale="en_US", business_timezone="Asia/Kolkata")
        snapshot = prepare_snapshot([headers,row], settings, as_of_date=dt_date(2026,12,1))
        self.session.scalar(text("SELECT branch_id FROM stylora.branches WHERE branch_id='PKPLY'"))
        run_id, reconciled = persist_initial_snapshot(self.session, snapshot)
        self.assertEqual(reconciled.transaction_count, 1)
        self.assertEqual(reconciled.revenue, Decimal("18.95"))
        self.assertEqual(self.session.execute(text("SELECT count(*) FROM stylora.transaction_services WHERE transaction_id=(SELECT transaction_id FROM stylora.transactions WHERE sync_run_id=:run)"), {"run":run_id}).scalar_one(), 2)
        self.assertEqual(self.session.execute(text("SELECT count(*) FROM stylora.transactions WHERE sync_run_id=:run"), {"run":run_id}).scalar_one(), 1)
        # The enclosing synthetic test transaction is rolled back in tearDown.

    def test_decimal_amount_and_multiple_services_preserve_one_bill(self) -> None:
        run = self._sync_run()
        transaction = Transaction(
            branch_id="PKPLY",
            transaction_date=date(2026, 4, 2),
            bill_amount_inr=Decimal("18.95"),
            sync_run_id=run.sync_run_id,
            source_fingerprint=uuid.uuid4().hex + uuid.uuid4().hex,
            occurrence_id=1,
        )
        transaction.services.extend([
            TransactionService(branch_id="PKPLY", ordinal=1, source_label="Synthetic service A"),
            TransactionService(branch_id="PKPLY", ordinal=2, source_label="Synthetic service B"),
        ])
        self.session.add(transaction)
        self.session.flush()
        result = self.session.execute(
            text("SELECT bill_amount_inr FROM stylora.transactions WHERE transaction_id=:id"),
            {"id": transaction.transaction_id},
        ).scalar_one()
        service_count = self.session.execute(
            text("SELECT count(*) FROM stylora.transaction_services WHERE transaction_id=:id"),
            {"id": transaction.transaction_id},
        ).scalar_one()
        self.assertEqual(result, Decimal("18.95"))
        self.assertEqual(service_count, 2)

    def test_negative_bill_amount_is_rejected(self) -> None:
        run = self._sync_run()
        self.session.add(Transaction(
            branch_id="PKPLY", transaction_date=date(2026, 4, 2),
            bill_amount_inr=Decimal("-0.01"), sync_run_id=run.sync_run_id,
            source_fingerprint=uuid.uuid4().hex + uuid.uuid4().hex, occurrence_id=1,
        ))
        with self.assertRaises(IntegrityError):
            self.session.flush()

    def test_customer_from_another_branch_is_rejected(self) -> None:
        branch_id = "TST" + uuid.uuid4().hex[:8].upper()
        customer_id = "cust_" + uuid.uuid4().hex + uuid.uuid4().hex
        with self.migration_engine.begin() as setup:
            setup.execute(Branch.__table__.insert().values(
                branch_id=branch_id, branch_code=branch_id, branch_name="Synthetic Test Branch"
            ))
            setup.execute(Customer.__table__.insert().values(
                branch_id=branch_id, customer_id=customer_id
            ))
        try:
            run = self._sync_run()
            self.session.add(Transaction(
                branch_id="PKPLY", customer_id=customer_id,
                transaction_date=date(2026, 4, 2),
                bill_amount_inr=Decimal("1.00"), sync_run_id=run.sync_run_id,
                source_fingerprint=uuid.uuid4().hex + uuid.uuid4().hex, occurrence_id=1,
            ))
            with self.assertRaises(IntegrityError):
                self.session.flush()
        finally:
            with self.migration_engine.begin() as cleanup:
                cleanup.execute(text("DELETE FROM stylora.customers WHERE branch_id=:branch_id"), {"branch_id": branch_id})
                cleanup.execute(text("DELETE FROM stylora.branches WHERE branch_id=:branch_id"), {"branch_id": branch_id})

    def test_runtime_audit_permissions_are_append_only(self) -> None:
        row = self.session.execute(text("""
            SELECT has_table_privilege(current_user, 'stylora.audit_logs', 'SELECT'),
                   has_table_privilege(current_user, 'stylora.audit_logs', 'INSERT'),
                   has_table_privilege(current_user, 'stylora.audit_logs', 'UPDATE'),
                   has_table_privilege(current_user, 'stylora.audit_logs', 'DELETE'),
                   has_table_privilege(current_user, 'stylora.transaction_revisions', 'UPDATE'),
                   has_table_privilege(current_user, 'stylora.transaction_revisions', 'DELETE'),
                   has_column_privilege(current_user, 'stylora.branches', 'latest_observed_sync_run_id', 'UPDATE'),
                   has_column_privilege(current_user, 'stylora.branches', 'branch_name', 'UPDATE')
        """)).one()
        self.assertEqual(tuple(row), (True, True, False, False, False, False, True, False))
        for statement in (
            "UPDATE stylora.audit_logs SET action='synthetic' WHERE false",
            "DELETE FROM stylora.audit_logs WHERE false",
            "UPDATE stylora.transaction_revisions SET reason_code='synthetic' WHERE false",
            "DELETE FROM stylora.transaction_revisions WHERE false",
        ):
            with self.assertRaises(DBAPIError):
                with self.connection.begin_nested():
                    self.connection.execute(text(statement))

    def test_analytics_counts_active_zero_and_unidentified_bills_without_service_inflation(self) -> None:
        run = self._sync_run()
        branch = self.session.get(Branch, "PKPLY")
        branch.latest_applied_sync_run_id = run.sync_run_id
        run.finished_at = datetime.now(timezone.utc)
        customer_id = "cust_" + uuid.uuid4().hex + uuid.uuid4().hex
        self.session.add(Customer(branch_id="PKPLY", customer_id=customer_id))
        payment_mode_id = uuid.uuid4()
        salon_section_id = uuid.uuid4()
        with self.migration_engine.begin() as setup:
            setup.execute(PaymentMode.__table__.insert().values(
                payment_mode_id=payment_mode_id,
                canonical_label="Synthetic payment " + uuid.uuid4().hex,
            ))
            setup.execute(SalonSection.__table__.insert().values(
                section_id=salon_section_id,
                canonical_label="Synthetic section " + uuid.uuid4().hex,
            ))
        self.addCleanup(self._cleanup_catalogue_rows, payment_mode_id, salon_section_id)
        bill = Transaction(
            branch_id="PKPLY", customer_id=customer_id, transaction_date=date(2026, 1, 2),
            bill_amount_inr=Decimal("10.10"), sync_run_id=run.sync_run_id,
            source_fingerprint=uuid.uuid4().hex + uuid.uuid4().hex, occurrence_id=1,
            payment_mode_id=payment_mode_id,
            salon_section_id=salon_section_id,
            services=[TransactionService(branch_id="PKPLY", ordinal=1, source_label="Synthetic A"),
                      TransactionService(branch_id="PKPLY", ordinal=2, source_label="Synthetic B")],
        )
        self.session.add(bill)
        self.session.add(Transaction(
            branch_id="PKPLY", transaction_date=date(2026, 1, 3), bill_amount_inr=Decimal("0.00"),
            sync_run_id=run.sync_run_id, source_fingerprint=uuid.uuid4().hex + uuid.uuid4().hex,
            occurrence_id=1,
        ))
        self.session.add(Transaction(
            branch_id="PKPLY", customer_id=customer_id, transaction_date=date(2026, 1, 4),
            bill_amount_inr=Decimal("999.99"), sync_run_id=run.sync_run_id,
            source_fingerprint=uuid.uuid4().hex + uuid.uuid4().hex, occurrence_id=1,
            is_active=False,
        ))
        self.session.flush()
        service_count = self.session.execute(
            text("SELECT count(*) FROM stylora.transaction_services WHERE transaction_id=:id"),
            {"id": bill.transaction_id},
        ).scalar_one()
        self.assertEqual(service_count, 2)

        from contextlib import contextmanager
        @contextmanager
        def provider():
            yield self.connection
        service = AnalyticsService(connection_provider=provider)
        result = service.get_report(AnalyticsFilters(
            "PKPLY", DateRange(date(2026, 1, 1), date(2026, 1, 31)), Granularity.MONTHLY,
        ))
        self.assertTrue(result.freshness.available)
        self.assertEqual(result.totals.bill_count, 2)
        self.assertEqual(result.totals.recorded_revenue, Decimal("10.10"))
        self.assertEqual(result.totals.average_bill_value, Decimal("5.05"))
        self.assertEqual(result.totals.identified_customer_bill_count, 1)
        self.assertEqual(result.totals.distinct_pseudonymous_customer_count, 1)
        self.assertEqual(result.totals.customer_identity_coverage_percent, Decimal("50.00"))
        self.assertEqual(result.totals.identified_customer_revenue, Decimal("10.10"))
        self.assertEqual(result.totals.identified_customer_average_spending, Decimal("10.10"))
        serialized = result.to_dict()["totals"]
        self.assertEqual(serialized["recorded_revenue"], "10.10")
        self.assertEqual(serialized["average_bill_value"], "5.05")
        self.assertEqual(serialized["customer_identity_coverage_percent"], "50.00")
        self.assertEqual(serialized["identified_customer_revenue"], "10.10")
        self.assertEqual(serialized["identified_customer_average_spending"], "10.10")
        self.assertEqual(result.buckets[0].totals.bill_count, 2)
        self.assertEqual(result.buckets[0].totals.recorded_revenue, Decimal("10.10"))
        revenue = result.revenue
        self.assertEqual(revenue.mtd_revenue, Decimal("10.10"))
        self.assertEqual(revenue.ytd_revenue, Decimal("10.10"))
        self.assertEqual(revenue.comparison.previous_revenue, Decimal("0.00"))
        self.assertEqual(revenue.comparison.absolute_growth, Decimal("10.10"))
        self.assertIsNone(revenue.comparison.percentage_growth)
        self.assertEqual(revenue.average_daily_revenue, Decimal("0.33"))
        self.assertEqual(revenue.best_reporting_day.transaction_date, date(2026, 1, 2))
        self.assertEqual(revenue.worst_reporting_day.transaction_date, date(2026, 1, 3))
        self.assertEqual(sum(row.recorded_revenue for row in revenue.section_breakdown), Decimal("10.10"))
        self.assertEqual(sum(row.bill_count for row in revenue.section_breakdown), 2)
        self.assertEqual(sum(row.recorded_revenue for row in revenue.payment_breakdown), Decimal("10.10"))
        self.assertEqual(sum(row.bill_count for row in revenue.payment_breakdown), 2)
        self.assertEqual(result.to_dict()["revenue"]["comparison"]["percentage_growth"], None)

    def test_analytics_mtd_ytd_period_comparison_and_granularity_reconciliation(self) -> None:
        run = self._sync_run()
        branch = self.session.get(Branch, "PKPLY")
        branch.latest_applied_sync_run_id = run.sync_run_id
        run.finished_at = datetime.now(timezone.utc)
        self._add_transaction(run, transaction_date=date(2026, 1, 10), amount=Decimal("10.00"))
        self._add_transaction(run, transaction_date=date(2026, 2, 10), amount=Decimal("20.00"))
        self._add_transaction(run, transaction_date=date(2026, 3, 10), amount=Decimal("30.00"))
        self._add_transaction(run, transaction_date=date(2026, 3, 11), amount=Decimal("0.00"))
        self._add_transaction(
            run,
            transaction_date=date(2026, 3, 12),
            amount=Decimal("999.99"),
            is_active=False,
        )
        self.session.flush()

        from contextlib import contextmanager
        @contextmanager
        def provider():
            yield self.connection
        service = AnalyticsService(connection_provider=provider)
        for granularity in Granularity:
            result = service.get_report(AnalyticsFilters(
                "PKPLY",
                DateRange(date(2026, 3, 1), date(2026, 3, 31)),
                granularity,
            ))
            self.assertTrue(result.freshness.available)
            self.assertEqual(result.totals.recorded_revenue, Decimal("30.00"))
            self.assertEqual(sum(bucket.totals.recorded_revenue for bucket in result.buckets), Decimal("30.00"))
            self.assertEqual(sum(bucket.totals.bill_count for bucket in result.buckets), 2)
            self.assertEqual(result.revenue.mtd_revenue, Decimal("30.00"))
            self.assertEqual(result.revenue.ytd_revenue, Decimal("60.00"))
            self.assertEqual(result.revenue.comparison.previous_revenue, Decimal("20.00"))
            self.assertEqual(result.revenue.comparison.absolute_growth, Decimal("10.00"))
            self.assertEqual(result.revenue.comparison.percentage_growth, Decimal("50.00"))
            self.assertEqual(result.revenue.average_daily_revenue, Decimal("0.97"))
            self.assertEqual(result.revenue.best_reporting_day.transaction_date, date(2026, 3, 10))
            self.assertEqual(result.revenue.worst_reporting_day.transaction_date, date(2026, 3, 11))

    def test_analytics_service_payment_and_staff_dimensions_reconcile(self) -> None:
        run = self._sync_run()
        branch = self.session.get(Branch, "PKPLY")
        branch.latest_applied_sync_run_id = run.sync_run_id
        run.finished_at = datetime.now(timezone.utc)
        service_a_id = uuid.uuid4()
        service_b_id = uuid.uuid4()
        payment_cash_id = uuid.uuid4()
        payment_gpay_id = uuid.uuid4()
        payment_other_id = uuid.uuid4()
        section_one_id = uuid.uuid4()
        section_two_id = uuid.uuid4()
        with self.migration_engine.begin() as setup:
            setup.execute(Service.__table__.insert().values(
                service_id=service_a_id,
                canonical_name="Synthetic Service A",
                canonical_key="synthetic service a",
            ))
            setup.execute(Service.__table__.insert().values(
                service_id=service_b_id,
                canonical_name="Synthetic Service B",
                canonical_key="synthetic service b",
            ))
            setup.execute(PaymentMode.__table__.insert().values(
                payment_mode_id=payment_cash_id,
                canonical_label="Synthetic Cash",
            ))
            setup.execute(PaymentMode.__table__.insert().values(
                payment_mode_id=payment_gpay_id,
                canonical_label="Synthetic GPay",
            ))
            setup.execute(PaymentMode.__table__.insert().values(
                payment_mode_id=payment_other_id,
                canonical_label="Other",
            ))
            setup.execute(SalonSection.__table__.insert().values(
                section_id=section_one_id,
                canonical_label="Synthetic Section One",
            ))
            setup.execute(SalonSection.__table__.insert().values(
                section_id=section_two_id,
                canonical_label="Synthetic Section Two",
            ))
        self.addCleanup(
            self._cleanup_dimension_catalogue_rows,
            (service_a_id, service_b_id),
            (payment_cash_id, payment_gpay_id, payment_other_id),
            (section_one_id, section_two_id),
        )

        staff_a = "staff_" + uuid.uuid4().hex[:16]
        staff_b = "staff_" + uuid.uuid4().hex[:16]
        self.session.add_all([
            Staff(branch_id="PKPLY", staff_id=staff_a),
            Staff(branch_id="PKPLY", staff_id=staff_b),
        ])
        customer_id = "cust_" + uuid.uuid4().hex + uuid.uuid4().hex
        self.session.add(Customer(branch_id="PKPLY", customer_id=customer_id))

        def add_bill(
            transaction_date: date,
            amount: Decimal,
            *,
            staff_id: str | None,
            staff_source: str | None = None,
            payment_mode_id: uuid.UUID | None = None,
            payment_mode_source: str | None = None,
            salon_section_id: uuid.UUID | None = None,
            service_ids: tuple[uuid.UUID | None, ...] = (),
            is_active: bool = True,
        ) -> Transaction:
            transaction = Transaction(
                branch_id="PKPLY",
                customer_id=customer_id,
                transaction_date=transaction_date,
                bill_amount_inr=amount,
                sync_run_id=run.sync_run_id,
                source_fingerprint=uuid.uuid4().hex + uuid.uuid4().hex,
                occurrence_id=1,
                staff_id=staff_id,
                staff_source=staff_source,
                payment_mode_id=payment_mode_id,
                payment_mode_source=payment_mode_source,
                salon_section_id=salon_section_id,
                is_active=is_active,
            )
            for ordinal, service_id in enumerate(service_ids, start=1):
                transaction.services.append(TransactionService(
                    branch_id="PKPLY",
                    ordinal=ordinal,
                    source_label="Synthetic source label",
                    service_id=service_id,
                ))
            self.session.add(transaction)
            return transaction

        add_bill(
            date(2026, 1, 10), Decimal("10.10"),
            staff_id=staff_a,
            payment_mode_id=payment_cash_id,
            salon_section_id=section_one_id,
            service_ids=(service_a_id, service_b_id),
        )
        add_bill(
            date(2026, 1, 11), Decimal("20.20"),
            staff_id=staff_a,
            payment_mode_id=payment_cash_id,
            salon_section_id=section_one_id,
            service_ids=(service_a_id, service_a_id),
        )
        add_bill(
            date(2026, 1, 12), Decimal("30.30"),
            staff_id=staff_b,
            payment_mode_id=payment_gpay_id,
            salon_section_id=section_two_id,
            service_ids=(service_b_id,),
        )
        add_bill(
            date(2026, 1, 13), Decimal("10.00"),
            staff_id=staff_a,
            payment_mode_id=payment_other_id,
            salon_section_id=section_one_id,
            service_ids=(service_a_id,),
        )
        add_bill(
            date(2026, 2, 1), Decimal("0.00"),
            staff_id=None,
            staff_source="Synthetic unmapped staff",
            payment_mode_source="Synthetic unmapped payment",
            service_ids=(None,),
        )
        add_bill(
            date(2026, 2, 2), Decimal("0.00"),
            staff_id=None,
            staff_source=None,
            payment_mode_source=None,
        )
        add_bill(
            date(2026, 2, 3), Decimal("999.99"),
            staff_id=staff_a,
            payment_mode_id=payment_cash_id,
            salon_section_id=section_one_id,
            service_ids=(service_a_id,),
            is_active=False,
        )
        self.session.flush()

        from contextlib import contextmanager
        @contextmanager
        def provider():
            yield self.connection
        result = AnalyticsService(connection_provider=provider).get_report(AnalyticsFilters(
            "PKPLY",
            DateRange(date(2026, 1, 1), date(2026, 2, 28)),
            Granularity.MONTHLY,
        ))
        services = result.services
        self.assertEqual(
            [(row.label, row.occurrence_count, row.distinct_bill_count)
             for row in services.popularity],
            [
                ("Synthetic Service A", 4, 3),
                ("Synthetic Service B", 2, 2),
                ("Unmapped", 1, 1),
            ],
        )
        self.assertEqual(services.bill_profile.total_bill_count, 6)
        self.assertEqual(services.bill_profile.single_service_bill_count, 4)
        self.assertEqual(services.bill_profile.multi_service_bill_count, 1)
        self.assertEqual(services.bill_profile.missing_service_bill_count, 1)
        self.assertEqual(sum(row.occurrence_count for row in services.popularity), 7)
        self.assertEqual(
            sum(row.distinct_bill_count for row in services.popularity),
            6,
        )

        payments = result.payments
        self.assertEqual(
            sum(row.recorded_revenue for row in payments.breakdown),
            Decimal("70.60"),
        )
        self.assertEqual(
            [(row.category, row.bill_count) for row in payments.status_breakdown],
            [
                ("Mapped", 3),
                ("Missing", 1),
                ("Other", 1),
                ("Unmapped", 1),
            ],
        )
        self.assertEqual(
            sum(row.bill_count for row in payments.period_trends),
            6,
        )
        self.assertEqual(
            sum(row.recorded_revenue for row in payments.period_trends),
            Decimal("70.60"),
        )

        staff = result.staff
        staff_summaries = {
            row.staff_id: (row.bill_count, row.recorded_revenue)
            for row in staff.summaries
        }
        self.assertEqual(staff_summaries[staff_a], (3, Decimal("40.30")))
        self.assertEqual(staff_summaries[staff_b], (1, Decimal("30.30")))
        self.assertEqual(staff.label_coverage_percent, Decimal("66.67"))
        self.assertEqual(staff.missing_staff_bill_count, 1)
        self.assertEqual(staff.unmapped_staff_bill_count, 1)
        self.assertEqual(
            sum(row.recorded_revenue for row in staff.summaries),
            Decimal("70.60"),
        )
        self.assertEqual(
            sum(row.occurrence_count for row in staff.service_demand),
            6,
        )
        serialized = result.to_dict()
        self.assertNotIn(customer_id, str(serialized))
        self.assertNotIn("Synthetic source label", str(serialized))

    def test_analytics_customer_overview_retention_and_cohort_matrix(self) -> None:
        run = self._sync_run()
        branch = self.session.get(Branch, "PKPLY")
        branch.latest_applied_sync_run_id = run.sync_run_id
        run.finished_at = datetime.now(timezone.utc)
        customer_a = "cust_" + uuid.uuid4().hex + uuid.uuid4().hex
        customer_b = "cust_" + uuid.uuid4().hex + uuid.uuid4().hex
        customer_c = "cust_" + uuid.uuid4().hex + uuid.uuid4().hex
        customer_d = "cust_" + uuid.uuid4().hex + uuid.uuid4().hex
        for customer_id in (customer_a, customer_b, customer_c, customer_d):
            self.session.add(Customer(branch_id="PKPLY", customer_id=customer_id))

        other_branch_id = "TST" + uuid.uuid4().hex[:8].upper()
        other_customer_id = "cust_" + uuid.uuid4().hex + uuid.uuid4().hex
        with self.migration_engine.begin() as setup:
            setup.execute(Branch.__table__.insert().values(
                branch_id=other_branch_id,
                branch_code=other_branch_id,
                branch_name="Synthetic Isolation Branch",
            ))
        self.addCleanup(self._cleanup_branch, other_branch_id)
        other_run = SyncRun(branch_id=other_branch_id, status="succeeded")
        self.session.add(other_run)
        self.session.flush()
        self.session.add(Customer(
            branch_id=other_branch_id,
            customer_id=other_customer_id,
        ))
        self.session.add(Transaction(
            branch_id=other_branch_id,
            customer_id=other_customer_id,
            transaction_date=date(2026, 2, 15),
            bill_amount_inr=Decimal("777.77"),
            sync_run_id=other_run.sync_run_id,
            source_fingerprint=uuid.uuid4().hex + uuid.uuid4().hex,
            occurrence_id=1,
        ))

        self._add_transaction(run, transaction_date=date(2026, 1, 10), amount=Decimal("10.00"), customer_id=customer_a)
        self._add_transaction(run, transaction_date=date(2026, 1, 10), amount=Decimal("20.00"), customer_id=customer_a)
        self._add_transaction(run, transaction_date=date(2026, 1, 20), amount=Decimal("30.00"), customer_id=customer_a)
        self._add_transaction(run, transaction_date=date(2026, 1, 20), amount=Decimal("40.00"), customer_id=customer_b)
        self._add_transaction(run, transaction_date=date(2026, 2, 5), amount=Decimal("40.00"), customer_id=customer_c)
        self._add_transaction(run, transaction_date=date(2026, 2, 6), amount=Decimal("5.00"), customer_id=customer_c)
        self._add_transaction(run, transaction_date=date(2026, 2, 10), amount=Decimal("50.00"), customer_id=customer_d)
        self._add_transaction(run, transaction_date=date(2026, 2, 15), amount=Decimal("15.00"), customer_id=customer_a)
        self._add_transaction(run, transaction_date=date(2026, 2, 11), amount=Decimal("60.00"))
        self._add_transaction(
            run,
            transaction_date=date(2026, 2, 12),
            amount=Decimal("999.99"),
            is_active=False,
            customer_id=customer_a,
        )
        self.session.flush()

        from contextlib import contextmanager
        @contextmanager
        def provider():
            yield self.connection
        result = AnalyticsService(connection_provider=provider).get_report(AnalyticsFilters(
            "PKPLY",
            DateRange(date(2026, 2, 1), date(2026, 2, 28)),
            Granularity.MONTHLY,
        ))
        customers = result.customers
        self.assertIsNotNone(customers)
        overview = customers.overview
        self.assertEqual(overview.distinct_identified_customers, 3)
        self.assertEqual(overview.identified_bill_count, 4)
        self.assertEqual(overview.unidentified_bill_count, 1)
        self.assertEqual(overview.identification_coverage_percent, Decimal("80.00"))
        self.assertEqual(overview.identified_revenue, Decimal("110.00"))
        self.assertEqual(overview.average_spending_per_identified_customer, Decimal("36.67"))
        self.assertEqual(overview.average_bills_per_identified_customer, Decimal("1.33"))
        self.assertEqual(overview.repeat_customer_count, 1)
        self.assertEqual(overview.single_bill_customer_count, 2)
        self.assertEqual(overview.repeat_customer_rate, Decimal("33.33"))
        self.assertEqual(overview.first_observed_activity_date, date(2026, 1, 10))
        self.assertEqual(overview.most_recent_observed_activity_date, date(2026, 2, 15))

        self.assertEqual(customers.activity.first_observed_customer_count, 2)
        self.assertEqual(customers.activity.returning_customer_count, 1)
        self.assertEqual(
            [(row.category, row.customer_count, row.bill_count, row.recorded_revenue)
             for row in customers.activity.category_breakdown],
            [
                ("first_observed", 2, 3, Decimal("95.00")),
                ("returning", 1, 1, Decimal("15.00")),
            ],
        )

        self.assertEqual(
            [(row.bill_count, row.customer_count)
             for row in customers.frequency.frequency_distribution],
            [(1, 2), (2, 1)],
        )
        self.assertEqual(customers.frequency.average_recorded_frequency, Decimal("1.33"))
        self.assertEqual(customers.frequency.median_recorded_frequency, Decimal("1.00"))
        self.assertEqual(customers.frequency.average_recency_days, Decimal("17.67"))
        self.assertEqual(customers.frequency.median_recency_days, Decimal("18.00"))
        self.assertEqual(customers.frequency.average_interval_days, Decimal("12.33"))
        self.assertEqual(customers.frequency.median_interval_days, Decimal("10.00"))

        self.assertEqual(customers.retention.previous_period_customer_count, 2)
        self.assertEqual(customers.retention.retained_customer_count, 1)
        self.assertEqual(customers.retention.period_retention_rate, Decimal("50.00"))
        self.assertEqual(customers.retention.returning_customer_rate, Decimal("33.33"))
        self.assertEqual(customers.retention.retention_denominator, "previous_period_identified_customers")

        self.assertEqual(customers.classification.thresholds.recent_days, 30)
        self.assertEqual(customers.classification.thresholds.inactive_days, 90)
        self.assertEqual(customers.classification.thresholds.dormant_days, 180)
        self.assertEqual(customers.classification.counts.recent_count, 3)
        self.assertEqual(customers.classification.counts.at_risk_count, 1)
        self.assertEqual(customers.classification.counts.inactive_count, 0)
        self.assertEqual(customers.classification.counts.dormant_count, 0)

        cohorts = {cohort.cohort_month: cohort for cohort in customers.cohorts}
        jan_cohort = cohorts[date(2026, 1, 1)]
        feb_cohort = cohorts[date(2026, 2, 1)]
        self.assertEqual(jan_cohort.cohort_size, 2)
        self.assertEqual(feb_cohort.cohort_size, 2)
        jan_cells = {cell.period_month: cell for cell in jan_cohort.cells}
        self.assertEqual(jan_cells[date(2026, 1, 1)].returning_customer_count, 2)
        self.assertEqual(jan_cells[date(2026, 2, 1)].returning_customer_count, 1)
        self.assertEqual(jan_cells[date(2026, 2, 1)].retention_rate, Decimal("50.00"))
        future_cell = jan_cells[date(2026, 3, 1)]
        self.assertFalse(future_cell.available)
        self.assertIsNone(future_cell.returning_customer_count)
        self.assertIsNone(future_cell.retention_rate)

        serialized = result.to_dict()["customers"]
        self.assertNotIn("customer_id", str(serialized))

    def test_analytics_rfm_segment_reconciliation_and_future_boundary(self) -> None:
        run = self._sync_run()
        branch = self.session.get(Branch, "PKPLY")
        branch.latest_applied_sync_run_id = run.sync_run_id
        run.finished_at = datetime.now(timezone.utc)
        customer_a = "cust_" + uuid.uuid4().hex + uuid.uuid4().hex
        customer_b = "cust_" + uuid.uuid4().hex + uuid.uuid4().hex
        customer_c = "cust_" + uuid.uuid4().hex + uuid.uuid4().hex
        customer_d = "cust_" + uuid.uuid4().hex + uuid.uuid4().hex
        customer_e = "cust_" + uuid.uuid4().hex + uuid.uuid4().hex
        for customer_id in (customer_a, customer_b, customer_c, customer_d, customer_e):
            self.session.add(Customer(branch_id="PKPLY", customer_id=customer_id))

        for transaction_date in (date(2026, 2, 20), date(2026, 2, 21), date(2026, 2, 22)):
            self._add_transaction(
                run,
                transaction_date=transaction_date,
                amount=Decimal("100.00"),
                customer_id=customer_a,
            )
        for transaction_date in (date(2026, 2, 10), date(2026, 2, 11)):
            self._add_transaction(
                run,
                transaction_date=transaction_date,
                amount=Decimal("50.00"),
                customer_id=customer_b,
            )
        self._add_transaction(
            run,
            transaction_date=date(2026, 2, 28),
            amount=Decimal("10.00"),
            customer_id=customer_c,
        )
        self._add_transaction(
            run,
            transaction_date=date(2026, 2, 28),
            amount=Decimal("10.00"),
            customer_id=customer_d,
        )
        self._add_transaction(
            run,
            transaction_date=date(2026, 2, 28),
            amount=Decimal("0.00"),
            customer_id=customer_d,
        )
        self._add_transaction(
            run,
            transaction_date=date(2026, 3, 1),
            amount=Decimal("999.99"),
            customer_id=customer_e,
        )
        self._add_transaction(
            run,
            transaction_date=date(2026, 2, 28),
            amount=Decimal("999.99"),
        )
        self._add_transaction(
            run,
            transaction_date=date(2026, 2, 28),
            amount=Decimal("999.99"),
            customer_id=customer_a,
            is_active=False,
        )
        self.session.flush()

        from contextlib import contextmanager
        @contextmanager
        def provider():
            yield self.connection
        result = AnalyticsService(connection_provider=provider).get_report(AnalyticsFilters(
            "PKPLY",
            DateRange(date(2026, 2, 1), date(2026, 2, 28)),
            Granularity.MONTHLY,
        ))
        rfm = result.rfm
        self.assertEqual(rfm.eligible_customer_count, 4)
        self.assertEqual(rfm.eligible_revenue, Decimal("420.00"))
        self.assertEqual(rfm.scoring.method, "distinct_value_rank")
        self.assertEqual(rfm.scoring.population_size, 4)
        self.assertEqual(rfm.scoring.distinct_recency_count, 3)
        self.assertEqual(rfm.scoring.distinct_frequency_count, 3)
        self.assertEqual(rfm.scoring.distinct_monetary_count, 3)
        self.assertFalse(rfm.scoring.constant_distribution)
        self.assertEqual(sum(row.customer_count for row in rfm.segments), 4)
        self.assertEqual(
            sum(row.customer_percentage for row in rfm.segments),
            Decimal("100.00"),
        )
        self.assertEqual(
            sum(row.recorded_revenue for row in rfm.segments),
            Decimal("420.00"),
        )
        segment_counts = {
            row.segment: row.customer_count for row in rfm.segments
        }
        self.assertEqual(segment_counts["Customers needing attention"], 1)
        self.assertEqual(segment_counts["At-risk customers"], 1)
        self.assertEqual(segment_counts["Recently observed customers"], 1)
        self.assertEqual(segment_counts["Other customers"], 1)
        serialized = str(result.to_dict())
        self.assertNotIn(customer_a, serialized)
        self.assertNotIn(customer_b, serialized)
        self.assertNotIn(customer_c, serialized)
        self.assertNotIn(customer_d, serialized)

    def test_analytics_trends_anomalies_weekdays_and_hourly_activity(self) -> None:
        run = self._sync_run()
        branch = self.session.get(Branch, "PKPLY")
        branch.latest_applied_sync_run_id = run.sync_run_id
        run.finished_at = datetime.now(timezone.utc)
        service_id = uuid.uuid4()
        with self.migration_engine.begin() as setup:
            setup.execute(Service.__table__.insert().values(
                service_id=service_id,
                canonical_name="Synthetic Trend Service",
                canonical_key="synthetic trend service",
            ))
        self.addCleanup(
            self._cleanup_dimension_catalogue_rows,
            (service_id,),
            (),
            (),
        )
        customer_id = "cust_" + uuid.uuid4().hex + uuid.uuid4().hex
        self.session.add(Customer(branch_id="PKPLY", customer_id=customer_id))
        revenue_values = (
            Decimal("10.00"),
            Decimal("20.00"),
            Decimal("30.00"),
            Decimal("100.00"),
            Decimal("10.00"),
            Decimal("10.00"),
            Decimal("10.00"),
            Decimal("10.00"),
            Decimal("10.00"),
            Decimal("10.00"),
        )
        for index, amount in enumerate(revenue_values):
            transaction_date = date(2026, 1, 1) + timedelta(days=index)
            submitted_at = datetime(
                2026,
                1,
                1 + index,
                9 + index,
                tzinfo=timezone(timedelta(hours=5, minutes=30)),
            )
            transaction = Transaction(
                branch_id="PKPLY",
                customer_id=customer_id,
                transaction_date=transaction_date,
                submitted_at=submitted_at,
                bill_amount_inr=amount,
                sync_run_id=run.sync_run_id,
                source_fingerprint=uuid.uuid4().hex + uuid.uuid4().hex,
                occurrence_id=1,
                services=[
                    TransactionService(
                        branch_id="PKPLY",
                        ordinal=1,
                        source_label="Synthetic trend source",
                        service_id=service_id,
                    ),
                ],
            )
            self.session.add(transaction)
        self._add_transaction(
            run,
            transaction_date=date(2026, 1, 11),
            amount=Decimal("999.99"),
            is_active=False,
            customer_id=customer_id,
        )
        self.session.flush()

        from contextlib import contextmanager
        @contextmanager
        def provider():
            yield self.connection
        config = AnalyticsConfig(
            trend_rolling_periods=3,
            anomaly_min_history=2,
            anomaly_mad_threshold=Decimal("3.5"),
        )
        result = AnalyticsService(
            config=config,
            connection_provider=provider,
        ).get_report(AnalyticsFilters(
            "PKPLY",
            DateRange(date(2026, 1, 1), date(2026, 1, 10)),
            Granularity.MONTHLY,
        ))
        trends = result.trends
        self.assertEqual(len(trends.daily), 10)
        self.assertEqual(len(trends.weekly), 2)
        self.assertEqual(len(trends.monthly), 1)
        self.assertEqual(trends.daily[3].recorded_revenue, Decimal("100.00"))
        self.assertEqual(trends.daily[3].rolling_average_revenue, Decimal("50.00"))
        self.assertEqual(
            [(row.service, row.occurrence_count, row.distinct_bill_count)
             for row in trends.service_demand],
            [("Synthetic Trend Service", 10, 10)],
        )
        self.assertEqual(len(trends.peak.weekday_patterns), 7)
        self.assertTrue(trends.peak.hourly.available)
        self.assertEqual(trends.peak.hourly.timestamp_coverage_count, 10)
        self.assertEqual(trends.peak.hourly.peak_hour.hour, 12)
        self.assertEqual(trends.peak.hourly.peak_hour.recorded_revenue, Decimal("100.00"))
        self.assertIn(
            "recorded_revenue",
            [row.metric for row in trends.anomalies],
        )
        self.assertEqual(
            sum(row.recorded_revenue for row in trends.monthly_contributions),
            Decimal("220.00"),
        )
        serialized = str(result.to_dict())
        self.assertNotIn(customer_id, serialized)
        self.assertNotIn("Synthetic trend source", serialized)

    def test_analytics_branch_comparison_isolated_and_coverage_aware(self) -> None:
        pkply_run = self._sync_run()
        branch = self.session.get(Branch, "PKPLY")
        branch.latest_applied_sync_run_id = pkply_run.sync_run_id
        pkply_run.finished_at = datetime.now(timezone.utc)
        pkply_customer = "cust_" + uuid.uuid4().hex + uuid.uuid4().hex
        self.session.add(Customer(branch_id="PKPLY", customer_id=pkply_customer))
        self._add_transaction(
            pkply_run,
            transaction_date=date(2026, 1, 10),
            amount=Decimal("10.00"),
            customer_id=pkply_customer,
        )
        self._add_transaction(
            pkply_run,
            transaction_date=date(2026, 1, 11),
            amount=Decimal("20.00"),
            customer_id=pkply_customer,
        )

        synthetic_branch_ids = (
            "TST" + uuid.uuid4().hex[:8].upper(),
            "EMP" + uuid.uuid4().hex[:8].upper(),
            "MIS" + uuid.uuid4().hex[:8].upper(),
        )
        tst_branch_id, empty_branch_id, missing_branch_id = synthetic_branch_ids
        with self.migration_engine.begin() as setup:
            for branch_id in synthetic_branch_ids:
                setup.execute(Branch.__table__.insert().values(
                    branch_id=branch_id,
                    branch_code=branch_id,
                    branch_name="Synthetic Branch " + branch_id,
                ))
        for branch_id in synthetic_branch_ids:
            self.addCleanup(self._cleanup_branch, branch_id)

        tst_run = SyncRun(branch_id=tst_branch_id, status="succeeded")
        empty_run = SyncRun(branch_id=empty_branch_id, status="succeeded")
        self.session.add_all([tst_run, empty_run])
        self.session.flush()
        tst_branch = self.session.get(Branch, tst_branch_id)
        empty_branch = self.session.get(Branch, empty_branch_id)
        tst_branch.latest_applied_sync_run_id = tst_run.sync_run_id
        empty_branch.latest_applied_sync_run_id = empty_run.sync_run_id
        tst_run.finished_at = datetime.now(timezone.utc)
        empty_run.finished_at = datetime.now(timezone.utc)
        tst_customer = "cust_" + uuid.uuid4().hex + uuid.uuid4().hex
        self.session.add(Customer(branch_id=tst_branch_id, customer_id=tst_customer))
        tst_transaction = Transaction(
            branch_id=tst_branch_id,
            customer_id=tst_customer,
            transaction_date=date(2026, 1, 10),
            bill_amount_inr=Decimal("30.00"),
            sync_run_id=tst_run.sync_run_id,
            source_fingerprint=uuid.uuid4().hex + uuid.uuid4().hex,
            occurrence_id=1,
        )
        self.session.add(tst_transaction)
        self.session.flush()

        from contextlib import contextmanager
        @contextmanager
        def provider():
            yield self.connection
        result = AnalyticsService(connection_provider=provider).get_branch_comparison(
            BranchAnalyticsFilters(
                ("PKPLY", tst_branch_id, empty_branch_id, missing_branch_id),
                DateRange(date(2026, 1, 1), date(2026, 1, 31)),
                Granularity.MONTHLY,
            )
        )
        self.assertEqual(result.selected_branch_ids, ("PKPLY", tst_branch_id, empty_branch_id, missing_branch_id))
        self.assertEqual(result.consolidated.selected_branch_count, 4)
        self.assertEqual(result.consolidated.available_branch_count, 3)
        self.assertEqual(result.consolidated.bill_count, 3)
        self.assertEqual(result.consolidated.recorded_revenue, Decimal("60.00"))
        self.assertEqual(result.consolidated.average_bill_value, Decimal("20.00"))
        self.assertEqual(result.consolidated.identified_bill_count, 3)
        self.assertEqual(result.consolidated.identified_customer_coverage_percent, Decimal("100.00"))
        self.assertFalse(result.consolidated.distinct_customer_count_available)
        self.assertEqual(
            result.consolidated.distinct_customer_count_reason,
            "branch_scoped_customer_ids_not_global",
        )
        self.assertEqual(
            sum(row.contribution_percent for row in result.consolidated.contributions),
            Decimal("100.00"),
        )
        by_branch = {row.branch_id: row for row in result.branches}
        self.assertEqual(by_branch["PKPLY"].totals.bill_count, 2)
        self.assertEqual(by_branch["PKPLY"].totals.recorded_revenue, Decimal("30.00"))
        self.assertEqual(by_branch[tst_branch_id].totals.bill_count, 1)
        self.assertEqual(by_branch[tst_branch_id].totals.recorded_revenue, Decimal("30.00"))
        self.assertEqual(by_branch[empty_branch_id].totals.bill_count, 0)
        self.assertEqual(by_branch[empty_branch_id].totals.recorded_revenue, Decimal("0.00"))
        self.assertFalse(by_branch[missing_branch_id].freshness.available)
        self.assertEqual(
            by_branch[missing_branch_id].freshness.reason_code,
            "applied_checkpoint_unavailable",
        )
        self.assertIsNone(by_branch[missing_branch_id].totals)
        serialized = str(result.to_dict())
        self.assertNotIn(pkply_customer, serialized)
        self.assertNotIn(tst_customer, serialized)

    def test_analytics_data_quality_distinguishes_run_scoped_and_historical_populations(self) -> None:
        run = self._sync_run()
        run.status = "no_change"
        run.rows_observed = 5
        run.rows_accepted = 1
        run.rows_applied = 1
        run.rows_rejected = 1
        run.rows_quarantined = 2
        run.finished_at = datetime.now(timezone.utc)
        branch = self.session.get(Branch, "PKPLY")
        previous_observed = branch.latest_observed_sync_run_id
        previous_applied = branch.latest_applied_sync_run_id
        branch.latest_observed_sync_run_id = run.sync_run_id
        branch.latest_applied_sync_run_id = run.sync_run_id
        transaction = Transaction(
            branch_id="PKPLY",
            transaction_date=date(2026, 1, 5),
            bill_amount_inr=Decimal("0.00"),
            sync_run_id=run.sync_run_id,
            source_fingerprint=uuid.uuid4().hex + uuid.uuid4().hex,
            occurrence_id=1,
        )
        self.session.add(transaction)
        self.session.flush()
        self.session.add_all([
            DataQualityIssue(
                branch_id="PKPLY",
                sync_run_id=run.sync_run_id,
                transaction_id=transaction.transaction_id,
                severity="informational",
                issue_code="zero_value_bill",
            ),
            DataQualityIssue(
                branch_id="PKPLY",
                sync_run_id=run.sync_run_id,
                transaction_id=transaction.transaction_id,
                severity="warning",
                issue_code="missing_salon_section",
            ),
            RejectedRow(
                branch_id="PKPLY",
                sync_run_id=run.sync_run_id,
                reason_code="invalid_bill_amount",
            ),
            SyncReviewCandidate(
                branch_id="PKPLY",
                sync_run_id=run.sync_run_id,
                candidate_type="possible_duplicate",
                fingerprint_version=1,
                candidate_fingerprint=uuid.uuid4().hex + uuid.uuid4().hex,
                reason_code="synthetic_review",
            ),
        ])
        self.session.flush()

        from contextlib import contextmanager
        @contextmanager
        def provider():
            yield self.connection
        quality = AnalyticsService(connection_provider=provider).get_data_quality(
            "PKPLY",
            date(2026, 1, 1),
            date(2026, 1, 31),
        )
        self.assertEqual(quality.observed_snapshot.sync_run_id, run.sync_run_id)
        self.assertEqual(quality.observed_snapshot.issue_count, 2)
        self.assertEqual(quality.observed_snapshot.affected_transaction_count, 1)
        self.assertEqual(quality.observed_snapshot.rejected_row_count, 1)
        self.assertEqual(quality.observed_snapshot.quarantined_row_count, 2)
        self.assertEqual(quality.applied_snapshot.sync_run_id, run.sync_run_id)
        self.assertEqual(quality.historical_issue_observation_count, 2)
        self.assertEqual(quality.historical_rejected_row_observation_count, 1)
        self.assertEqual(
            [(row.category, row.issue_count, row.affected_transaction_count)
             for row in quality.issue_categories],
            [
                ("missing_salon_section", 1, 1),
                ("zero_value_bill", 1, 1),
            ],
        )
        coverage = quality.coverage
        self.assertTrue(coverage.available)
        self.assertEqual(coverage.eligible_transaction_count, 1)
        self.assertEqual(coverage.affected_transaction_count, 1)
        self.assertEqual(coverage.affected_percentage, Decimal("100.00"))
        self.assertEqual(coverage.identified_customer_bill_count, 0)
        self.assertEqual(coverage.missing_section_count, 1)
        self.assertEqual(coverage.missing_staff_count, 1)
        self.assertEqual(coverage.missing_service_bill_count, 1)
        self.assertEqual(coverage.zero_value_bill_count, 1)
        self.assertEqual(
            quality.synchronization.pending_reconciliation_review_count,
            1,
        )
        self.assertTrue(quality.synchronization.freshness_available)
        serialized = quality.to_dict()
        self.assertNotIn(str(transaction.transaction_id), str(serialized))
        branch.latest_observed_sync_run_id = previous_observed
        branch.latest_applied_sync_run_id = previous_applied

    def test_analytics_valid_checkpoint_with_no_matching_transactions_returns_zero(self) -> None:
        run = self._sync_run()
        branch = self.session.get(Branch, "PKPLY")
        branch.latest_applied_sync_run_id = run.sync_run_id
        run.finished_at = datetime.now(timezone.utc)
        self.session.flush()

        from contextlib import contextmanager
        @contextmanager
        def provider():
            yield self.connection
        result = AnalyticsService(connection_provider=provider).get_report(AnalyticsFilters(
            "PKPLY", DateRange(date(2099, 1, 1), date(2099, 1, 31)), Granularity.MONTHLY,
        ))
        self.assertTrue(result.freshness.available)
        self.assertIsNone(result.freshness.reason_code)
        self.assertIsNotNone(result.totals)
        self.assertEqual(result.totals.bill_count, 0)
        self.assertEqual(result.totals.recorded_revenue, Decimal("0.00"))
        self.assertIsNone(result.totals.average_bill_value)
        self.assertEqual(result.totals.identified_customer_bill_count, 0)
        self.assertEqual(result.totals.distinct_pseudonymous_customer_count, 0)
        self.assertIsNone(result.totals.customer_identity_coverage_percent)
        self.assertEqual(result.buckets, ())
        serialized = result.to_dict()["totals"]
        self.assertEqual(serialized["recorded_revenue"], "0.00")
        self.assertIsNone(serialized["average_bill_value"])
        self.assertIsNone(serialized["customer_identity_coverage_percent"])
        self.assertEqual(result.customers.overview.distinct_identified_customers, 0)
        self.assertEqual(result.customers.overview.identified_bill_count, 0)
        self.assertEqual(result.customers.overview.unidentified_bill_count, 0)
        self.assertEqual(result.customers.overview.identified_revenue, Decimal("0.00"))
        self.assertIsNone(result.customers.overview.average_spending_per_identified_customer)
        self.assertEqual(result.customers.activity.first_observed_customer_count, 0)
        self.assertEqual(result.customers.activity.returning_customer_count, 0)
        self.assertEqual(result.customers.frequency.frequency_distribution, ())
        self.assertEqual(result.customers.cohorts, ())
        self.assertEqual(result.rfm.eligible_customer_count, 0)
        self.assertEqual(result.rfm.eligible_revenue, Decimal("0.00"))
        self.assertEqual(result.rfm.segments, ())
        revenue = result.revenue
        self.assertEqual(revenue.mtd_revenue, Decimal("0.00"))
        self.assertEqual(revenue.ytd_revenue, Decimal("0.00"))
        self.assertEqual(revenue.comparison.current_revenue, Decimal("0.00"))
        self.assertEqual(revenue.comparison.previous_revenue, Decimal("0.00"))
        self.assertIsNone(revenue.comparison.percentage_growth)
        self.assertEqual(revenue.average_daily_revenue, Decimal("0.00"))
        self.assertIsNone(revenue.best_reporting_day)
        self.assertIsNone(revenue.worst_reporting_day)
        self.assertEqual(revenue.section_breakdown, ())
        self.assertEqual(revenue.payment_breakdown, ())

    def test_analytics_connection_is_explicitly_read_only(self) -> None:
        with read_only_connection(self.app_engine.execution_options()) as connection:
            self.assertEqual(connection.execute(text("SELECT current_setting('transaction_read_only')")).scalar_one(), "on")
            # A harmless write attempt is rejected by PostgreSQL before any row can be changed.
            with self.assertRaises(DBAPIError):
                connection.execute(text("UPDATE stylora.branches SET is_active=is_active WHERE false"))

    def test_analytics_data_quality_distinguishes_unavailable_checkpoint(self) -> None:
        branch = self.session.get(Branch, "PKPLY")
        prior_checkpoint = branch.latest_applied_sync_run_id
        branch.latest_applied_sync_run_id = None
        self.session.flush()
        from contextlib import contextmanager
        @contextmanager
        def provider():
            yield self.connection
        quality = AnalyticsService(connection_provider=provider).get_data_quality(
            "PKPLY",
            date(2026, 1, 1),
            date(2026, 1, 31),
        )
        self.assertFalse(quality.coverage.available)
        self.assertEqual(
            quality.coverage.reason_code,
            "applied_checkpoint_unavailable",
        )
        self.assertFalse(quality.synchronization.freshness_available)
        self.assertEqual(
            quality.synchronization.freshness_reason_code,
            "applied_checkpoint_unavailable",
        )
        branch.latest_applied_sync_run_id = prior_checkpoint

    def test_analytics_distinguishes_missing_checkpoint_from_zero(self) -> None:
        branch = self.session.get(Branch, "PKPLY")
        prior_checkpoint = branch.latest_applied_sync_run_id
        branch.latest_applied_sync_run_id = None
        self.session.flush()
        from contextlib import contextmanager
        @contextmanager
        def provider():
            yield self.connection
        result = AnalyticsService(connection_provider=provider).get_report(AnalyticsFilters(
            "PKPLY", DateRange(date(2026, 1, 1), date(2026, 1, 31)), Granularity.MONTHLY,
        ))
        self.assertFalse(result.freshness.available)
        self.assertEqual(result.freshness.reason_code, "applied_checkpoint_unavailable")
        self.assertIsNone(result.totals)
        self.assertIsNone(result.revenue)
        self.assertIsNone(result.customers)
        self.assertIsNone(result.rfm)
        branch.latest_applied_sync_run_id = prior_checkpoint


if __name__ == "__main__":
    unittest.main()
