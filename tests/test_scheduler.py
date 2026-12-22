from __future__ import annotations

import threading
import unittest
import os
from types import SimpleNamespace
from unittest.mock import patch
import uuid
from sqlalchemy import text

from stylora_iq.config import Settings
from stylora_iq.scheduler import run_continuously
from stylora_iq.sync_engine import SyncFailure, SyncResult, read_with_retries

RUN_DB = os.getenv("STYLORA_RUN_DB_TESTS") == "1"


class SchedulerTests(unittest.TestCase):
    
    def setUp(self):
        self.settings = SimpleNamespace(
            branch_id="PKPLY",
            sync_interval_seconds=300,
            max_sync_retries=3,
        )

        self.branch_ids = (
            "PKPLY",
            "KGM",
            "PBVR",
            "ODKLY",
            "NDBSRY",
        )

        self.branch_settings = {
            branch_id: SimpleNamespace(
                branch_id=branch_id,
                sync_interval_seconds=300,
                max_sync_retries=3,
            )
            for branch_id in self.branch_ids
        }

        branch_patcher = patch(
            "stylora_iq.scheduler.list_branch_ids",
            return_value=self.branch_ids,
        )

        settings_patcher = patch(
            "stylora_iq.scheduler.Settings.for_branch",
            side_effect=self.branch_settings.__getitem__,
        )

        branch_patcher.start()
        settings_patcher.start()

        self.addCleanup(branch_patcher.stop)
        self.addCleanup(settings_patcher.stop)


    def test_transient_api_failures_retry_with_bounded_backoff(self):
        calls=[]; waits=[]
        def fetch():
            calls.append(1)
            if len(calls)<3: raise RuntimeError("Google Sheets read failed (HTTP status 429).")
            return "synthetic snapshot"
        result,retries=read_with_retries(fetch,self.settings,sleep=waits.append,jitter=lambda low,high:0.0)
        self.assertEqual(result,"synthetic snapshot")
        self.assertEqual(retries,2)
        self.assertEqual(waits,[1.0,2.0])

    def test_authentication_failures_are_not_retried(self):
        calls=[]
        def fetch():
            calls.append(1)
            raise RuntimeError("OAuth reauthorization is required.")
        with self.assertRaises(SyncFailure) as caught:
            read_with_retries(fetch,self.settings,sleep=lambda _:self.fail("must not retry"))
        self.assertEqual(caught.exception.category,"reauthorization_required")
        self.assertEqual(len(calls),1)

    def test_continuous_scheduler_is_opt_in_and_stops_cleanly(self):
        event=threading.Event(); called=[]
        result=SyncResult(uuid.uuid4(),"no_change",0,0,0,0,0,0,0,0,0,0.1,1,1.0)
        def one_run(settings,*,interactive_auth):
            self.assertFalse(interactive_auth)
            called.append(True)
            event.set()
            return result
        with patch("stylora_iq.scheduler._oauth_token_present",return_value=True):
            run_continuously(self.settings,stop_event=event,run_function=one_run)
        self.assertEqual(len(called),1)

    def test_scheduler_stops_on_oauth_expiry_without_repeating_attempts(self):
        event=threading.Event(); called=[]
        def one_run(settings,*,interactive_auth):
            self.assertFalse(interactive_auth)
            called.append(True)
            raise SyncFailure("reauthorization_required", stage="source_fetch", exception_class="RefreshError")
        with patch("stylora_iq.scheduler._oauth_token_present",return_value=True):
            run_continuously(self.settings,stop_event=event,run_function=one_run)
        self.assertEqual(len(called),1)

    def test_settings_default_and_configurable_sync_interval(self):
        base={"GOOGLE_SHEETS_SPREADSHEET_ID":"synthetic-id", "GOOGLE_SHEETS_WORKSHEET_NAME":"Income",
              "GOOGLE_OAUTH_CLIENT_SECRETS_FILE":"C:/synthetic/oauth-client.json"}
        with patch("stylora_iq.config.load_dotenv"), patch.dict(os.environ,base,clear=True):
            self.assertEqual(Settings.from_environment().sync_interval_seconds,300)
        with patch("stylora_iq.config.load_dotenv"), patch.dict(os.environ,{**base,"SYNC_INTERVAL_SECONDS":"420"},clear=True):
            self.assertEqual(Settings.from_environment().sync_interval_seconds,420)

    @unittest.skipUnless(RUN_DB,"Set STYLORA_RUN_DB_TESTS=1 to exercise scheduler with the isolated test database.")
    def test_scheduler_callback_connects_only_to_isolated_test_database(self):
        from stylora_iq.db.connection import create_app_engine
        engine=create_app_engine(database_name="stylora_iq_test")
        event=threading.Event(); observed=[]
        result=SyncResult(uuid.uuid4(),"no_change",0,0,0,0,0,0,0,0,0,0.1,1,1.0)
        def one_run(settings,*,interactive_auth):
            self.assertFalse(interactive_auth)
            with engine.connect() as connection:
                observed.append(connection.execute(text("select current_database()")).scalar_one())
            event.set()
            return result
        try:
            with patch("stylora_iq.scheduler._oauth_token_present",return_value=True):
                run_continuously(self.settings,stop_event=event,run_function=one_run)
            self.assertEqual(observed,["stylora_iq_test"])
        finally:
            engine.dispose()


if __name__ == "__main__": unittest.main()
