# Local operations guide

All commands below run from the project root in PowerShell. They print aggregate or operational metadata only. Never paste credentials, authorization codes, tokens, customer data, or raw rows into chat or logs. The sheet is accessed read-only.

## Environment

Keep `.env` ignored by Git. Required local values include `GOOGLE_OAUTH_CLIENT_SECRETS_FILE` (path outside the repository), `GOOGLE_OAUTH_TOKEN_KEY=pkply-google-sheets`, `CUSTOMER_ID_SECRET`, `DATABASE_HOST=127.0.0.1`, `DATABASE_PORT=5432`, `DATABASE_NAME=stylora_iq`, `DATABASE_USER=stylora_iq_app`, and `DATABASE_PASSWORD`. The client JSON and OAuth refresh token remain local; the refresh token is held in Windows Credential Manager. Do not add secrets to `.env.example`.

If the current execution context cannot access the Windows token, use the same VS Code PowerShell/user profile where browser OAuth was completed. Set the source path for the local package:

```powershell
$env:PYTHONPATH = "backend/src"
```

This does not display or export credentials.

## Commands

Run the commands using the existing local virtual environment. `uv run` is also supported after dependencies are installed and locked.

The initial PKPLY snapshot has already been persisted. Do not run `initial` again; it is intended only for an empty branch. Use `once` for future one-time synchronization.

```powershell
# Read-only source preview and Decimal reconciliation; no database writes
.\.venv\Scripts\python.exe -m stylora_iq.sync_cli preview

# Initial live snapshot: re-fetches, previews, verifies empty PKPLY state,
# then commits atomically only after source/database reconciliation succeeds
.\.venv\Scripts\python.exe -m stylora_iq.sync_cli initial

# One later full-snapshot sync
.\.venv\Scripts\python.exe -m stylora_iq.sync_cli once

# Status and sanitized metrics
.\.venv\Scripts\python.exe -m stylora_iq.sync_cli status

# Pending review candidates (sanitized IDs, category and reason only)
.\.venv\Scripts\python.exe -m stylora_iq.sync_cli review list

# Resolve only after an authorized human decision; copy candidate UUID from list
.\.venv\Scripts\python.exe -m stylora_iq.sync_cli review resolve <CANDIDATE_UUID> --decision approve --reviewer <LOCAL_REVIEWER>
.\.venv\Scripts\python.exe -m stylora_iq.sync_cli review resolve <CANDIDATE_UUID> --decision reject --reviewer <LOCAL_REVIEWER>

# Capture one source snapshot once, then apply the same captured snapshot twice
.\.venv\Scripts\python.exe -m stylora_iq.sync_cli verify-idempotence

# Continuous sync is opt-in, foreground only; Ctrl+C requests graceful shutdown
.\.venv\Scripts\python.exe -m stylora_iq.sync_cli daemon

# Synthetic unit and PostgreSQL tests: destructive/failure tests target only stylora_iq_test
$env:STYLORA_RUN_DB_TESTS = "1"
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Continuous scheduling is disabled unless `daemon` is explicitly started. The default interval is 300 seconds (`SYNC_INTERVAL_SECONDS`); minimum is 30 seconds. `SYNC_MAX_RETRIES` defaults to 4 and is bounded to 0–8. `SYNC_MAX_REDUCTION_FRACTION` defaults to 0.30. Stop the foreground scheduler with Ctrl+C; no Windows background service is installed.

## Initial import gate and recovery

`initial` only runs while there are no PKPLY transactions or sync runs. It validates the source snapshot and prints sanitized totals before the transaction begins. It then verifies the totals again inside the same transaction that inserts bills and diagnostic records. Any mismatch rolls the transaction back. If the run fails, inspect `status`; do not manually clear rows or rerun migrations. The initial command will refuse to repeat if a partial or completed attempt exists.

After initial import, run `status`, then `verify-idempotence`. The idempotence command uses one exact Sheets API snapshot for both sync applications; it expects zero insertions on the second application and identical active bill count/revenue. If the source has ambiguous corrections/removals, it leaves review candidates and does not silently change the prior applied financial state. Resolve them with the review commands after business review.

`status` separates the latest observed source snapshot, the applied business checkpoint, and the latest attempt. A failed attempt can have zero counters while the checkpoint still refers to the prior successful snapshot. For new failures, diagnostics show only a controlled stage name, Python exception class, and safe category in the form `stage:class:error_code`; exception messages, SQL text/parameters and source values are never included. Earlier attempts that recorded only `sync_operation_failed` cannot be retrospectively diagnosed from PostgreSQL.

## OAuth and unattended limits

Only the `spreadsheets.readonly` scope is requested. An External OAuth app left in Testing can issue refresh tokens that expire after seven days for these scopes. On expiry, run an interactive local command (`preview` or `once`) in the signed-in user's session to reauthorize. The daemon uses noninteractive OAuth and exits with a sanitized reauthorization-required category rather than repeatedly opening browser windows. Do not enable billing or weaken organization policy to avoid this limitation. An Internal Workspace app may follow different organization controls; consult the administrator.

## Performance baseline

Two authenticated no-change runs each processed 50,702 source rows and 19,998 eligible bills in 18.93 seconds and 16.27 seconds, with zero retries. Each run uses one Google Sheets `values.get` request. Their average was 17.60 seconds, so the default 300-second interval leaves about 282 seconds between runs; retain 300 seconds for the PKPLY pilot.

A synthetic parser benchmark built and parsed 50,702 representative rows and measured 36.22 MiB peak Python allocation. A separate synthetic PostgreSQL no-change reconciliation processed 20,000 rows in 26.46 seconds with a 140.79 MiB peak under `tracemalloc`; it used zero API calls and rolled back its test transaction. These synthetic, instrumented timings are separate from the user's uninstrumented live durations. Continuous scheduling remains disabled unless explicitly started and approved.
