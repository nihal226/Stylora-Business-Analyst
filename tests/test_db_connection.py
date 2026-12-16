from __future__ import annotations

import os
import unittest
from unittest.mock import patch

from stylora_iq.db.connection import app_database_url, migration_database_url


class DatabaseConnectionConfigTests(unittest.TestCase):
    def test_app_url_masks_password_and_requires_loopback(self) -> None:
        values = {
            "DATABASE_HOST": "127.0.0.1", "DATABASE_PORT": "5432",
            "DATABASE_NAME": "stylora_iq", "DATABASE_USER": "stylora_iq_app",
            "DATABASE_PASSWORD": "synthetic-password-for-test-only",
        }
        with patch("stylora_iq.db.connection.load_dotenv"), patch.dict(os.environ, values, clear=True):
            url = app_database_url()
        self.assertNotIn("synthetic-password-for-test-only", url.render_as_string(hide_password=True))
        self.assertNotIn("synthetic-password-for-test-only", repr(url))

    def test_remote_database_host_is_refused(self) -> None:
        values = {
            "DATABASE_HOST": "192.0.2.20", "DATABASE_PORT": "5432",
            "DATABASE_NAME": "stylora_iq", "DATABASE_USER": "app", "DATABASE_PASSWORD": "synthetic",
        }
        with patch("stylora_iq.db.connection.load_dotenv"), patch.dict(os.environ, values, clear=True):
            with self.assertRaisesRegex(ValueError, "loopback"):
                app_database_url()

    def test_migration_url_requires_explicit_target_database(self) -> None:
        values = {
            "DATABASE_HOST": "127.0.0.1", "DATABASE_PORT": "5432",
            "DATABASE_NAME": "stylora_iq", "MIGRATION_DATABASE_USER": "migrator",
            "MIGRATION_DATABASE_PASSWORD": "synthetic",
        }
        with patch("stylora_iq.db.connection.load_dotenv"), patch.dict(os.environ, values, clear=True):
            with self.assertRaisesRegex(ValueError, "ALEMBIC_DATABASE_NAME"):
                migration_database_url()
            os.environ["ALEMBIC_DATABASE_NAME"] = "stylora_iq_test"
            self.assertEqual(migration_database_url().database, "stylora_iq_test")


if __name__ == "__main__":
    unittest.main()
