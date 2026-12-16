"""Secret-safe SQLAlchemy URL, engine, and session construction."""

from __future__ import annotations

import os
from functools import lru_cache
from contextlib import contextmanager
from typing import Iterator

from dotenv import load_dotenv
from sqlalchemy import Engine, create_engine
from sqlalchemy.engine import URL
from sqlalchemy.orm import Session, sessionmaker


def _database_url(*, migration: bool, database_name: str | None = None) -> URL:
    load_dotenv()
    host = os.getenv("DATABASE_HOST", "127.0.0.1")
    if host.casefold() not in {"127.0.0.1", "localhost", "::1"}:
        raise ValueError("Database host must be loopback for local development.")
    prefix = "MIGRATION_" if migration else ""
    user = os.getenv(f"{prefix}DATABASE_USER", "")
    password = os.getenv(f"{prefix}DATABASE_PASSWORD", "")
    if migration:
        name = database_name or os.getenv("ALEMBIC_DATABASE_NAME", "")
    else:
        name = database_name or os.getenv("DATABASE_NAME", "")
    port_text = os.getenv("DATABASE_PORT", "5432")
    missing = [
        key for key, value in (
            (f"{prefix}DATABASE_USER", user),
            (f"{prefix}DATABASE_PASSWORD", password),
            ("ALEMBIC_DATABASE_NAME" if migration else "DATABASE_NAME", name),
        ) if not value
    ]
    if missing:
        raise ValueError("Missing local database settings: " + ", ".join(missing))
    try:
        port = int(port_text)
    except ValueError as exc:
        raise ValueError("DATABASE_PORT must be an integer.") from exc
    if not 1 <= port <= 65535:
        raise ValueError("DATABASE_PORT must be between 1 and 65535.")
    return URL.create(
        "postgresql+psycopg",
        username=user,
        password=password,
        host=host,
        port=port,
        database=name,
    )


def app_database_url(*, database_name: str | None = None) -> URL:
    """Return an app-role URL; its repr masks the password by default."""
    return _database_url(migration=False, database_name=database_name)


def migration_database_url(*, database_name: str | None = None) -> URL:
    """Return a separately configured migration-role URL."""
    return _database_url(migration=True, database_name=database_name)


@lru_cache(maxsize=4)
def create_app_engine(*, database_name: str | None = None) -> Engine:
    return create_engine(
        app_database_url(database_name=database_name),
        pool_pre_ping=True,
        hide_parameters=True,
        pool_size=5,
        max_overflow=5,
        connect_args={"application_name": "stylora_iq_app"},
    )


@lru_cache(maxsize=4)
def create_migration_engine(*, database_name: str | None = None) -> Engine:
    return create_engine(
        migration_database_url(database_name=database_name),
        pool_pre_ping=True,
        hide_parameters=True,
        pool_size=1,
        max_overflow=0,
        connect_args={"application_name": "stylora_iq_migrations"},
    )


@lru_cache(maxsize=4)
def make_session_factory(*, database_name: str | None = None) -> sessionmaker[Session]:
    return sessionmaker(bind=create_app_engine(database_name=database_name), expire_on_commit=False)


@contextmanager
def session_scope(*, database_name: str | None = None) -> Iterator[Session]:
    """Yield an app session with commit-on-success and rollback-on-error."""
    factory = make_session_factory(database_name=database_name)
    with factory() as session:
        with session.begin():
            yield session
