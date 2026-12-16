from __future__ import annotations

import os
import unittest
import uuid
import hashlib
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace

from sqlalchemy import text

from stylora_iq.db.models import SyncRun
from stylora_iq.pipeline import prepare_snapshot
from stylora_iq.sync_engine import reconcile_snapshot_in_transaction, recover_interrupted_runs
from stylora_iq.review import resolve_candidate


RUN = os.getenv("STYLORA_RUN_DB_TESTS") == "1"


def _settings():
    return SimpleNamespace(branch_id="PKPLY", data_start_date=date(2026, 1, 1), customer_id_secret="synthetic-only-secret",
        spreadsheet_locale="en_US", business_timezone="Asia/Kolkata", max_snapshot_reduction_fraction=0.30)


def _header():
    values=[""]*17
    for i,v in {1:"Date",2:"Timestamp",4:"Mobile Number",5:"Gender",6:"Staff Name",7:"Work Details [Row 1]",8:"Bill Amount",9:"Payment Mode",12:"Service At"}.items(): values[i]=v
    return values


def _bill(day="03/05/2026", timestamp="03/05/2026 10:00:00", amount="20.00", services="Synthetic A", mobile="9876543210", staff="Synthetic Staff"):
    r=[""]*17
    r[1],r[2],r[3],r[4]=day,timestamp,"Synthetic Customer",mobile
    r[5],r[6],r[7],r[8],r[9],r[12]="Female",staff,services,amount,"GPay","STYLORA WOMENS"
    return r


@unittest.skipUnless(RUN, "Set STYLORA_RUN_DB_TESTS=1 to run against stylora_iq_test.")
class SyncEngineIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from stylora_iq.db.connection import create_app_engine
        from sqlalchemy.orm import Session
        cls.engine=create_app_engine(database_name="stylora_iq_test")
        with cls.engine.connect() as c:
            if c.execute(text("select current_database()")).scalar_one() != "stylora_iq_test":
                raise RuntimeError("Refusing sync integration tests outside isolated test database.")
            if c.execute(text("select count(*) from stylora.transactions")).scalar_one():
                raise RuntimeError("Isolated test database has unexpected persisted synthetic transactions.")
        cls.Session=Session

    @classmethod
    def tearDownClass(cls):
        cls.engine.dispose()

    def setUp(self):
        self.connection=self.engine.connect()
        self.outer=self.connection.begin()
        self.session=self.Session(bind=self.connection, expire_on_commit=False)

    def tearDown(self):
        self.session.close()
        if self.outer.is_active: self.outer.rollback()
        self.connection.close()

    def _run(self, values):
        snapshot=prepare_snapshot([_header(), *values], _settings(), as_of_date=date(2026,12,1))
        run=SyncRun(branch_id="PKPLY", status="started")
        self.session.add(run); self.session.flush()
        result=reconcile_snapshot_in_transaction(self.session,snapshot,run=run,settings=_settings())
        return snapshot,result

    @staticmethod
    def _large_snapshot_rows(count=20_000):
        rows=[]
        for index in range(count):
            seconds=index % 86_400
            timestamp=f"03/05/2026 {seconds // 3600:02d}:{seconds // 60 % 60:02d}:{seconds % 60:02d}"
            rows.append(_bill(timestamp=timestamp))
        return rows

    def test_large_snapshot_unchanged_then_mixed_changes_reconciles_without_compile_error(self):
        original=self._large_snapshot_rows()
        _,first=self._run(original)
        self.assertEqual(first.inserted,20_000)

        _,unchanged=self._run(original)
        self.assertEqual(unchanged.status,"no_change")
        self.assertEqual(unchanged.unchanged,20_000)

        mixed=list(original)
        mixed[100]=_bill(timestamp="03/05/2026 00:01:40",amount="25.00")
        mixed.pop(101)
        mixed.append(_bill(timestamp="04/05/2026 15:00:00",amount="0.00"))
        mixed.append(_bill(day="01/01/2027",timestamp="01/01/2027 10:00:00",amount="12.00"))
        mixed.append(_bill(day="06/05/2026",timestamp="06/05/2026 10:00:00",amount="not-an-amount"))
        _,changed=self._run(mixed)
        self.assertEqual(changed.status,"review_required")
        self.assertGreater(changed.pending_review,0)
        self.assertEqual(changed.inserted,0)
        count,amount=self.session.execute(text("select count(*),sum(bill_amount_inr) from stylora.transactions where is_active")).one()
        self.assertEqual(count,20_000)
        self.assertEqual(amount,Decimal("400000.00"))
        self.assertEqual(self.session.execute(text("select count(*) from stylora.data_quality_issues where sync_run_id=:id"),{"id":changed.sync_run_id}).scalar_one(),3)
        self.assertEqual(self.session.execute(text("select count(*) from stylora.rejected_rows where sync_run_id=:id"),{"id":changed.sync_run_id}).scalar_one(),1)
        observed,applied=self.session.execute(text("select latest_observed_sync_run_id,latest_applied_sync_run_id from stylora.branches where branch_id='PKPLY'")).one()
        self.assertEqual(observed,changed.sync_run_id)
        self.assertEqual(applied,unchanged.sync_run_id)

    def test_identical_snapshot_is_idempotent_and_reordering_preserves_totals(self):
        rows=[_bill(),_bill(timestamp="03/05/2026 10:00:00")]
        _,first=self._run(rows)
        self.assertEqual(first.inserted,2)
        _,second=self._run(list(reversed(rows)))
        count,amount=self.session.execute(text("select count(*),sum(bill_amount_inr) from stylora.transactions where is_active")).one()
        self.assertEqual(second.inserted,0)
        self.assertEqual(second.unchanged,2)
        self.assertEqual((count,amount),(2,Decimal("40.00")))

    def test_new_bill_is_inserted_but_correction_is_quarantined_for_review(self):
        old=_bill()
        self._run([old])
        added=_bill(day="04/05/2026",timestamp="04/05/2026 11:00:00",amount="11.10")
        _,new_result=self._run([old,added])
        self.assertEqual(new_result.inserted,1)
        changed=_bill(amount="25.00",services="Synthetic A, Synthetic B",staff="Synthetic Staff Revised")
        _,correction=self._run([changed,added])
        self.assertEqual(correction.status,"review_required")
        self.assertEqual(correction.inserted,0)
        count,amount=self.session.execute(text("select count(*),sum(bill_amount_inr) from stylora.transactions where is_active")).one()
        self.assertEqual((count,amount),(2,Decimal("31.10")))
        self.assertEqual(correction.pending_review,1)

    def test_source_removal_creates_review_candidate_without_deactivation(self):
        self._run([_bill(),_bill(day="04/05/2026",timestamp="04/05/2026 11:00:00")])
        _,result=self._run([_bill()])
        self.assertEqual(result.status,"review_required")
        self.assertEqual(result.inserted,0)
        self.assertEqual(self.session.execute(text("select count(*) from stylora.transactions where is_active")).scalar_one(),2)
        self.assertEqual(self.session.execute(text("select count(*) from stylora.sync_review_candidates where status='pending'")).scalar_one(),1)

    def test_approved_correction_appends_typed_revision_and_is_idempotent(self):
        self._run([_bill()])
        changed=_bill(amount="25.00",services="Synthetic A, Synthetic B",staff="Synthetic Staff Revised")
        snapshot,result=self._run([changed])
        self.assertEqual(result.status,"review_required")
        candidate_id=self.session.execute(text("select candidate_id from stylora.sync_review_candidates where status='pending'")).scalar_one()
        message=resolve_candidate(self.session,candidate_id,decision="approve",reviewer="synthetic_reviewer",snapshot=snapshot)
        self.assertIn("approved",message)
        self.assertEqual(self.session.execute(text("select count(*) from stylora.transactions where is_active")).scalar_one(),1)
        self.assertEqual(self.session.execute(text("select bill_amount_inr from stylora.transactions where is_active")).scalar_one(),Decimal("25.00"))
        self.assertEqual(self.session.execute(text("select count(*) from stylora.transaction_revisions")).scalar_one(),1)
        self.assertEqual(self.session.execute(text("select old_bill_amount_inr from stylora.transaction_revisions")).scalar_one(),Decimal("20.00"))
        self.assertEqual(self.session.execute(text("select old_service_labels from stylora.transaction_revisions")).scalar_one(),["Synthetic A"])
        self.assertEqual(self.session.execute(text("select new_staff_source from stylora.transaction_revisions")).scalar_one(),"Synthetic Staff Revised")
        repeated=resolve_candidate(self.session,candidate_id,decision="approve",reviewer="synthetic_reviewer",snapshot=snapshot)
        self.assertIn("already approved",repeated)
        self.assertEqual(self.session.execute(text("select count(*) from stylora.transaction_revisions")).scalar_one(),1)

    def test_stale_candidate_cannot_be_resolved_after_observed_snapshot_changes(self):
        self._run([_bill()])
        changed=_bill(amount="25.00")
        latest,_=self._run([changed])
        candidate_id=self.session.execute(text("select candidate_id from stylora.sync_review_candidates where status='pending'")).scalar_one()
        stale=prepare_snapshot([_header(),_bill()],_settings(),as_of_date=date(2026,12,1))
        from stylora_iq.review import StaleReviewCandidate
        with self.assertRaises(StaleReviewCandidate):
            resolve_candidate(self.session,candidate_id,decision="approve",reviewer="synthetic_reviewer",snapshot=stale)
        self.assertEqual(self.session.execute(text("select status from stylora.sync_review_candidates where candidate_id=:id"),{"id":candidate_id}).scalar_one(),"pending")

    def test_rejected_removal_is_remembered_and_not_reopened(self):
        first=_bill()
        second=_bill(day="04/05/2026",timestamp="04/05/2026 11:00:00")
        self._run([first,second])
        snapshot,result=self._run([first])
        candidate_id=self.session.execute(text("select candidate_id from stylora.sync_review_candidates where status='pending'")).scalar_one()
        resolve_candidate(self.session,candidate_id,decision="reject",reviewer="synthetic_reviewer",snapshot=snapshot)
        _,repeated=self._run([first])
        self.assertEqual(repeated.status,"no_change")
        self.assertEqual(repeated.pending_review,0)
        self.assertEqual(self.session.execute(text("select count(*) from stylora.transactions where is_active")).scalar_one(),2)
        self.assertEqual(self.session.execute(text("select count(*) from stylora.sync_review_candidates where status='pending'")).scalar_one(),0)

    def test_abandoned_started_runs_are_recovered_after_restart(self):
        old=SyncRun(branch_id="PKPLY",status="started",started_at=datetime.now(timezone.utc)-timedelta(minutes=11))
        self.session.add(old); self.session.flush()
        recovered=recover_interrupted_runs(self.session)
        self.assertEqual(recovered,1)
        self.session.refresh(old)
        self.assertEqual(old.status,"failed")
        self.assertEqual(old.error_code,"interrupted_run_recovered")

    def test_branch_lock_prevents_overlapping_run(self):
        key=int.from_bytes(hashlib.sha256(b"stylora:PKPLY").digest()[:8],"big",signed=True)
        first=self.engine.connect(); second=self.engine.connect()
        try:
            self.assertTrue(first.execute(text("select pg_try_advisory_lock(:key)"),{"key":key}).scalar_one())
            first.commit()
            self.assertFalse(second.execute(text("select pg_try_advisory_lock(:key)"),{"key":key}).scalar_one())
            second.commit()
        finally:
            first.execute(text("select pg_advisory_unlock(:key)"),{"key":key}); first.commit()
            first.close(); second.close()

    def test_database_transaction_rollback_preserves_prior_state(self):
        snapshot=prepare_snapshot([_header(),_bill()],_settings(),as_of_date=date(2026,12,1))
        try:
            with self.session.begin_nested():
                run=SyncRun(branch_id="PKPLY",status="started"); self.session.add(run); self.session.flush()
                reconcile_snapshot_in_transaction(self.session,snapshot,run=run,settings=_settings())
                raise RuntimeError("synthetic failure injection")
        except RuntimeError as exc:
            self.assertEqual(str(exc),"synthetic failure injection")
        self.assertEqual(self.session.execute(text("select count(*) from stylora.transactions where is_active")).scalar_one(),0)
        observed,applied=self.session.execute(text("select latest_observed_sync_run_id,latest_applied_sync_run_id from stylora.branches where branch_id='PKPLY'")).one()
        self.assertIsNone(observed)
        self.assertIsNone(applied)

    def test_future_bill_is_reevaluated_when_business_date_advances(self):
        settings=_settings()
        future=prepare_snapshot([_header(),_bill(day="01/01/2027")],settings,as_of_date=date(2026,12,31))
        run=SyncRun(branch_id="PKPLY",status="started"); self.session.add(run); self.session.flush()
        reconcile_snapshot_in_transaction(self.session,future,run=run,settings=settings)
        self.assertEqual(self.session.execute(text("select count(*) from stylora.transactions where is_active")).scalar_one(),0)
        eligible=prepare_snapshot([_header(),_bill(day="01/01/2027")],settings,as_of_date=date(2027,1,1))
        run2=SyncRun(branch_id="PKPLY",status="started"); self.session.add(run2); self.session.flush()
        outcome=reconcile_snapshot_in_transaction(self.session,eligible,run=run2,settings=settings)
        self.assertEqual(outcome.inserted,1)

    def test_suspiciously_incomplete_snapshot_keeps_prior_business_state(self):
        self._run([_bill()])
        _,result=self._run([_bill(day="not-a-date")])
        self.assertEqual(result.status,"review_required")
        self.assertEqual(result.inserted,0)
        self.assertEqual(self.session.execute(text("select count(*) from stylora.transactions where is_active")).scalar_one(),1)


if __name__ == "__main__": unittest.main()
