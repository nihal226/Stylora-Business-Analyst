"""Read-only Google Sheets API access."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from google.auth.transport.requests import Request
from google_auth_httplib2 import AuthorizedHttp
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
import httplib2

from stylora_iq.oauth import READONLY_SCOPE, TokenStore, load_oauth_credentials


class GoogleSheetsReader:
    """Fetch the header and transaction rows with a user's read-only grant."""

    def __init__(
        self,
        client_secrets_path: Path,
        token_key: str,
        service: Any | None = None,
        token_store: TokenStore | None = None,
        allow_interactive_auth: bool = True,
        request_timeout_seconds: int = 30,
    ) -> None:
        self._token_store = token_store
        self._token_key = token_key
        self._credentials = None
        if service is None:
            self._credentials, self._token_store = load_oauth_credentials(
                client_secrets_path,
                token_key,
                token_store=token_store,
                allow_interactive=allow_interactive_auth,
            )
            if READONLY_SCOPE not in set(self._credentials.scopes or ()):
                raise RuntimeError("OAuth authorization does not include the required read-only Sheets scope.")
            authorized_http = AuthorizedHttp(self._credentials, http=httplib2.Http(timeout=request_timeout_seconds))
            service = build("sheets", "v4", http=authorized_http, cache_discovery=False)
        self._service = service

    def _refresh_if_needed(self) -> None:
        if self._credentials is not None and self._credentials.expired:
            if not self._credentials.refresh_token:
                raise RuntimeError("OAuth access expired and no refresh token is available; run authorization again.")
            self._credentials.refresh(Request())
            self._save_token()

    def _save_token(self) -> None:
        if self._credentials is not None and self._token_store is not None:
            self._token_store.set(self._token_key, self._credentials.to_json())

    def read_values(
        self,
        spreadsheet_id: str,
        worksheet_name: str,
        cell_range: str = "A2:Q",
        ) -> list[list]:
        """Read A2:Q so the manually calculated first row is never ingested."""
        escaped_title = worksheet_name.replace("'", "''")
        requested_range = f"'{escaped_title}'!{cell_range}"
        self._refresh_if_needed()
        try:
            response = (
                self._service.spreadsheets()
                .values()
                .get(
                    spreadsheetId=spreadsheet_id,
                    range=requested_range,
                    valueRenderOption="UNFORMATTED_VALUE",
                    dateTimeRenderOption="SERIAL_NUMBER",
                )
                .execute(num_retries=0)
            )
        except HttpError as exc:
            status = getattr(getattr(exc, "resp", None), "status", "unknown")
            raise RuntimeError(f"Google Sheets read failed (HTTP status {status}).") from None
        finally:
            # google-api-python-client may refresh credentials during execute().
            self._save_token()
        return response.get("values", [])
