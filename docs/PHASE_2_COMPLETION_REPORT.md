# STYLORA IQ Phase 2 Completion Report

Date: 2026-12-14  
Status: **Phase 2C–2F complete and verified for local PKPLY pilot. Awaiting final user review.**

## Completed deliverables

- Deterministic read-only Sheets ingestion and initial PostgreSQL persistence for PKPLY Income, with Asia/Kolkata business dates, Decimal reconciliation, HMAC customer pseudonyms, quarantine/rejection handling and no raw customer names/mobile values in the database.
- Full-snapshot synchronizer using versioned non-sensitive fingerprints and multiplicity. New rows insert once; ambiguous corrections/removals remain review candidates; approved corrections create revisions; source row numbers are not permanent identities.
- Atomic persistence, per-branch advisory locks, separate observed/applied checkpoints, interruption recovery, bounded transient retries, sanitized diagnostics, and run-scoped quality/rejection history.
- Manual one-time/preview/status/review CLI and opt-in foreground scheduler. Continuous production scheduling remains disabled; no Windows service was installed.
- SQLAlchemy models for the approved 16-table architecture and migrations through `d38f8db4f7f4`. No schema changes were required for the diagnostic bulk-insert correction.
- Operations, setup, status, schema, synchronization, EDA and this completion report updated.

## Production database reconciliation

Read-only verification through `stylora_iq_app` confirms:

- Active transactions: **19,998**
- Recorded revenue: **INR 6,994,415.00**
- Distinct pseudonymous customer identities: **7,907**
- Transaction-service links: **22,420**
- No active duplicate fingerprint/version/occurrence keys; no duplicate service-link keys; all customer branch keys unique
- Five exact non-sensitive fingerprint groups (13 source occurrences, 8 excess occurrences) remain preserved as possible identical legitimate bills. No merging/deletion was performed.
- The latest observed and applied checkpoints both equal `ef39e785-d4d1-4d76-9082-aab86337aaf0`.

Monthly, payment and section bill/revenue totals all reconcile to the same overall count and Decimal revenue:

| Payment grouping | Bills | Revenue |
| --- | ---: | ---: |
| Cash | 6,359 | INR 1,840,394.00 |
| GPay | 13,210 | INR 4,897,121.00 |
| Unmapped | 429 | INR 256,900.00 |

| Section grouping | Bills | Revenue |
| --- | ---: | ---: |
| Gents | 10,840 | INR 2,759,454.00 |
| Women's | 4,277 | INR 2,564,224.00 |
| Unmapped | 1 | INR 3,300.00 |
| Missing | 4,880 | INR 1,667,437.00 |

Detailed monthly totals and current data-quality observations are in `DATA_QUALITY_REPORT.md`.

## Live synchronization and idempotence

| Run | Status | Source rows | Accepted | Inserted | Unchanged | Pending | Rejected | Quarantined | Retries | Duration |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `c92ce094-4c2b-4501-8bdf-748a8ee493c7` | no_change | 50,702 | 19,998 | 0 | 19,998 | 0 | 54 | 14 | 0 | 18.93 s |
| `ef39e785-d4d1-4d76-9082-aab86337aaf0` | no_change | 50,702 | 19,998 | 0 | 19,998 | 0 | 54 | 14 | 0 | 16.27 s |

The user reported both runs succeeded; the local DB independently verifies both statuses/counters and that the second run advanced both checkpoints. Active bill count and INR 6,994,415.00 revenue remained unchanged.

The identical snapshot fetched once per run requires one Sheets `values.get` call; both runs reported zero retries. Average duration was **17.60 seconds**. The default 300-second interval is appropriate for this pilot based on these observations.

Diagnostic records intentionally attach to each `sync_run_id`. The initial import and both successful no-change runs each recorded 6,493 data-quality issue rows and 54 rejected-row records. Production therefore has 19,479 issue rows and 162 rejection records across those three successful observations. This is expected historical tracking, not a unique-current-issue or bill count.

## Engineering verification

- **64 automated tests passed**, including PostgreSQL integration tests against `stylora_iq_test` and scheduler integration with that database. Test setup confirms the database name and test transactions roll back.
- A 20,000-transaction regression reproduced the SQLAlchemy `CompileError` before the fix, then passed for unchanged and mixed correction/removal/addition snapshots with quality, quarantine and rejection rows. It checks financial totals, pending review, checkpoint preservation and diagnostic inserts.
- Scheduler tests cover 300-second default/configurability, clean shutdown, bounded exponential retry, OAuth expiry stopping without browser loops, and concurrency protection. Failure rollback tests confirm applied state/checkpoints remain intact.
- App-role `dbcheck` passed: PostgreSQL 19.0 at loopback; no TEMP, SUPERUSER, CREATEDB, CREATEROLE, database ownership, owner-role membership or public-schema CREATE. Append-only audit/revision permissions passed integration checks.
- Alembic `check` reported no upgrade operations on both `stylora_iq_test` and `stylora_iq`. `uv lock --check --offline` passed.
- `.env` is ignored by Git. Secret-pattern scan found no private-key PEM, access-token or refresh-token patterns in source/tests/docs. No machine-specific user/workspace paths were found in Python source or Alembic files. No commit or production write was made during final verification.
- Continuous production sync remains off.

## Performance and limitations

- Synthetic performance checks: parsing 50,702 representative rows used **36.22 MiB** peak Python allocation. A PostgreSQL no-change reconciliation of 20,000 synthetic rows took **26.46 seconds** and peaked at **140.79 MiB** under `tracemalloc`; it made zero API calls and rolled back its `stylora_iq_test` transaction. This is an instrumented synthetic benchmark, separate from the user's 16.27–18.93 second live timings; live run memory figures were not provided.
- The sheet has no immutable transaction ID. Exact identical source rows are tracked by fingerprint occurrence and may represent legitimate bills.
- Month-column values are not persisted, so current Month-to-Date consistency cannot be rechecked from PostgreSQL. Other report limitations are documented in `DATA_QUALITY_REPORT.md`.
- OAuth External apps left in Testing have a seven-day refresh-token limitation. Reauthorization may require an attended local action. No billing or organization-policy changes were made.
- No approved service/product catalogue exists. Product analytics remain excluded; unmapped payment and section values stay reviewable.

## Remaining deployment considerations and Phase 3 prerequisites

- Keep this pilot local and loopback-only. Production continuous scheduling, service installation, Docker, external deployment and new branches remain disabled.
- Choose an organization-approved OAuth approach before unattended sync is considered; do not weaken security policy to avoid token expiry.
- Refresh Month-column checks from the authorized source if needed, and review the persistent identical-fingerprint groups without automatically removing them.
- Begin Phase 3 only after the user approves its scope, any required catalogues/definitions are approved, and this report is accepted.
