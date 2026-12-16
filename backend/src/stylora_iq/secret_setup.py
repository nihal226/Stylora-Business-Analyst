"""Generate CUSTOMER_ID_SECRET locally without displaying its value."""

from __future__ import annotations

import argparse
import secrets
from pathlib import Path

from dotenv import dotenv_values, set_key


def configure_secret(env_path: Path) -> bool:
    """Write a new secret only when the selected local .env has no value."""
    env_path = env_path.expanduser().resolve()
    existing = dotenv_values(env_path).get("CUSTOMER_ID_SECRET") if env_path.exists() else None
    if existing:
        return False
    env_path.parent.mkdir(parents=True, exist_ok=True)
    set_key(str(env_path), "CUSTOMER_ID_SECRET", secrets.token_urlsafe(48), quote_mode="always")
    return True


def main() -> int:
    parser = argparse.ArgumentParser(description="Configure a local customer-ID HMAC secret")
    parser.add_argument("--env-file", type=Path, default=Path(".env"))
    args = parser.parse_args()
    created = configure_secret(args.env_file)
    if created:
        print(f"A new CUSTOMER_ID_SECRET was written to {args.env_file}. Its value was not displayed.")
        print("Keep this file private and backed up securely; changing the secret changes all pseudonymous customer IDs.")
    else:
        print(f"CUSTOMER_ID_SECRET is already configured in {args.env_file}; it was left unchanged.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
