"""Application settings for the Sheets ingestion phase."""

from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from dotenv import load_dotenv
from dataclasses import replace

from stylora_iq.branches import (
    BranchConfig,
    get_branch_config,
    list_branch_ids,
)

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
    def for_branch(cls, branch_id: str) -> "Settings":
        config = get_branch_config(branch_id)
        base = cls.from_environment()

        if config.branch_id == "PKPLY":
            spreadsheet_id = os.getenv("GOOGLE_SHEETS_SPREADSHEET_ID", "").strip()
        else:
            spreadsheet_id = os.getenv(f"GOOGLE_SHEETS_SPREADSHEET_ID_{config.branch_id}", "").strip()

        if not spreadsheet_id:
            raise ValueError(f"Spreadsheet ID is not configured for {config.branch_id}.")

        return replace(
            base,
            branch_id=config.branch_id,
            branch_name=config.branch_name,
            spreadsheet_id=spreadsheet_id,
            worksheet_name=config.worksheet_name,
            worksheet_gid=(
                base.worksheet_gid
                if config.branch_id == "PKPLY"
                else None
            ),
        )

    @classmethod
    def for_all_branches(cls) -> tuple["Settings", ...]:
        return tuple(
            cls.for_branch(branch_id)
            for branch_id in list_branch_ids()
        )
    @property
    def branch_config(self) -> BranchConfig:
        return get_branch_config(self.branch_id)

    @property
    def cell_range(self) -> str:
        return self.branch_config.cell_range

    @property
    def first_source_row_number(self) -> int:
        return self.branch_config.first_source_row_number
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
