"""User OAuth and protected token storage for local Windows development."""

from __future__ import annotations

import json
import logging
import re
import sys
from contextlib import redirect_stderr
from io import StringIO
from pathlib import Path
from typing import Any, Protocol

import google.auth.exceptions
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow


READONLY_SCOPE = "https://www.googleapis.com/auth/spreadsheets.readonly"
_TOKEN_SERVICE = "STYLORA IQ Google Sheets OAuth"


class TokenStore(Protocol):
    """Minimal interface for a secure local token store."""

    def get(self, key: str) -> str | None: ...

    def set(self, key: str, value: str) -> None: ...

    def delete(self, key: str) -> None: ...


class WindowsCredentialStore:
    """Use Windows Credential Manager; refuse plaintext fallback backends."""

    def __init__(self) -> None:
        if sys.platform != "win32":
            raise RuntimeError("OAuth token storage is currently supported only on Windows Credential Manager.")
        import keyring
        from keyring.backends.Windows import WinVaultKeyring

        self._keyring = keyring
        if not isinstance(keyring.get_keyring(), WinVaultKeyring):
            raise RuntimeError("A secure Windows Credential Manager backend is unavailable; refusing token storage.")

    def get(self, key: str) -> str | None:
        return self._keyring.get_password(_TOKEN_SERVICE, key)

    def set(self, key: str, value: str) -> None:
        self._keyring.set_password(_TOKEN_SERVICE, key, value)

    def delete(self, key: str) -> None:
        try:
            self._keyring.delete_password(_TOKEN_SERVICE, key)
        except self._keyring.errors.PasswordDeleteError:
            pass


def _validate_client_file(client_secrets_path: Path) -> None:
    if not client_secrets_path.is_file():
        raise FileNotFoundError("OAuth Desktop client JSON was not found at the configured local path.")
    repository_root = Path(__file__).resolve().parents[3]
    try:
        client_secrets_path.resolve().relative_to(repository_root)
    except ValueError:
        return
    raise ValueError("Store the OAuth Desktop client JSON outside the project repository.")


def _validate_token_key(token_key: str) -> None:
    if not re.fullmatch(r"[A-Za-z0-9._-]{1,64}", token_key):
        raise ValueError("GOOGLE_OAUTH_TOKEN_KEY must be 1–64 letters, digits, dots, underscores, or hyphens.")


def _authorized_user_credentials(token_json: str) -> Credentials | None:
    try:
        info: dict[str, Any] = json.loads(token_json)
        credentials = Credentials.from_authorized_user_info(info, scopes=[READONLY_SCOPE])
    except (ValueError, TypeError, KeyError):
        return None
    granted_scopes = set(credentials.scopes or ())
    if READONLY_SCOPE not in granted_scopes:
        return None
    return credentials


def _new_user_authorization(client_secrets_path: Path, token_store: TokenStore, token_key: str) -> Credentials:
    flow = InstalledAppFlow.from_client_secrets_file(str(client_secrets_path), scopes=[READONLY_SCOPE])
    # Offline access permits refresh; consent ensures a refresh token is issued on first setup.
    # wsgiref's default request handler logs the callback URL, including its
    # one-time authorization code. Suppress that stderr output while listening.
    prior_logging_disable = logging.root.manager.disable
    try:
        # The library's callback handler logs through Python logging (not only
        # sys.stderr), so disable log records as well as stderr for this window.
        logging.disable(logging.CRITICAL)
        with redirect_stderr(StringIO()):
            credentials = flow.run_local_server(
                host="localhost",
                port=0,
                open_browser=True,
                authorization_prompt_message=None,
                success_message="Authorization complete. You can close this browser tab.",
                access_type="offline",
                prompt="select_account login consent",
            )
    finally:
        logging.disable(prior_logging_disable)
    if not credentials.refresh_token:
        raise RuntimeError("Google did not return offline refresh permission; no token was stored.")
    token_store.set(token_key, credentials.to_json())
    return credentials


def load_oauth_credentials(
    client_secrets_path: Path,
    token_key: str,
    *,
    token_store: TokenStore | None = None,
    allow_interactive: bool = True,
) -> tuple[Credentials, TokenStore]:
    """Load, refresh, or obtain user credentials without writing tokens to files."""
    _validate_client_file(client_secrets_path)
    _validate_token_key(token_key)
    store = token_store or WindowsCredentialStore()

    serialized = store.get(token_key)
    credentials = _authorized_user_credentials(serialized) if serialized else None
    if credentials is not None and not credentials.refresh_token:
        credentials = None
    if credentials is not None and credentials.expired:
        if credentials.refresh_token:
            try:
                credentials.refresh(Request())
                store.set(token_key, credentials.to_json())
            except google.auth.exceptions.RefreshError:
                if not allow_interactive:
                    raise RuntimeError("OAuth reauthorization is required; run an interactive preview command.") from None
                # Revoked/expired refresh token: remove it and perform fresh browser consent.
                store.delete(token_key)
                credentials = None
        else:
            credentials = None

    if credentials is None and not allow_interactive:
        raise RuntimeError("OAuth authorization is not available; run an interactive preview command first.")
    if credentials is None:
        credentials = _new_user_authorization(client_secrets_path, store, token_key)
    return credentials, store
