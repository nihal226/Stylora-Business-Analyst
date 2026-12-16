"""Store a local PostgreSQL password in ignored .env without echoing it."""

from __future__ import annotations

import argparse
import getpass
import sys
from pathlib import Path

from dotenv import dotenv_values, set_key


def main() -> int:
    parser = argparse.ArgumentParser(description="Configure a local PostgreSQL password")
    parser.add_argument("--env-file", type=Path, default=Path(".env"))
    parser.add_argument(
        "--key",
        choices=("DATABASE_PASSWORD", "MIGRATION_DATABASE_PASSWORD"),
        default="DATABASE_PASSWORD",
        help="environment variable to configure",
    )
    args = parser.parse_args()
    env_file = args.env_file.expanduser().resolve()
    if not env_file.exists():
        print("Local .env file was not found; copy .env.example first.", file=sys.stderr)
        return 2
    if dotenv_values(env_file).get(args.key):
        print(f"{args.key} is already set and was left unchanged.")
        return 0
    prompt_label = "stylora_iq_migrator" if args.key == "MIGRATION_DATABASE_PASSWORD" else "stylora_iq_app"
    password = getpass.getpass(f"Enter the {prompt_label} password (input hidden): ")
    confirmation = getpass.getpass("Re-enter the password (input hidden): ")
    if not password or password != confirmation:
        print("Password was empty or the entries did not match; .env was not changed.", file=sys.stderr)
        return 2
    set_key(str(env_file), args.key, password, quote_mode="always")
    print(f"{args.key} was stored in the ignored local .env; its value was not displayed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
