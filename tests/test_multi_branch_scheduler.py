
"""Tests for sequential multi-branch synchronization."""

import threading
import unittest

from types import SimpleNamespace
from unittest.mock import Mock, patch

from stylora_iq.scheduler import run_sync_cycle


BRANCH_IDS = (
    "PKPLY",
    "KGM",
    "PBVR",
    "ODKLY",
    "NDBSRY",
)


class SchedulerTests(unittest.TestCase):

    def setUp(self):
        self.settings = tuple(
            SimpleNamespace(branch_id=branch_id)
            for branch_id in BRANCH_IDS
        )

        self.stop_event = threading.Event()
        self.run_function = Mock()

    @patch("stylora_iq.scheduler.log_result")
    def test_all_branches_run_sequentially(self, mock_log):

        result = run_sync_cycle(
            self.settings,
            stop_event=self.stop_event,
            run_function=self.run_function,
        )

        self.assertTrue(result)
        self.assertEqual(self.run_function.call_count, 5)

        actual_order = [
            call.args[0].branch_id
            for call in self.run_function.call_args_list
        ]

        self.assertEqual(actual_order, list(BRANCH_IDS))

        for call in self.run_function.call_args_list:
            self.assertFalse(
                call.kwargs["interactive_auth"]
            )

    @patch("stylora_iq.scheduler.log_result")
    def test_network_failure_does_not_stop_cycle(self, mock_log):

        self.run_function.side_effect = [
            Mock(),
            RuntimeError("network_timeout"),
            Mock(),
            Mock(),
            Mock(),
        ]

        result = run_sync_cycle(
            self.settings,
            stop_event=self.stop_event,
            run_function=self.run_function,
        )

        self.assertTrue(result)
        self.assertEqual(self.run_function.call_count, 5)
        self.assertEqual(mock_log.call_count, 4)

    @patch("stylora_iq.scheduler.log_result")
    def test_permission_failure_does_not_stop_cycle(self, mock_log):

        self.run_function.side_effect = [
            Mock(),
            RuntimeError("permission_or_scope_error"),
            Mock(),
            Mock(),
            Mock(),
        ]

        result = run_sync_cycle(
            self.settings,
            stop_event=self.stop_event,
            run_function=self.run_function,
        )

        self.assertTrue(result)
        self.assertEqual(self.run_function.call_count, 5)

    @patch("stylora_iq.scheduler.log_result")
    def test_oauth_failure_stops_cycle(self, mock_log):

        self.run_function.side_effect = [
            Mock(),
            RuntimeError("reauthorization_required"),
        ]

        result = run_sync_cycle(
            self.settings,
            stop_event=self.stop_event,
            run_function=self.run_function,
        )

        self.assertFalse(result)
        self.assertEqual(self.run_function.call_count, 2)

    @patch("stylora_iq.scheduler.log_result")
    def test_preexisting_stop_request(self, mock_log):

        self.stop_event.set()

        result = run_sync_cycle(
            self.settings,
            stop_event=self.stop_event,
            run_function=self.run_function,
        )

        self.assertFalse(result)
        self.run_function.assert_not_called()

    @patch("stylora_iq.scheduler.log_result")
    def test_stop_request_between_branches(self, mock_log):

        def synchronize(settings, *, interactive_auth):
            self.stop_event.set()
            return Mock()

        self.run_function.side_effect = synchronize

        result = run_sync_cycle(
            self.settings,
            stop_event=self.stop_event,
            run_function=self.run_function,
        )

        self.assertFalse(result)
        self.assertEqual(self.run_function.call_count, 1)

    @patch("stylora_iq.scheduler.log_result")
    def test_unexpected_error_is_sanitized(self, mock_log):

        self.run_function.side_effect = [
            RuntimeError("synthetic-sensitive-detail"),
            Mock(),
            Mock(),
            Mock(),
            Mock(),
        ]

        with self.assertLogs(level="ERROR") as logs:

            result = run_sync_cycle(
                self.settings,
                stop_event=self.stop_event,
                run_function=self.run_function,
            )

        self.assertTrue(result)

        output = "\n".join(logs.output)

        self.assertIn("sync_operation_failed", output)
        self.assertNotIn("synthetic-sensitive-detail", output)


if __name__ == "__main__":
    unittest.main()
