from __future__ import annotations

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from datetime import date
from decimal import Decimal

from stylora_iq.normalize import parse_transactions, validate_headers


def source_row(
    *,
    transaction_date: str = "05/01/2026",
    timestamp: str = "05/01/2026 14:32:10",
    customer_name: str = "Synthetic Customer",
    mobile: str = "9876543210",
    work: str = "Clean Up, De Tan",
    amount: str = "₹800.00",
    product: str = "0",
) -> list[str]:
    row = [""] * 17
    row[1] = transaction_date
    row[2] = timestamp
    row[3] = customer_name
    row[4] = mobile
    row[5] = "Female"
    row[6] = "AB Staff"
    row[7] = work
    row[8] = amount
    row[9] = "GPay"
    row[10] = "ignored score"
    row[11] = product
    row[12] = "STYLORA WOMENS"
    row[14] = "ignored remark"
    row[15] = "ignored second work detail"
    return row


class IngestionTests(unittest.TestCase):
    def test_header_validation_uses_row_two_required_columns(self) -> None:
        header = [""] * 17
        for index, label in {
            1: "Date",
            2: "Timestamp",
            4: "Mobile Number",
            5: "Gender",
            6: "Staff Name",
            7: "Work Details [Row 1]",
            8: "Bill Amount",
            9: "Payment Mode",
            12: "Service At",
        }.items():
            header[index] = label
        validate_headers(header)
        header[8] = "Amount"
        with self.assertRaisesRegex(ValueError, "column I"):
            validate_headers(header)

    def test_one_bill_with_multiple_services_keeps_revenue_once(self) -> None:
        summary = parse_transactions(
            [source_row()],
            start_date=date(2026, 1, 1),
            branch_id="PKPLY",
            customer_id_secret="synthetic-test-secret",
        )
        self.assertEqual(len(summary.transactions), 1)
        transaction = summary.transactions[0]
        self.assertEqual(transaction.services, ("Clean Up", "De Tan"))
        self.assertEqual(transaction.bill_amount_inr, Decimal("800.00"))
        self.assertEqual(transaction.branch_id, "PKPLY")
        self.assertEqual(transaction.source_row_number, 3)

    def test_date_boundary_and_invalid_rows_are_counted_without_details(self) -> None:
        rows = [
            source_row(transaction_date="12/31/2025"),
            source_row(transaction_date="not a date"),
            source_row(amount="not an amount"),
            source_row(transaction_date="01/01/2026"),
        ]
        summary = parse_transactions(rows, start_date=date(2026, 1, 1), branch_id="PKPLY")
        self.assertEqual(len(summary.transactions), 1)
        self.assertEqual(summary.ignored_before_start_date, 1)
        self.assertEqual(summary.invalid_rows, 2)

    def test_us_locale_parses_month_first_two_digit_year(self) -> None:
        summary = parse_transactions(
            [source_row(transaction_date="01-05-26")],
            start_date=date(2026, 1, 1),
            branch_id="PKPLY",
            date_locale="en_US",
        )
        self.assertEqual(summary.transactions[0].transaction_date, date(2026, 1, 5))

    def test_mobile_is_keyed_and_never_returned_as_raw_value(self) -> None:
        summary = parse_transactions(
            [source_row()],
            start_date=date(2026, 1, 1),
            branch_id="PKPLY",
            customer_id_secret="synthetic-test-secret",
        )
        record = summary.transactions[0]
        self.assertTrue(record.customer_id.startswith("cust_"))
        self.assertNotIn("9876543210", repr(record))
        self.assertNotIn("Synthetic Customer", repr(record))

    def test_invalid_product_does_not_drop_bill_or_become_product_fact(self) -> None:
        summary = parse_transactions(
            [source_row(product="unrelated text")],
            start_date=date(2026, 1, 1),
            branch_id="PKPLY",
        )
        self.assertEqual(len(summary.transactions), 1)
        self.assertEqual(summary.transactions[0].bill_amount_inr, Decimal("800.00"))
        self.assertFalse(hasattr(summary.transactions[0], "products"))

    def test_mobile_without_secret_is_unidentified_but_revenue_is_kept(self) -> None:
        summary = parse_transactions(
            [source_row()], start_date=date(2026, 1, 1), branch_id="PKPLY"
        )
        self.assertEqual(len(summary.transactions), 1)
        self.assertIsNone(summary.transactions[0].customer_id)
        self.assertEqual(summary.transactions[0].bill_amount_inr, Decimal("800.00"))
        self.assertNotIn("invalid_mobile_number", summary.transactions[0].quality_flags)

    def test_invalid_mobile_is_flagged_even_without_customer_secret(self) -> None:
        summary = parse_transactions(
            [source_row(mobile="123")],
            start_date=date(2026, 1, 1),
            branch_id="PKPLY",
        )
        self.assertIn("invalid_mobile_number", summary.transactions[0].quality_flags)

    def test_mobile_with_alphabetic_text_is_invalid(self) -> None:
        summary = parse_transactions(
            [source_row(mobile="call 9876543210")],
            start_date=date(2026, 1, 1),
            branch_id="PKPLY",
        )
        self.assertIn("invalid_mobile_number", summary.transactions[0].quality_flags)

    def test_ambiguous_text_date_uses_spreadsheet_locale(self) -> None:
        summary = parse_transactions(
            [source_row(transaction_date="01-02-26")], start_date=date(2026, 1, 1),
            branch_id="PKPLY", date_locale="en_US", as_of_date=date(2026, 12, 31),
        )
        self.assertEqual(summary.transactions[0].transaction_date, date(2026, 1, 2))

    def test_numeric_sheets_date_serial(self) -> None:
        from stylora_iq.normalize import _parse_date
        self.assertEqual(_parse_date(46023), date(2026, 1, 1))

    def test_future_date_is_quarantined_without_personal_data(self) -> None:
        row = source_row(transaction_date="12/15/2026")
        summary = parse_transactions(
            [row], start_date=date(2026, 1, 1), branch_id="PKPLY", as_of_date=date(2026, 12, 14)
        )
        self.assertEqual(len(summary.transactions), 0)
        self.assertEqual(len(summary.quarantined_transactions), 1)
        quarantined = summary.quarantined_transactions[0]
        self.assertEqual(quarantined.transaction_date, date(2026, 12, 15))
        self.assertNotIn("9876543210", repr(quarantined))
        self.assertNotIn("Synthetic Customer", repr(quarantined))

    def test_hmac_customer_id_is_stable_and_full_length(self) -> None:
        from stylora_iq.normalize import _customer_id
        first = _customer_id("+91 98765-43210", "secret-a")
        self.assertEqual(first, _customer_id("9876543210", "secret-a"))
        self.assertNotEqual(first, _customer_id("9876543210", "secret-b"))
        self.assertEqual(len(first), len("cust_") + 64)

    def test_aliases_preserve_source_and_unknown_categories(self) -> None:
        row = source_row(work="Facial, fac"); row[9] = "New Wallet"; row[12] = "VIP Lounge"
        summary = parse_transactions(
            [row], start_date=date(2026, 1, 1), branch_id="PKPLY", as_of_date=date(2026, 12, 31),
            service_aliases={"fac": "Facial"},
        )
        txn = summary.transactions[0]
        self.assertEqual(txn.services, ("Facial", "fac"))
        self.assertEqual(txn.normalized_services, ("Facial", "Facial"))
        self.assertEqual(txn.payment_mode_source, "New Wallet")
        self.assertIsNone(txn.payment_mode)
        self.assertEqual(txn.salon_section_source, "VIP Lounge")
        self.assertIsNone(txn.salon_section)

    def test_zero_value_bill_is_retained_and_flagged(self) -> None:
        summary = parse_transactions(
            [source_row(amount="0")], start_date=date(2026, 1, 1), branch_id="PKPLY",
            as_of_date=date(2026, 12, 31),
        )
        self.assertEqual(len(summary.transactions), 1)
        self.assertEqual(summary.transactions[0].bill_amount_inr, Decimal("0.00"))
        self.assertIn("zero_value_bill", summary.transactions[0].quality_flags)

    def test_amount_with_subcent_precision_is_rejected_instead_of_rounded(self) -> None:
        summary = parse_transactions(
            [source_row(amount="12.345")], start_date=date(2026, 1, 1), branch_id="PKPLY"
        )
        self.assertEqual(summary.transactions, ())
        self.assertEqual(summary.rejected_transactions[0].reason_codes, ("invalid_bill_amount",))

    def test_customer_secret_setup_is_local_and_does_not_overwrite(self) -> None:
        from stylora_iq.secret_setup import configure_secret
        with TemporaryDirectory() as directory:
            env_file = Path(directory) / ".env"
            self.assertTrue(configure_secret(env_file))
            content = env_file.read_text(encoding="utf-8")
            self.assertIn("CUSTOMER_ID_SECRET=", content)
            self.assertFalse(configure_secret(env_file))
            self.assertEqual(content, env_file.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
