"""Sanitized local PostgreSQL connectivity and least-privilege check."""

from __future__ import annotations

import os
import sys

import psycopg
from dotenv import load_dotenv


def main() -> int:
    load_dotenv()
    missing = [
        key
        for key in (
            "DATABASE_HOST", "DATABASE_PORT", "DATABASE_NAME",
            "DATABASE_USER", "DATABASE_PASSWORD",
        )
        if not os.getenv(key)
    ]
    if missing:
        print("Database check not run; missing local settings: " + ", ".join(missing), file=sys.stderr)
        return 2
    if os.getenv("DATABASE_HOST", "").casefold() not in {"127.0.0.1", "localhost", "::1"}:
        print("Database check refused: DATABASE_HOST must be loopback for local development.", file=sys.stderr)
        return 2
    try:
        port = int(os.environ["DATABASE_PORT"])
        with psycopg.connect(
            host=os.environ["DATABASE_HOST"],
            port=port,
            dbname=os.environ["DATABASE_NAME"],
            user=os.environ["DATABASE_USER"],
            password=os.environ["DATABASE_PASSWORD"],
            connect_timeout=5,
            application_name="stylora_iq_phase2a_check",
        ) as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT current_setting('server_version'), inet_server_addr()::text,
                           inet_server_port(), current_user, current_database(),
                           r.rolsuper, r.rolcreatedb, r.rolcreaterole,
                           d.datdba = r.oid,
                           has_database_privilege(current_user, current_database(), 'CONNECT'),
                           has_database_privilege(current_user, current_database(), 'TEMP'),
                           has_schema_privilege(current_user, 'public', 'CREATE'),
                           pg_has_role(current_user, 'stylora_iq_owner', 'MEMBER')
                    FROM pg_roles AS r
                    JOIN pg_database AS d ON d.datname = current_database()
                    WHERE r.rolname = current_user
                    """
                )
                result = cursor.fetchone()
        if result is None:
            raise RuntimeError("Application role metadata was unavailable.")
        (server_version, server_address, server_port, user, database,
         is_superuser, can_create_database, can_create_roles, owns_database,
         can_connect, can_create_temp, can_create_public_schema,
         is_database_owner_member) = result
        expected_user = os.environ["DATABASE_USER"]
        expected_database = os.environ["DATABASE_NAME"]
        if user != expected_user or database != expected_database:
            raise RuntimeError("Connected role or database does not match the configured target.")
        print("PostgreSQL Python connection succeeded.")
        print(f"Server version: {server_version}")
        print(f"Endpoint: {server_address}:{server_port}")
        print(f"Database/user: {database} / {user}")
        print(f"Permissions: CONNECT={bool(can_connect)}, TEMP={bool(can_create_temp)}, SUPERUSER={bool(is_superuser)}, "
              f"CREATEDB={bool(can_create_database)}, CREATEROLE={bool(can_create_roles)}, "
              f"database owner={bool(owns_database)}, owner-role membership={bool(is_database_owner_member)}, "
              f"public-schema CREATE={bool(can_create_public_schema)}")
        least_privilege = (
            bool(can_connect)
            and not can_create_temp
            and not is_superuser
            and not can_create_database
            and not can_create_roles
            and not owns_database
            and not is_database_owner_member
            and not can_create_public_schema
        )
        if not least_privilege:
            print("Application permissions do not match the approved least-privilege setup.", file=sys.stderr)
            return 1
        return 0
    except Exception as exc:
        # Driver exceptions can contain host, role, or connection details. Do not print them.
        print(f"Database check failed ({type(exc).__name__}); connection details were suppressed.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
