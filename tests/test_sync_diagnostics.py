from __future__ import annotations

import unittest
from contextlib import redirect_stdout
from io import StringIO
from types import SimpleNamespace
from unittest.mock import patch

from stylora_iq.sync_engine import SyncFailure, safe_diagnostic_code
from stylora_iq.sync_cli import _status_command


class SyncDiagnosticsTests(unittest.TestCase):
    def test_diagnostic_contains_stage_class_and_safe_category_only(self):
        code = safe_diagnostic_code("snapshot_reconciliation", "IntegrityError", "database_integrity_error")
        self.assertEqual(code, "snapshot_reconciliation:IntegrityError:database_integrity_error")
        self.assertNotIn("parameter", code)

    def test_untrusted_stage_class_and_category_are_replaced(self):
        code = safe_diagnostic_code("customer-name", "Bad Class:mobile", "raw-record-value")
        self.assertEqual(code, "cli:Exception:sync_operation_failed")

    def test_sync_failure_keeps_safe_diagnostic_fields(self):
        error = SyncFailure("database_integrity_error", 0, stage="snapshot_reconciliation", exception_class="IntegrityError")
        self.assertEqual(error.category, "database_integrity_error")
        self.assertEqual(error.stage, "snapshot_reconciliation")
        self.assertEqual(error.exception_class, "IntegrityError")
        self.assertEqual(str(error), "database_integrity_error")

    def test_status_separates_successful_checkpoint_from_failed_latest_attempt(self):
        fake = {
            "latest_observed_sync_run_id": "successful-observation",
            "latest_applied_sync_run_id": "successful-checkpoint",
            "observed_status": "succeeded", "observed_at": "observed-time",
            "applied_status": "succeeded", "applied_at": "applied-time",
            "last_attempt_id": "failed-attempt", "operation_type": "full_snapshot_sync",
            "attempt_status": "failed", "attempt_started_at": "start", "attempt_finished_at": "finish",
            "rows_observed": 0, "rows_accepted": 0, "rows_inserted": 0, "rows_unchanged": 0,
            "rows_corrected": 0, "rows_pending_review": 0, "rows_rejected": 0, "rows_quarantined": 0,
            "retry_count": 0, "error_code": "snapshot_reconciliation:IntegrityError:database_integrity_error",
            "pending_candidates": 0,
        }
        output = StringIO()
        with patch("stylora_iq.sync_cli.synchronization_status", return_value=fake), redirect_stdout(output):
            _status_command(SimpleNamespace(branch_id="PKPLY"))
        report = output.getvalue()
        self.assertIn("Latest observed source snapshot: successful-observation; status=succeeded", report)
        self.assertIn("Applied business checkpoint: successful-checkpoint; status=succeeded", report)
        self.assertIn("Latest attempt: failed-attempt; operation=full_snapshot_sync; status=failed", report)
        self.assertIn("stage=snapshot_reconciliation; exception_class=IntegrityError", report)


if __name__ == "__main__":
    unittest.main()
