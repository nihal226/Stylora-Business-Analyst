"""Application settings for the Sheets ingestion phase."""

from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from dotenv import load_dotenv


@dataclass(frozen=True)
class Settings:
    branch_id: str
    branch_name: str
    spreadsheet_id: str
    worksheet_name: str
    worksheet_gid: int | None
    spreadsheet_locale: str
    data_start_date: date
    business_timezone: str
    oauth_client_secrets_path: Path
    oauth_token_key: str
    customer_id_secret: str
    sync_interval_seconds: int
    max_snapshot_reduction_fraction: float
    max_sync_retries: int

    @classmethod
    def from_environment(cls) -> "Settings":
        """Load local .env values and validate only Phase 1 settings."""
        load_dotenv()

        required = {
            "BRANCH_ID": os.getenv("BRANCH_ID", "PKPLY"),
            "BRANCH_NAME": os.getenv("BRANCH_NAME", "STYLORA_PKPLY"),
            "GOOGLE_SHEETS_SPREADSHEET_ID": os.getenv("GOOGLE_SHEETS_SPREADSHEET_ID", ""),
            "GOOGLE_SHEETS_WORKSHEET_NAME": os.getenv("GOOGLE_SHEETS_WORKSHEET_NAME", ""),
            "GOOGLE_OAUTH_CLIENT_SECRETS_FILE": os.getenv("GOOGLE_OAUTH_CLIENT_SECRETS_FILE", ""),
        }
        missing = [key for key, value in required.items() if not value.strip()]
        if missing:
            raise ValueError("Missing required configuration: " + ", ".join(missing))

        gid_text = os.getenv("GOOGLE_SHEETS_WORKSHEET_GID", "").strip()
        try:
            worksheet_gid = int(gid_text) if gid_text else None
        except ValueError as exc:
            raise ValueError("GOOGLE_SHEETS_WORKSHEET_GID must be an integer") from exc

        try:
            start_date = date.fromisoformat(os.getenv("DATA_START_DATE", "2026-01-01"))
        except ValueError as exc:
            raise ValueError("DATA_START_DATE must use YYYY-MM-DD format") from exc

        interval_text = os.getenv("SYNC_INTERVAL_SECONDS", "").strip()
        if not interval_text:
            interval_text = str(int(os.getenv("SYNC_INTERVAL_MINUTES", "5")) * 60)
        try:
            sync_interval_seconds = int(interval_text)
            max_sync_retries = int(os.getenv("SYNC_MAX_RETRIES", "4"))
            max_snapshot_reduction_fraction = float(os.getenv("SYNC_MAX_REDUCTION_FRACTION", "0.30"))
        except ValueError as exc:
            raise ValueError("Sync interval, retry count, or reduction threshold is invalid.") from exc
        if sync_interval_seconds < 30:
            raise ValueError("SYNC_INTERVAL_SECONDS must be at least 30 seconds.")
        if max_sync_retries < 0 or max_sync_retries > 8:
            raise ValueError("SYNC_MAX_RETRIES must be between 0 and 8.")
        if not 0 < max_snapshot_reduction_fraction < 1:
            raise ValueError("SYNC_MAX_REDUCTION_FRACTION must be between 0 and 1.")

        return cls(
            branch_id=required["BRANCH_ID"],
            branch_name=required["BRANCH_NAME"],
            spreadsheet_id=required["GOOGLE_SHEETS_SPREADSHEET_ID"],
            worksheet_name=required["GOOGLE_SHEETS_WORKSHEET_NAME"],
            worksheet_gid=worksheet_gid,
            spreadsheet_locale=os.getenv("GOOGLE_SHEETS_LOCALE", "en_US"),
            data_start_date=start_date,
            business_timezone=os.getenv("BUSINESS_TIMEZONE", "Asia/Kolkata"),
            oauth_client_secrets_path=Path(required["GOOGLE_OAUTH_CLIENT_SECRETS_FILE"]).expanduser(),
            oauth_token_key=os.getenv("GOOGLE_OAUTH_TOKEN_KEY", "pkply-google-sheets"),
            customer_id_secret=os.getenv("CUSTOMER_ID_SECRET", ""),
            sync_interval_seconds=sync_interval_seconds,
            max_snapshot_reduction_fraction=max_snapshot_reduction_fraction,
            max_sync_retries=max_sync_retries,
        )
