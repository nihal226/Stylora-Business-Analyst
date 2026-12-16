# STYLORA IQ Setup Guide

## Google Sheets OAuth for local development

The service-account JSON key is not needed. Use a Desktop app OAuth client and sign in as a Google user who already has Viewer access to the pilot spreadsheet. This does not change organization policies or spreadsheet sharing settings.

### Configure the OAuth application

1. Open [Google Cloud Console](https://console.cloud.google.com/) and select the project where the Sheets API is already enabled.
2. Open **Google Auth Platform → Branding** (older console layouts may label this **APIs & Services → OAuth consent screen**). Set an app name such as `STYLORA IQ Local`, select a support email, and provide the required developer contact email.
3. Open **Google Auth Platform → Audience**. If you use a Google Workspace account in the same organization and **Internal** is available, choose it. Otherwise choose **External**, keep the publishing status **Testing**, and add the Google account you will use for this local connection as a test user. Do not publish the app just for development.
4. Open **Google Auth Platform → Data Access** and add only `https://www.googleapis.com/auth/spreadsheets.readonly`. Do not add Drive, Gmail, or write scopes. This is a sensitive scope, and testing may show an unverified-app warning. Do not proceed if an organization administrator blocks the consent.
5. Open **Google Auth Platform → Clients → Create client**. Select **Desktop app**, name it `STYLORA IQ Local`, and create it. Download the JSON client configuration. No redirect URI needs to be registered for this installed desktop flow.

### Store files and configure the project

6. Create `%LOCALAPPDATA%\STYLORA-IQ` on your computer. Move the downloaded client JSON there, for example `%LOCALAPPDATA%\STYLORA-IQ\oauth-client.json`. Keep normal Windows profile permissions on that folder; do not place the file in this repository, sync it, or send it to anyone. It identifies the OAuth client and is not a service-account private key, but keep it local as requested.
7. Copy `.env.example` to `.env` in the project root and set:

   ```ini
   GOOGLE_OAUTH_CLIENT_SECRETS_FILE=C:/Users/<your-Windows-user>/AppData/Local/STYLORA-IQ/oauth-client.json
   GOOGLE_OAUTH_TOKEN_KEY=pkply-google-sheets
   ```

   Keep the other pilot settings as prefilled. `GOOGLE_OAUTH_TOKEN_KEY` is just a label. The OAuth token is stored in **Windows Credential Manager** under that label; the app refuses to use a plaintext fallback token store. There is no token JSON file to copy or commit.

8. Make sure the Google account you will select in the browser can open the STYLORA - PKPLY spreadsheet with **Viewer** access. With user OAuth, access is inherited from that user's account; you do not share the spreadsheet with a service account.
9. Run `uv sync` if dependencies are not installed, then run `uv run stylora-ingest` from the project root. The first run opens the system browser. Select the account with spreadsheet Viewer access and approve the read-only Sheets request. The app listens on a temporary localhost callback, saves its token in Windows Credential Manager, reads `Income!A2:Q`, and prints sanitized row counts only. It never displays customer names, mobile numbers, or raw rows.

If `uv run` is blocked by a local uv cache permission, run ``.\.venv\Scripts\python.exe -m stylora_iq.cli` from the project root.

### Access scope and privacy

The application sends only the read-only Sheets scope. Google describes this scope as allowing the user to see their Google Sheets; it is not restricted by OAuth to only the `Income` tab or this spreadsheet. The app's code requests only the configured pilot spreadsheet, but the user's OAuth grant is broader. Use an account whose accessible Sheets are appropriate for this grant if possible. Google documents `drive.file` as a narrower alternative, but it requires a different file-selection/access flow and is not the scope implemented here.

### Token expiry and continuous synchronization

- Access tokens are short-lived. When permitted, the Google auth library refreshes them automatically using the refresh token stored in Windows Credential Manager.
- If the OAuth app audience is **External** and remains in **Testing**, Google expires the authorization and refresh token after seven days (for scopes beyond basic profile/email). The next interactive run will need browser consent again. This makes an External/Testing OAuth client unsuitable for unattended five-minute synchronization beyond that period.
- Refresh tokens can also stop working if consent is revoked, an administrator blocks the client/scope, or other Google account/session policies apply. The CLI suppresses auth-library diagnostics so they cannot accidentally expose account or request details; reauthorize interactively when asked.
- For an Internal Workspace app, the seven-day Testing expiration rule may not apply in the same way, but admin session controls and revocation can still require reauthorization. Confirm organization policy with its administrator; do not weaken it.
- For reliable unattended automation later, revisit an organization-approved noninteractive identity/auth design or complete Google's applicable OAuth publishing and verification requirements. Do not assume this local desktop token is permanent.

To remove local authorization, delete the `STYLORA IQ Google Sheets OAuth` generic credential for `pkply-google-sheets` in Windows Credential Manager, then revoke STYLORA IQ access under your Google Account's third-party connections if desired.

## Phase 2A: local PostgreSQL setup

### Inspection results (2026-12-14)

- Windows service `postgresql-x64-19` is **Running**, set to **Automatic**, and runs as `NT AUTHORITY\NetworkService`.
- Installed client reports PostgreSQL **19.0** at `C:\Program Files\PostgreSQL\19\bin\psql.exe`.
- Port **5432** accepts local readiness checks; port 5433 does not respond.
- Authenticated Python connectivity confirmed PostgreSQL server version **19.0** on `127.0.0.1:5432`.
- Loopback-only security was confirmed: `pg_hba.conf` uses only loopback rules with SCRAM-SHA-256. `0.0.0.0:5432` is no longer listening.
- Dedicated `stylora_iq_owner` (NOLOGIN) and `stylora_iq_app` (restricted LOGIN) roles and database permissions were verified. App can CONNECT but cannot use TEMP, create roles/databases, own the DB, inherit owner membership, or CREATE in `public`.
- App password is configured in ignored `.env`; its value was not read or displayed.
- The user reports `CUSTOMER_ID_SECRET` is generated and stored in ignored `.env`. This value was not read or displayed.

### Loopback-only configuration (verified)

The service data directory is protected, so I could not inspect its configuration directly. The user configured it on Windows and verified the listener after restarting the service:

`C:\Program Files\PostgreSQL\19\data\postgresql.conf`

The active setting is:

```conf
listen_addresses = 'localhost'
```

The reported `pg_hba.conf` rules use SCRAM-SHA-256 and loopback-only host access. The verified netstat output is `127.0.0.1:5432 LISTENING`; pg_isready returns `accepting connections`.

For future config changes, restart and verify the listener in **Administrator PowerShell**:

```powershell
Restart-Service -Name postgresql-x64-19
netstat.exe -ano -p tcp | findstr ":5432"
& "C:\Program Files\PostgreSQL\19\bin\pg_isready.exe" --host 127.0.0.1 --port 5432
```

The listener should show only loopback addresses such as `127.0.0.1:5432` and possibly `[::1]:5432`, never `0.0.0.0:5432` or a LAN address.

### Phase 2A completion

The database and least-privilege app role are configured. The Python verification command is:

```powershell
.\.venv\Scripts\python.exe -m stylora_iq.dbcheck
```

The verified result is recorded in `docs/PROJECT_STATUS.md`. Do not use `stylora_iq_app` for schema creation or migrations.

## Phase 2B: migration identity and schema setup

### Migration identity design

- `stylora_iq_owner` remains NOLOGIN and owns the database.
- `stylora_iq_migrator` is a separate LOGIN, with `NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT`. It owns only the `stylora` schema; it does not own either database and has no access to `public`.
- `stylora_iq_app` remains the runtime identity with no database/schema ownership or DDL permissions. Runtime table grants are explicit; audit and revision tables are append-only for this role.
- A separate `stylora_iq_test` database is used for migration upgrade/downgrade and synthetic integration tests. Alembic requires an explicit `ALEMBIC_DATABASE_NAME`, so it cannot silently target the runtime database.
- The migration password is stored as `MIGRATION_DATABASE_PASSWORD` in ignored `.env` using hidden input. Never put it in `alembic.ini`, a URL, shell command, or chat.

### Phase 2B completion (2026-12-14; milestone record)

The separately controlled migration setup and initial schema migration are complete. Do not rerun the provisioning SQL below on this existing setup.

- `stylora_iq_migrator` is LOGIN with no SUPERUSER, CREATEDB, CREATEROLE, or inherited role privileges. It owns only the `stylora` schema in `stylora_iq` and `stylora_iq_test`; it does not own either database.
- The migration password is stored in ignored `.env` under `MIGRATION_DATABASE_PASSWORD`; it was neither printed nor read for documentation.
- `stylora_iq_test` has `PUBLIC` CONNECT/TEMP revoked; the app role has explicit CONNECT and no TEMP or schema CREATE.
- Initial revision `f7672a8a6181` passed upgrade → downgrade → upgrade on the isolated test database. It creates the approved 16 logical tables, seeds PKPLY only, and grants explicit runtime privileges.
- All 34 tests passed, including the four PostgreSQL integration tests for branch isolation, Decimal amount preservation, amount constraints, and append-only audit/revision permissions.
- The same revision was then applied to `stylora_iq`. Runtime verification confirmed only PKPLY is seeded, transaction and catalogue tables are empty, the app has no schema CREATE or TEMP, audit/revision are append-only, and only the two approved branch snapshot-pointer columns can be updated.

At that Phase 2B milestone no live transaction rows were written. Phase 2C–2F has since been implemented and verified; the current production pilot contains the reconciled initial PKPLY snapshot and two successful no-change synchronization runs. See `PROJECT_STATUS.md` and `PHASE_2_COMPLETION_REPORT.md` for the current state.

For a future clean local setup, the administrator configuration that was used is summarized here. Passwords must be entered only at local prompts. The migration username is `stylora_iq_migrator`, and the test database is `stylora_iq_test`; keep `.env` ignored. The migration runner must explicitly target the test database first and only target `stylora_iq` after its migration has been reviewed and verified. Never use `stylora_iq_app` for schema migrations.

## Safe operation

- Never print or commit OAuth tokens, client JSON, customer names, mobile numbers, or raw worksheet rows.
- PostgreSQL must listen only on loopback for local development; do not enable public/LAN access.

## Local customer pseudonymization secret

The parser validates mobile numbers whether or not an HMAC secret exists. If configured, it derives a stable `cust_` identifier using HMAC-SHA256 over the normalized valid mobile; it does not retain or log the mobile. Missing customer identity never rejects a bill.

1. From the project root, run `uv run stylora-configure-customer-secret` (or `.venv\Scripts\python.exe -m stylora_iq.secret_setup`). This creates a random 48-byte URL-safe secret in the ignored local `.env` only if no value is already configured. The command never displays the secret and will not overwrite one.
2. Confirm only that the command reported successful local configuration. Do not copy the value into chat, source control, email, or screenshots. `.env` is ignored by Git; keep it in your Windows user profile with normal account-only file permissions.
3. Keep a secure backup in an approved private password manager or encrypted backup. If this secret is lost or changed, the same mobile values produce different customer IDs and existing pseudonymous histories will not join automatically.
4. Ensure `.env` contains the setting name `CUSTOMER_ID_SECRET` (the generator populates it). No other environment variable is needed for customer IDs. Never put the secret in `.env.example`.

The command only prepares local configuration; it does not need Google access. Customer IDs can be generated on the next ingestion run once configured.

## Phase 2C–2F local operation

The initial snapshot, one-time sync, sanitized status, review workflow, continuous foreground scheduler, and test commands are documented in [OPERATIONS_GUIDE.md](OPERATIONS_GUIDE.md). Phase 2C–2F passed the test suite and live two-run idempotence checks. Do not run the `initial` command against the populated pilot database; use `once` for future approved synchronizations. Continuous scheduling remains disabled pending explicit review/approval.

The Google Sheets API remains read-only and the source spreadsheet is unchanged. Do not set up paid Google Cloud products, weaken organization policies, change the worksheet, or share it publicly.
