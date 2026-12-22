
"""Tests for multi-branch configuration and normalization."""

import unittest
from datetime import date, datetime
from decimal import Decimal

from stylora_iq.branches import (
    get_branch_config,
    list_branch_ids,
)

from stylora_iq.normalize import (
    _parse_date,
    _parse_timestamp,
    parse_transactions,
    validate_headers,
)


class TestMultiBranch(unittest.TestCase):

    def test_registered_branches(self):
        self.assertEqual(
            set(list_branch_ids()),
            {"PKPLY", "KGM", "PBVR", "ODKLY", "NDBSRY"},
        )

    def test_unknown_branch(self):
        with self.assertRaises(ValueError):
            get_branch_config("UNKNOWN")

    def test_dmy_date(self):
        self.assertEqual(
            _parse_date("04/06/2026", date_order="DMY"),
            date(2026, 6, 4),
        )

    def test_mdy_date(self):
        self.assertEqual(
            _parse_date("04/06/2026", date_order="MDY"),
            date(2026, 4, 6),
        )

    def test_strict_date_order(self):
        self.assertIsNone(
            _parse_date("24/06/2026", date_order="MDY")
        )

    def test_legacy_date_fallback(self):
        self.assertEqual(
            _parse_date("24/06/2026"),
            date(2026, 6, 24),
        )

    def test_timestamp_orders(self):
        self.assertEqual(
            _parse_timestamp("04/06/2026 14:30", "DMY"),
            datetime(2026, 6, 4, 14, 30),
        )

        self.assertEqual(
            _parse_timestamp("04/06/2026 14:30", "MDY"),
            datetime(2026, 4, 6, 14, 30),
        )

    def test_serial_dates(self):
        self.assertEqual(
            _parse_date(46023),
            date(2026, 1, 1),
        )

        self.assertEqual(
            _parse_timestamp(46023.5),
            datetime(2026, 1, 1, 12, 0),
        )

    def test_pbvr_headers(self):
        header = [
            "Month", "DATE", "Timestamp",
            "CUSTOMER NAME", "Mobile", "",
            "Staff Name", "Work Details [Row 1]",
            "Bill Amount", "Mode of Payment",
            "Column 10", "Product Used",
        ]

        validate_headers(header, branch_id="PBVR")

    def test_invalid_headers(self):
        with self.assertRaises(ValueError):
            validate_headers(
                ["Month", "Wrong Header"],
                branch_id="KGM",
            )

    def test_all_branch_normalization(self):

        for branch_id in list_branch_ids():

            with self.subTest(branch=branch_id):

                config = get_branch_config(branch_id)
                columns = config.columns

                row = [""] * 17

                row[columns.transaction_date] = (
                    "2026-06-04"
                )
                row[columns.timestamp] = (
                    "2026-06-04 14:30:00"
                )
                row[columns.customer_name] = "Synthetic"
                row[columns.staff_name] = "TEST"
                row[columns.gender] = "Male"
                row[columns.services] = (
                    "Haircut, Beard Trim"
                )
                row[columns.bill_amount] = 500
                row[columns.payment_mode] = "GPay"

                if columns.salon_section is not None:
                    row[columns.salon_section] = (
                        "STYLORA GENTS"
                    )

                result = parse_transactions(
                    [row],
                    start_date=date(2026, 1, 1),
                    branch_id=branch_id,
                    as_of_date=date(2026, 12, 21),
                )

                self.assertEqual(
                    len(result.transactions), 1
                )

                self.assertEqual(result.invalid_rows, 0)

                transaction = result.transactions[0]

                self.assertEqual(
                    transaction.branch_id, branch_id
                )

                self.assertEqual(
                    transaction.bill_amount_inr,
                    Decimal("500.00"),
                )

                self.assertEqual(
                    transaction.transaction_date,
                    date(2026, 6, 4),
                )

                self.assertEqual(
                    transaction.services,
                    ("Haircut", "Beard Trim"),
                )

                self.assertEqual(
                    transaction.payment_mode, "GPay"
                )

                self.assertEqual(
                    transaction.source_row_number,
                    config.first_source_row_number,
                )

                if columns.salon_section is None:
                    self.assertIsNone(
                        transaction.salon_section
                    )
                    self.assertNotIn(
                        "missing_salon_section",
                        transaction.quality_flags,
                    )
                else:
                    self.assertEqual(
                        transaction.salon_section,
                        "STYLORA GENTS",
                    )


if __name__ == "__main__":
    unittest.main()
