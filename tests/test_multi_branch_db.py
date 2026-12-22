
"""Synthetic multi-branch PostgreSQL integration tests."""

from __future__ import annotations
import uuid

from datetime import datetime, timezone

from stylora_iq.db.models import Service, ServiceAlias

from stylora_iq.review import (
    resolve_candidate,
    list_candidates,
)

from stylora_iq.pipeline import _catalogue_maps
import os
import unittest

from datetime import date
from decimal import Decimal
from types import SimpleNamespace

from sqlalchemy import text
from sqlalchemy.orm import Session

from stylora_iq.branches import get_branch_config

from stylora_iq.db.connection import (
    create_app_engine,
    create_migration_engine,
)

from stylora_iq.db.models import SyncRun

from stylora_iq.pipeline import (
    prepare_snapshot,
    persist_initial_snapshot,
    reconcile_database,
    reconcile_rows,
)

from stylora_iq.sync_engine import (
    reconcile_snapshot_in_transaction,
)


TEST_DATABASE = "stylora_iq_test"

RUN_TESTS = (
    os.getenv("STYLORA_RUN_DB_TESTS") == "1"
)


def _settings(branch_id):

    return SimpleNamespace(
        branch_id=branch_id,
        data_start_date=date(2026, 1, 1),
        customer_id_secret="synthetic-only-secret",
        spreadsheet_locale="en_US",
        business_timezone="Asia/Kolkata",
        max_snapshot_reduction_fraction=0.30,
    )


def _header(branch_id):

    config = get_branch_config(branch_id)
    columns = config.columns

    header = [""] * 17

    labels = {
        columns.transaction_date: "Date",
        columns.timestamp: "Timestamp",
        columns.customer_name: "Customer Name",
        columns.mobile_number: "Mobile Number",
        columns.gender: "Gender",
        columns.staff_name: "Staff Name",
        columns.services: "Work Details [Row 1]",
        columns.bill_amount: "Bill Amount",
        columns.payment_mode: "Payment Mode",
    }

    if columns.salon_section is not None:
        labels[columns.salon_section] = "Service At"

    for index, label in labels.items():
        header[index] = label

    return header


def _bill(
    branch_id,
    amount="500.00",
    day="2026-06-04",
    timestamp="2026-06-04 10:00:00",
):

    columns = get_branch_config(branch_id).columns

    row = [""] * 17

    row[columns.transaction_date] = day
    row[columns.timestamp] = timestamp
    row[columns.customer_name] = "Synthetic Customer"
    row[columns.gender] = "Male"
    row[columns.staff_name] = "Synthetic Staff"
    row[columns.services] = "Synthetic A, Synthetic B"
    row[columns.bill_amount] = amount
    row[columns.payment_mode] = "GPay"

    if columns.salon_section is not None:
        row[columns.salon_section] = "STYLORA GENTS"

    return row


def _snapshot(branch_id, rows):

    return prepare_snapshot(
        [_header(branch_id), *rows],
        _settings(branch_id),
        as_of_date=date(2026, 12, 21),
    )


@unittest.skipUnless(
    RUN_TESTS,
    "Set STYLORA_RUN_DB_TESTS=1.",
)
class MultiBranchDatabaseTests(unittest.TestCase):

    @classmethod
    def setUpClass(cls):

        cls.app_engine = create_app_engine(
            database_name=TEST_DATABASE
        )

        cls.migration_engine = create_migration_engine(
            database_name=TEST_DATABASE
        )

        cls.addClassCleanup(cls.app_engine.dispose)
        cls.addClassCleanup(cls.migration_engine.dispose)

        for engine in (
            cls.app_engine,
            cls.migration_engine,
        ):

            with engine.connect() as connection:

                database = connection.execute(
                    text("SELECT current_database()")
                ).scalar_one()

                if database != TEST_DATABASE:
                    raise RuntimeError(
                        "Unsafe database target."
                    )

        with cls.app_engine.connect() as connection:

            count = connection.execute(
                text("""
                    SELECT count(*)
                    FROM stylora.transactions
                """)
            ).scalar_one()

            if count != 0:
                raise RuntimeError(
                    "Test database contains persisted bills."
                )

            branches = connection.execute(
                text("""
                    SELECT
                        branch_id,
                        latest_observed_sync_run_id,
                        latest_applied_sync_run_id
                    FROM stylora.branches
                    WHERE branch_id IN ('PKPLY', 'KGM')
                """)
            ).mappings().all()

            for branch in branches:

                if (
                    branch["latest_observed_sync_run_id"]
                    is not None
                    or branch["latest_applied_sync_run_id"]
                    is not None
                ):
                    raise RuntimeError(
                        "Unexpected test branch checkpoint."
                    )

            existing = {
                branch["branch_id"]
                for branch in branches
            }

        if "PKPLY" not in existing:
            raise RuntimeError(
                "PKPLY test fixture is missing."
            )

        if "KGM" not in existing:

            with cls.migration_engine.begin() as connection:

                connection.execute(
                    text("""
                        INSERT INTO stylora.branches (
                            branch_id,
                            branch_code,
                            branch_name,
                            business_timezone,
                            currency_code,
                            is_active
                        )
                        VALUES (
                            'KGM',
                            'KGM',
                            'Synthetic KGM',
                            'Asia/Kolkata',
                            'INR',
                            true
                        )
                    """)
                )

            cls.addClassCleanup(
                cls._cleanup_kgm
            )

    @classmethod
    def _cleanup_kgm(cls):

        with cls.migration_engine.begin() as connection:

            connection.execute(
                text("""
                    DELETE FROM stylora.branches
                    WHERE branch_id = 'KGM'
                """))
    def setUp(self):

        self.connection = self.app_engine.connect()
        self.outer = self.connection.begin()

        self.session = Session(
            bind=self.connection,
            expire_on_commit=False,
        )

        self.session.begin()    

    def tearDown(self):

        self.session.close()

        if self.outer.is_active:
            self.outer.rollback()

        self.connection.close()

    def _initial(self, branch_id, amount):

        snapshot = _snapshot(
            branch_id,
            [_bill(branch_id, amount=amount)],
        )

        return persist_initial_snapshot(
            self.session,
            snapshot,
        )

    def _sync(self, branch_id, rows):

        snapshot = _snapshot(branch_id, rows)

        run = SyncRun(
            branch_id=branch_id,
            status="started",
        )

        self.session.add(run)
        self.session.flush()

        result = reconcile_snapshot_in_transaction(
            self.session,
            snapshot,
            run=run,
            settings=_settings(branch_id),
        )

        return snapshot, result

    def _financial_state(self, branch_id):

        row = self.session.execute(
            text("""
                SELECT
                    count(*),
                    coalesce(sum(bill_amount_inr), 0)
                FROM stylora.transactions
                WHERE branch_id = :branch_id
                  AND is_active = true
            """),
            {"branch_id": branch_id},
        ).one()

        return int(row[0]), Decimal(row[1])

    def test_multi_branch_initial_persistence(self):

        _, pkply = self._initial("PKPLY", "500.00")
        _, kgm = self._initial("KGM", "700.00")

        self.assertEqual(pkply.transaction_count, 1)
        self.assertEqual(kgm.transaction_count, 1)

        self.assertEqual(
            pkply.revenue,
            Decimal("500.00"),
        )

        self.assertEqual(
            kgm.revenue,
            Decimal("700.00"),
        )

        self.assertEqual(
            self._financial_state("PKPLY"),
            (1, Decimal("500.00")),
        )

        self.assertEqual(
            self._financial_state("KGM"),
            (1, Decimal("700.00")),
        )

    def test_branch_financial_isolation(self):

        self._initial("PKPLY", "500.00")
        self._initial("KGM", "700.00")

        rows = [
            _bill("KGM", amount="700.00"),
            _bill(
                "KGM",
                amount="200.00",
                day="2026-06-05",
                timestamp="2026-06-05 11:00:00",
            ),
        ]

        snapshot, result = self._sync("KGM", rows)

        self.assertEqual(result.inserted, 1)

        self.assertEqual(
            self._financial_state("PKPLY"),
            (1, Decimal("500.00")),
        )

        self.assertEqual(
            self._financial_state("KGM"),
            (2, Decimal("900.00")),
        )

        expected = reconcile_rows(
            snapshot.transactions
        )

        actual = reconcile_database(
            self.session,
            expected,
            branch_id="KGM",
        )

        self.assertEqual(
            actual.revenue,
            Decimal("900.00"),
        )

    def test_multi_branch_idempotence(self):

        self._initial("PKPLY", "500.00")
        self._initial("KGM", "700.00")

        for branch_id, amount in (
            ("PKPLY", "500.00"),
            ("KGM", "700.00"),
        ):

            with self.subTest(branch=branch_id):

                _, result = self._sync(
                    branch_id,
                    [_bill(branch_id, amount=amount)],
                )

                self.assertEqual(result.inserted, 0)
                self.assertEqual(result.unchanged, 1)
                self.assertEqual(result.status, "no_change")

                self.assertEqual(
                    self._financial_state(branch_id),
                    (1, Decimal(amount)),
                )

    def test_multi_branch_failure_rollback(self):

        self._initial("PKPLY", "500.00")

        with self.assertRaisesRegex(
            RuntimeError,
            "synthetic failure injection",
        ):

            with self.session.begin_nested():

                self._initial("KGM", "700.00")

                raise RuntimeError(
                    "synthetic failure injection"
                )

        self.assertEqual(
            self._financial_state("PKPLY"),
            (1, Decimal("500.00")),
        )

        self.assertEqual(
            self._financial_state("KGM"),
            (0, Decimal("0.00")),
        )

        checkpoint = self.session.execute(
            text("""
                SELECT latest_applied_sync_run_id
                FROM stylora.branches
                WHERE branch_id = 'KGM'
            """)
        ).scalar_one()

        self.assertIsNone(checkpoint)
    
    def test_cross_branch_review_rejected(self):

        self._initial("PKPLY", "500.00")
        self._initial("KGM", "700.00")

        # Generate a review candidate in KGM.
        kgm_snapshot, result = self._sync(
            "KGM",
            [_bill("KGM", amount="750.00")],
        )

        self.assertEqual(
            result.status,
            "review_required",
        )

        candidates = list_candidates(
            self.session,
            branch_id="KGM",
        )

        self.assertGreater(len(candidates), 0)

        candidate_id = candidates[0].candidate_id

        # Attempt to resolve the KGM candidate
        # using a PKPLY snapshot.
        pkply_snapshot = _snapshot(
            "PKPLY",
            [_bill("PKPLY", amount="500.00")],
        )

        with self.assertRaisesRegex(
            ValueError,
            "not found in the PKPLY branch",
        ):

            resolve_candidate(
                self.session,
                candidate_id,
                decision="approve",
                reviewer="synthetic_reviewer",
                snapshot=pkply_snapshot,
            )

        # Verify neither branch was modified.
        self.assertEqual(
            self._financial_state("PKPLY"),
            (1, Decimal("500.00")),
        )

        self.assertEqual(
            self._financial_state("KGM"),
            (1, Decimal("700.00")),
        )

        pending = list_candidates(
            self.session,
            branch_id="KGM",
        )

        self.assertIn(
            candidate_id,
            [item.candidate_id for item in pending],
        )

        self.assertEqual(
            list_candidates(
                self.session,
                branch_id="PKPLY",
            ),
            [],
        )

    def test_branch_specific_service_aliases(self):

        pkply_service_id = uuid.uuid4()
        kgm_service_id = uuid.uuid4()

        suffix = uuid.uuid4().hex[:8]

        shared_alias = f"synthetic shared {suffix}"
        pkply_only_alias = f"synthetic pkply {suffix}"
        kgm_only_alias = f"synthetic kgm {suffix}"

        approved_at = datetime.now(timezone.utc)

        # Register temporary synthetic catalogue entries
        # using the migration role.
        with self.migration_engine.begin() as setup:

            setup.execute(
                Service.__table__.insert(),
                [
                    {
                        "service_id": pkply_service_id,
                        "canonical_name": f"PKPLY Service {suffix}",
                        "canonical_key": f"pkply service {suffix}",
                    },
                    {
                        "service_id": kgm_service_id,
                        "canonical_name": f"KGM Service {suffix}",
                        "canonical_key": f"kgm service {suffix}",
                    },
                ],
            )

            aliases = [
                ("PKPLY", shared_alias, pkply_service_id),
                ("KGM", shared_alias, kgm_service_id),
                ("PKPLY", pkply_only_alias, pkply_service_id),
                ("KGM", kgm_only_alias, kgm_service_id),
            ]

            setup.execute(
                ServiceAlias.__table__.insert(),
                [
                    {
                        "service_alias_id": uuid.uuid4(),
                        "branch_id": branch_id,
                        "normalized_alias": alias,
                        "source_label": alias,
                        "service_id": service_id,
                        "approved_by": "synthetic_reviewer",
                        "approved_at": approved_at,
                    }
                    for branch_id, alias, service_id in aliases
                ],
            )

        self.addCleanup(
            self._cleanup_synthetic_services,
            (pkply_service_id, kgm_service_id),
        )

        pkply_map, _, _ = _catalogue_maps(
            self.session,
            branch_id="PKPLY",
        )

        kgm_map, _, _ = _catalogue_maps(
            self.session,
            branch_id="KGM",
        )

        # Same alias must resolve independently.
        self.assertEqual(
            pkply_map[shared_alias],
            pkply_service_id,
        )

        self.assertEqual(
            kgm_map[shared_alias],
            kgm_service_id,
        )

        # Branch-exclusive aliases must not leak.
        self.assertIn(pkply_only_alias, pkply_map)
        self.assertNotIn(pkply_only_alias, kgm_map)

        self.assertIn(kgm_only_alias, kgm_map)
        self.assertNotIn(kgm_only_alias, pkply_map)
    
    def _cleanup_synthetic_services(self, service_ids):

        with self.migration_engine.begin() as cleanup:

            cleanup.execute(
                ServiceAlias.__table__.delete().where(
                    ServiceAlias.service_id.in_(service_ids)
                )
            )

            cleanup.execute(
                Service.__table__.delete().where(
                    Service.service_id.in_(service_ids)
                )
            )




if __name__ == "__main__":
    unittest.main()
