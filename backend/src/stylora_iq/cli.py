"""Command line entry point for a sanitized live read check."""

from __future__ import annotations

import logging
import argparse
import sys

from stylora_iq.config import Settings
from stylora_iq.normalize import parse_transactions, validate_headers
from stylora_iq.sheets import GoogleSheetsReader


def main() -> int:
    parser = argparse.ArgumentParser(description="Read-only STYLORA IQ Sheets preview")
    parser.add_argument(
        "--reauthenticate",
        action="store_true",
        help="remove only the configured STYLORA IQ OAuth token and start browser consent again",
    )
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    try:
        settings = Settings.from_environment()
        token_store = None
        if args.reauthenticate:
            from stylora_iq.oauth import WindowsCredentialStore

            token_store = WindowsCredentialStore()
            existing_token = token_store.get(settings.oauth_token_key)
            if existing_token is not None:
                token_store.delete(settings.oauth_token_key)
                print("The configured STYLORA IQ OAuth token was cleared.")
            else:
                print("No existing token was present under the configured key; starting fresh authorization.")
        reader = GoogleSheetsReader(
            settings.oauth_client_secrets_path,
            settings.oauth_token_key,
            token_store=token_store,
        )
        values = reader.read_values(settings.spreadsheet_id, settings.worksheet_name)
        if not values:
            print("Connection succeeded; the configured worksheet range is empty.")
            return 0
        validate_headers(values[0])
        summary = parse_transactions(
            values[1:],
            start_date=settings.data_start_date,
            branch_id=settings.branch_id,
            date_locale=settings.spreadsheet_locale,
            customer_id_secret=settings.customer_id_secret,
            business_timezone=settings.business_timezone,
        )
    except (ValueError, FileNotFoundError, RuntimeError) as exc:
        print(f"Ingestion check failed: {exc}", file=sys.stderr)
        return 1
    except Exception:
        # Auth and HTTP library errors can contain account identifiers or request details.
        print(
            "OAuth authorization or Sheets read failed; diagnostic details were suppressed. "
            "Check the local client file, browser consent, and spreadsheet access.",
            file=sys.stderr,
        )
        return 1

    print("Google Sheets read succeeded.")
    print(f"Worksheet rows returned (including header): {len(values)}")
    print(f"Valid dated bills from configured start date: {len(summary.transactions)}")
    print(f"Rows before start date: {summary.ignored_before_start_date}")
    print(f"Rows with invalid date or bill amount: {summary.invalid_rows}")
    print(f"Future-dated bills quarantined for review: {len(summary.quarantined_transactions)}")
    print(f"Data quality flags: {summary.quality_issue_count}")
    print("Customer names, mobile numbers, and raw row contents were not displayed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
