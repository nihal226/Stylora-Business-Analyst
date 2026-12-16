from __future__ import annotations

import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from google.oauth2.credentials import Credentials
from google.auth.exceptions import RefreshError

from stylora_iq.oauth import READONLY_SCOPE, load_oauth_credentials


class MemoryTokenStore:
    def __init__(self, value: str | None = None) -> None:
        self.value = value
        self.writes = 0
        self.deletes = 0

    def get(self, key: str) -> str | None:
        return self.value

    def set(self, key: str, value: str) -> None:
        self.value = value
        self.writes += 1

    def delete(self, key: str) -> None:
        self.value = None
        self.deletes += 1


def credentials(*, expired: bool = False) -> Credentials:
    expiry = datetime.now(timezone.utc) + timedelta(hours=1)
    if expired:
        expiry = datetime.now(timezone.utc) - timedelta(minutes=1)
    return Credentials(
        token="synthetic-access-token",
        refresh_token="synthetic-refresh-token",
        token_uri="https://oauth2.googleapis.com/token",
        client_id="synthetic-client-id",
        client_secret="synthetic-client-secret",
        scopes=[READONLY_SCOPE],
        expiry=expiry,
    )


class OAuthTests(unittest.TestCase):
    def test_valid_token_is_loaded_from_injected_secure_store_without_browser(self) -> None:
        store = MemoryTokenStore(credentials().to_json())
        with tempfile.TemporaryDirectory() as temp_dir:
            client_path = Path(temp_dir) / "oauth-client.json"
            client_path.write_text("{}", encoding="utf-8")
            with patch("stylora_iq.oauth.InstalledAppFlow.from_client_secrets_file") as flow:
                loaded, returned_store = load_oauth_credentials(client_path, "pkply", token_store=store)
        self.assertIn(READONLY_SCOPE, loaded.scopes or [])
        self.assertIs(returned_store, store)
        flow.assert_not_called()
        self.assertEqual(store.writes, 0)

    def test_expired_access_token_refreshes_and_persists_updated_token(self) -> None:
        store = MemoryTokenStore(credentials(expired=True).to_json())
        with tempfile.TemporaryDirectory() as temp_dir:
            client_path = Path(temp_dir) / "oauth-client.json"
            client_path.write_text("{}", encoding="utf-8")
            def refresh_credential(credential: Credentials, request: object) -> None:
                credential.token = "synthetic-refreshed-access-token"
                credential.expiry = datetime.now(timezone.utc) + timedelta(hours=1)

            with patch.object(Credentials, "refresh", autospec=True, side_effect=refresh_credential) as refresh:
                loaded, _ = load_oauth_credentials(client_path, "pkply", token_store=store)
        refresh.assert_called_once()
        self.assertEqual(store.writes, 1)
        self.assertIn(READONLY_SCOPE, loaded.scopes or [])
        self.assertIn("synthetic-refreshed-access-token", store.value or "")

    def test_first_authorization_uses_only_readonly_scope_and_stores_token(self) -> None:
        store = MemoryTokenStore()
        authorized = credentials()
        with tempfile.TemporaryDirectory() as temp_dir:
            client_path = Path(temp_dir) / "oauth-client.json"
            client_path.write_text("{}", encoding="utf-8")
            with patch("stylora_iq.oauth.InstalledAppFlow.from_client_secrets_file") as create_flow:
                flow = create_flow.return_value
                flow.run_local_server.return_value = authorized
                loaded, _ = load_oauth_credentials(client_path, "pkply", token_store=store)
        create_flow.assert_called_once_with(str(client_path), scopes=[READONLY_SCOPE])
        self.assertEqual(flow.run_local_server.call_args.kwargs["access_type"], "offline")
        self.assertEqual(flow.run_local_server.call_args.kwargs["prompt"], "select_account login consent")
        self.assertIsNotNone(store.value)
        self.assertEqual(json.loads(store.value or "")["refresh_token"], "synthetic-refresh-token")
        self.assertEqual(loaded.scopes, [READONLY_SCOPE])

    def test_client_json_inside_repository_is_rejected(self) -> None:
        from stylora_iq.oauth import _validate_client_file

        repository_root = Path(__file__).resolve().parents[1]
        client_path = repository_root / "oauth-client-test.json"
        client_path.write_text("{}", encoding="utf-8")
        try:
            with self.assertRaisesRegex(ValueError, "outside the project repository"):
                _validate_client_file(client_path)
        finally:
            client_path.unlink()

    def test_noninteractive_scheduler_never_opens_browser_without_token(self) -> None:
        store = MemoryTokenStore()
        with tempfile.TemporaryDirectory() as temp_dir:
            client_path = Path(temp_dir) / "oauth-client.json"
            client_path.write_text("{}", encoding="utf-8")
            with patch("stylora_iq.oauth.InstalledAppFlow.from_client_secrets_file") as flow:
                with self.assertRaisesRegex(RuntimeError, "interactive preview command"):
                    load_oauth_credentials(client_path, "pkply", token_store=store, allow_interactive=False)
        flow.assert_not_called()

    def test_noninteractive_expired_token_reports_reauthorization_without_browser(self) -> None:
        store = MemoryTokenStore(credentials(expired=True).to_json())
        with tempfile.TemporaryDirectory() as temp_dir:
            client_path = Path(temp_dir) / "oauth-client.json"
            client_path.write_text("{}", encoding="utf-8")
            with patch.object(Credentials, "refresh", autospec=True, side_effect=RefreshError("synthetic")):
                with patch("stylora_iq.oauth.InstalledAppFlow.from_client_secrets_file") as flow:
                    with self.assertRaisesRegex(RuntimeError, "interactive preview command"):
                        load_oauth_credentials(client_path, "pkply", token_store=store, allow_interactive=False)
        flow.assert_not_called()
        self.assertEqual(store.deletes, 0)


if __name__ == "__main__":
    unittest.main()
