from __future__ import annotations

import unittest
from datetime import date, datetime, timezone, timedelta
from decimal import Decimal

from sqlalchemy import Numeric
from sqlalchemy.orm import configure_mappers

from stylora_iq.db import Base
from stylora_iq.db.fingerprints import FINGERPRINT_VERSION, transaction_fingerprint
import stylora_iq.db.models as models


class DatabaseModelTests(unittest.TestCase):
    def test_exactly_sixteen_logical_tables_are_registered(self) -> None:
        self.assertEqual(len(Base.metadata.tables), 16)
        self.assertEqual(
            set(Base.metadata.tables),
            {f"stylora.{name}" for name in (
                "branches", "customers", "staff", "staff_aliases", "services",
                "service_aliases", "payment_modes", "salon_sections", "transactions",
                "transaction_services", "transaction_revisions", "sync_runs",
                "sync_review_candidates", "data_quality_issues", "rejected_rows", "audit_logs",
            )},
        )

    def test_orm_relationships_configure(self) -> None:
        configure_mappers()
        self.assertEqual(models.Transaction.__mapper__.relationships["services"].mapper.class_, models.TransactionService)
        self.assertEqual(models.Transaction.__mapper__.relationships["customer"].mapper.class_, models.Customer)

    def test_bill_amount_is_numeric_12_2_and_not_on_service_links(self) -> None:
        amount_type = models.Transaction.__table__.c.bill_amount_inr.type
        self.assertIsInstance(amount_type, Numeric)
        self.assertEqual((amount_type.precision, amount_type.scale), (12, 2))
        self.assertNotIn("bill_amount_inr", models.TransactionService.__table__.c)

    def test_customer_and_staff_constraints_are_branch_scoped(self) -> None:
        transaction_fks = {
            tuple(element.parent.name for element in constraint.elements)
            for constraint in models.Transaction.__table__.foreign_key_constraints
        }
        self.assertIn(("branch_id", "customer_id"), transaction_fks)
        self.assertIn(("branch_id", "staff_id"), transaction_fks)

    def test_fingerprint_is_versioned_and_independent_of_customer_secret(self) -> None:
        fields = dict(
            branch_id="PKPLY", transaction_date=date(2026, 1, 2),
            submitted_at=datetime(2026, 1, 2, 9, 0, tzinfo=timezone(timedelta(hours=5, minutes=30))),
            bill_amount_inr=Decimal("100.0"), staff_id="staff_synthetic",
            service_labels=("Synthetic service",), payment_mode_source="Synthetic payment",
            salon_section_source="Synthetic section",
        )
        first = transaction_fingerprint(**fields)
        second = transaction_fingerprint(**{**fields, "bill_amount_inr": Decimal("100.00")})
        self.assertEqual(first.version, FINGERPRINT_VERSION)
        self.assertEqual(first.digest, second.digest)
        self.assertEqual(len(first.digest), 64)

    def test_fingerprint_canonicalizes_timezone_to_utc(self) -> None:
        source_fields = dict(
            branch_id="PKPLY", transaction_date=date(2026, 1, 2),
            bill_amount_inr=Decimal("100.00"), staff_id=None, service_labels=(),
            payment_mode_source=None, salon_section_source=None,
        )
        local_time = datetime(2026, 1, 2, 9, 0, tzinfo=timezone(timedelta(hours=5, minutes=30)))
        utc_time = datetime(2026, 1, 2, 3, 30, tzinfo=timezone.utc)
        self.assertEqual(
            transaction_fingerprint(**source_fields, submitted_at=local_time).digest,
            transaction_fingerprint(**source_fields, submitted_at=utc_time).digest,
        )
