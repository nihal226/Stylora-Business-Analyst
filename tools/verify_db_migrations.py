"""Run Alembic upgrade/downgrade/upgrade only against stylora_iq_test."""

from __future__ import annotations

import os
import sys

from alembic import command
from alembic.config import Config
from sqlalchemy import inspect, text

from stylora_iq.db.connection import create_migration_engine


TEST_DATABASE = "stylora_iq_test"
EXPECTED_TABLES = {
    "branches", "customers", "staff", "staff_aliases", "services", "service_aliases",
    "payment_modes", "salon_sections", "transactions", "transaction_services",
    "transaction_revisions", "sync_runs", "sync_review_candidates", "data_quality_issues",
    "rejected_rows", "audit_logs",
}


def main() -> int:
    prior_target = os.environ.get("ALEMBIC_DATABASE_NAME")
    os.environ["ALEMBIC_DATABASE_NAME"] = TEST_DATABASE
    try:
        engine = create_migration_engine(database_name=TEST_DATABASE)
        with engine.connect() as connection:
            if connection.execute(text("SELECT current_database()")).scalar_one() != TEST_DATABASE:
                raise RuntimeError("Refusing migration verification outside stylora_iq_test.")
            schema_exists = connection.execute(
                text("SELECT 1 FROM information_schema.schemata WHERE schema_name='stylora'")
            ).scalar_one_or_none()
            if schema_exists is None:
                raise RuntimeError("Test schema is not provisioned.")
        cfg = Config("alembic.ini")
        command.upgrade(cfg, "head")
        command.downgrade(cfg, "base")
        with engine.connect() as connection:
            remaining = set(inspect(connection).get_table_names(schema="stylora")) - {"alembic_version"}
            if remaining:
                raise RuntimeError("Downgrade left schema tables behind.")
        command.upgrade(cfg, "head")
        with engine.connect() as connection:
            tables = set(inspect(connection).get_table_names(schema="stylora")) - {"alembic_version"}
            if tables != EXPECTED_TABLES:
                raise RuntimeError("Upgraded table set does not match the approved 16-table design.")
            branch_rows = connection.execute(text("SELECT branch_id FROM stylora.branches")).scalars().all()
            if branch_rows != ["PKPLY"]:
                raise RuntimeError("Only the approved PKPLY seed row is expected in the test schema.")
        engine.dispose()
        print("Test database migration verification passed: upgrade, downgrade, upgrade; 16 tables; PKPLY seed only.")
        return 0
    except Exception as exc:
        print(f"Test database migration verification failed ({type(exc).__name__}); details were suppressed.", file=sys.stderr)
        return 1
    finally:
        if prior_target is None:
            os.environ.pop("ALEMBIC_DATABASE_NAME", None)
        else:
            os.environ["ALEMBIC_DATABASE_NAME"] = prior_target


if __name__ == "__main__":
    raise SystemExit(main())
