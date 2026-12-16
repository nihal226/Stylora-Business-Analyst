from __future__ import annotations

import unittest
from datetime import date
from decimal import Decimal
from types import SimpleNamespace

from stylora_iq.pipeline import prepare_snapshot, reconcile_rows
from stylora_iq.db.fingerprints import transaction_fingerprint
from stylora_iq.normalize import parse_transactions


def header():
    row = [""] * 17
    for col, value in {1: "Date", 2: "Timestamp", 4: "Mobile Number", 5: "Gender", 6: "Staff Name", 7: "Work Details [Row 1]", 8: "Bill Amount", 9: "Payment Mode", 12: "Service At"}.items():
        row[col] = value
    return row


def bill(*, date_value="01/02/2026", timestamp="01/02/2026 10:00:00", amount="100.25", mobile="9876543210", services="Synthetic A, Synthetic B", payment="GPay", section="STYLORA WOMENS", staff="Synthetic Staff"):
    row = [""] * 17
    row[1], row[2], row[3], row[4] = date_value, timestamp, "Synthetic Customer", mobile
    row[5], row[6], row[7], row[8], row[9], row[12] = "Female", staff, services, amount, payment, section
    return row


class PipelineTests(unittest.TestCase):
    def setUp(self):
        self.settings = SimpleNamespace(
            branch_id="PKPLY", data_start_date=date(2026, 1, 1),
            customer_id_secret="synthetic-only-secret", spreadsheet_locale="en_US",
            business_timezone="Asia/Kolkata",
        )

    def test_snapshot_preview_reconciles_all_financial_slices(self):
        snapshot = prepare_snapshot([header(), bill(), bill(date_value="02/02/2026", timestamp="02/02/2026 10:00:00", amount="0.00", mobile="")], self.settings, as_of_date=date(2026, 12, 1))
        result = reconcile_rows(snapshot.transactions)
        self.assertEqual(result.transaction_count, 2)
        self.assertEqual(result.revenue, Decimal("100.25"))
        self.assertEqual(sum(result.monthly_amounts.values()), result.revenue)
        self.assertEqual(sum(result.payment_amounts.values()), result.revenue)
        self.assertEqual(sum(result.section_amounts.values()), result.revenue)
        self.assertEqual(result.identified_customers, 1)

    def test_fingerprint_multiset_ignores_source_order_and_tracks_multiplicity(self):
        first = prepare_snapshot([header(), bill(), bill(timestamp="01/02/2026 10:00:00")], self.settings, as_of_date=date(2026, 12, 1))
        reordered = prepare_snapshot([header(), bill(timestamp="01/02/2026 10:00:00"), bill()], self.settings, as_of_date=date(2026, 12, 1))
        self.assertEqual(first.snapshot_digest, reordered.snapshot_digest)
        self.assertEqual(list(first.fingerprint_counts.values()), [2])

    def test_future_and_rejected_rows_are_separated_without_personal_data(self):
        snapshot = prepare_snapshot([
            header(),
            bill(date_value="01/01/2027"),
            bill(date_value="not a date", amount="broken", mobile="9876543210"),
        ], self.settings, as_of_date=date(2026, 12, 14))
        self.assertEqual(len(snapshot.transactions), 0)
        self.assertEqual(len(snapshot.quarantined), 1)
        self.assertEqual(len(snapshot.rejected), 1)
        self.assertEqual(set(snapshot.rejected[0].reason_codes), {"invalid_transaction_date", "invalid_bill_amount"})
        self.assertFalse(hasattr(snapshot.rejected[0], "raw_row"))

    def test_mobile_secret_changes_customer_id_not_transaction_fingerprint(self):
        parsed1 = parse_transactions([bill()], start_date=date(2026, 1, 1), branch_id="PKPLY", customer_id_secret="secret-a", as_of_date=date(2026, 12, 1)).transactions[0]
        parsed2 = parse_transactions([bill()], start_date=date(2026, 1, 1), branch_id="PKPLY", customer_id_secret="secret-b", as_of_date=date(2026, 12, 1)).transactions[0]
        self.assertNotEqual(parsed1.customer_id, parsed2.customer_id)
        def fp(row):
            return transaction_fingerprint(branch_id=row.branch_id, transaction_date=row.transaction_date, submitted_at=row.submitted_at,
                bill_amount_inr=row.bill_amount_inr, staff_id=row.staff_id, staff_source=row.staff_name,
                service_labels=row.services, payment_mode_source=row.payment_mode_source, salon_section_source=row.salon_section_source)
        self.assertEqual(fp(parsed1), fp(parsed2))


if __name__ == "__main__":
    unittest.main()
