"""Alembic environment with explicit target DB and separate migration credentials."""

from __future__ import annotations

import os
from logging.config import fileConfig

from alembic import context
from dotenv import load_dotenv
from sqlalchemy import text

from stylora_iq.db.base import Base
from stylora_iq.db.connection import create_migration_engine
import stylora_iq.db.models  # noqa: F401 - register all 16 tables in metadata


config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name, disable_existing_loggers=False)
load_dotenv()

target_metadata = Base.metadata
SCHEMA = "stylora"


def _target_database() -> str:
    target = os.getenv("ALEMBIC_DATABASE_NAME", "")
    if target not in {"stylora_iq_test", "stylora_iq"}:
        raise RuntimeError("Set ALEMBIC_DATABASE_NAME to an explicitly approved local STYLORA database.")
    if target == "stylora_iq" and os.getenv("ALLOW_STYLORA_IQ_MIGRATION") != "1":
        raise RuntimeError("Production-schema migrations require ALLOW_STYLORA_IQ_MIGRATION=1 after test migration review.")
    return target


def include_name(name: str | None, type_: str, parent_names: dict[str, str]) -> bool:
    if type_ == "schema":
        return name == SCHEMA
    return True


def run_migrations_offline() -> None:
    raise RuntimeError("Offline Alembic operation is disabled; use the separately configured migration identity.")


def run_migrations_online() -> None:
    target = _target_database()
    connectable = create_migration_engine(database_name=target)
    with connectable.connect() as connection:
        schema_exists = connection.execute(
            text("SELECT 1 FROM information_schema.schemata WHERE schema_name = :schema"),
            {"schema": SCHEMA},
        ).scalar_one_or_none()
        if schema_exists is None:
            raise RuntimeError("The migration-owned stylora schema is missing; administrator setup is required.")
        # End the implicit read transaction from the schema guard. Otherwise Alembic
        # treats it as externally managed and rolls back its DDL when the connection closes.
        connection.commit()
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            include_schemas=True,
            include_name=include_name,
            compare_type=True,
            version_table_schema=SCHEMA,
            transaction_per_migration=True,
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
