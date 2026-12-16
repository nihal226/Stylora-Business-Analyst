# STYLORA IQ PostgreSQL design

Status: The approved 16-table schema and additive synchronization migrations are installed in `stylora_iq` and `stylora_iq_test` through revision `d38f8db4f7f4`. Alembic reports no schema differences in either database. Two live no-change runs verified idempotence against the initial PKPLY snapshot. The runtime role remains least privilege. The current test inventory is 74 tests; the full isolated `stylora_iq_test` run completed with 74 passed, 0 failed and 0 skipped in 25.477 seconds. The historical Phase 2 report records 64 tests passed, including isolated PostgreSQL and scheduler checks plus a 20,000-row sync regression. Phase 3B introduced no migration or permission change. Use PostgreSQL, SQLAlchemy 2.x, Alembic, uv, `NUMERIC(12,2)`, and Python `Decimal`.

## Relationships

```mermaid
erDiagram
  branches ||--o{ customers : scopes
  branches ||--o{ staff : employs
  branches ||--o{ transactions : owns
  customers ||--o{ transactions : identifies
  staff ||--o{ transactions : serves
  staff ||--o{ staff_aliases : maps
  services ||--o{ service_aliases : maps
  transactions ||--o{ transaction_services : lists
  services ||--o{ transaction_services : classifies
  transactions ||--o{ transaction_revisions : revises
  sync_runs ||--o{ sync_review_candidates : raises
  sync_runs ||--o{ data_quality_issues : records
  sync_runs ||--o{ rejected_rows : records
  sync_runs ||--o{ audit_logs : records
```

One transaction is one source row and one bill. `transaction_services` has no amount column. Active analytics read the current `transactions` row once; revisions are audit history and never counted as additional revenue.

## Sixteen logical tables

| Table | Keys and relationships | Constraints and indexes | Purpose |
| --- | --- | --- | --- |
| `branches` | `branch_id` text PK | Unique branch code; nonempty code; timezone/currency; latest observed/applied sync run references use same-branch composite FKs | Branch registry; only PKPLY is seeded. Snapshot pointers distinguish last observation from last applied business state without another table. |
| `customers` | Composite PK `(branch_id, customer_id)`; branch FK | Full HMAC-SHA256 pseudonym; branch index; no name/mobile columns | Optional, branch-scoped customer identity. HMAC secret changes require an identity migration. No cross-branch linkage. |
| `staff` | Composite PK `(branch_id, staff_id)`; branch FK | Unique normalized ID within branch; branch index | Branch-scoped staff identity. Historical appearance does not imply active employment. |
| `staff_aliases` | Composite PK `(branch_id, normalized_alias)`; composite FK `(branch_id, staff_id)` | Source label, normalized alias, approval metadata; branch/alias lookup | Approved branch-local staff-label mapping. |
| `services` | UUID PK; global canonical name UNIQUE | `branch_id` is intentionally absent; canonical name is non-NULL | Approved global service catalogue. No values are seeded without approval. |
| `service_aliases` | UUID PK; branch FK; FK to global `services` | Unique `(branch_id, normalized_alias)`; preserve source label; approval metadata | Branch-specific alias mapping to a global canonical service. |
| `payment_modes` | UUID PK; canonical label UNIQUE | Global/non-NULL catalogue | Approved payment categories; unknown source values remain unmapped. |
| `salon_sections` | UUID PK; canonical label UNIQUE | Global/non-NULL catalogue | Standard section catalogue; no inference from gender, staff, or other fields. |
| `transactions` | UUID PK; unique `(branch_id, transaction_id)`; branch FK; nullable composite FKs to `(branch_id, customer_id)` and `(branch_id, staff_id)`; payment/section FKs to global catalogues; composite FK `(branch_id, sync_run_id)` | `transaction_date NOT NULL`; amount `NUMERIC(12,2) CHECK >= 0`; timestamp `TIMESTAMPTZ`; `source_fingerprint`, `fingerprint_version`, positive `occurrence_id`; diagnostic source row only; indexes by branch/date, branch/customer/date, branch/staff/date, sync run | Current bill state. Optional pseudonymous customer, original `staff_source`, source payment/section labels, mapped IDs, active status; no raw customer name/mobile and no unapproved product analytics. `staff_source` is required to preserve the source staff label independently from the derived staff identifier. |
| `transaction_services` | Composite PK `(transaction_id, ordinal)`; composite FK `(branch_id, transaction_id)` to transactions; nullable FK `service_id` to global services | Ordinal > 0; index by service and transaction | Ordered source service labels and optional canonical mapping. No bill amount. |
| `transaction_revisions` | UUID PK; composite FK `(branch_id, transaction_id)` | Unique `(transaction_id, revision_number)`; index transaction/time | Append-only approved history with typed old/new date, timestamp, amount, pseudonymous customer ID, staff identifier/label, gender, payment/section source and mapped ID, service label lists and safe changed-field codes. It never stores customer names or mobile numbers. |
| `sync_runs` | UUID PK; unique `(branch_id, sync_run_id)` composite target; branch FK | Status check `started/succeeded/failed/no_change/review_required`; nonnegative scanned/accepted/applied/inserted/unchanged/corrected/pending/rejected/quarantined/retry counters; indexes by branch/start and branch/status; no uniqueness on snapshot digest | One operational record per attempt, including safe digest/version, metrics, timing, status, sanitized failure class. |
| `sync_review_candidates` | UUID PK; composite FK `(branch_id, sync_run_id)`; nullable composite FK `(branch_id, transaction_id)` | Type check correction/removal/possible_duplicate; state check pending/approved/rejected; indexes branch/state/time and transaction/state | Durable review queue. Ambiguous changed rows are not inserted as new active bills while a prior match remains active. |
| `data_quality_issues` | UUID PK; composite FKs to same-branch run and optional transaction | Severity/code checks; indexes run/severity/code and transaction/code | Sanitized typed issue codes and safe metadata, never raw cells or PII. |
| `rejected_rows` | UUID PK; branch FK and composite FK to same-branch run | Reason code; optional safe fingerprint; row number diagnostic only; index run/reason | Reviewable metadata for invalid financial rows without retaining raw row contents. |
| `audit_logs` | UUID PK; branch FK and composite FK to same-branch run; optional entity ID | Append-only grants; indexes entity/time and run | Safe actor/action/reason/changed-field metadata. Never credentials, tokens, customer names/mobiles, or raw rows. |

## Branch isolation and catalogue scope

Customer and staff records use composite keys, and every transaction FK to them includes `branch_id`. Sync records, revisions, issues, rejects, and review candidates use same-branch composite FKs. This prevents a PKPLY transaction from referencing another branch's customer or staff.

Canonical `services`, `payment_modes`, and `salon_sections` are deliberately global tables: they have no nullable `branch_id`, and each non-NULL canonical label has a normal unique constraint. `service_aliases` remain branch-scoped. Thus PostgreSQL's default rule allowing multiple NULLs in a composite unique constraint cannot create duplicate global canonical entries. Branch-specific canonical catalogues are outside this design; if needed later, use explicit scope and partial unique indexes for global (`branch_id IS NULL`) and branch-specific rows instead of relying on default NULL uniqueness.

## Fingerprints and snapshot state

Fingerprint identity is versioned and excludes customer name, mobile, HMAC customer ID, and `CUSTOMER_ID_SECRET`. Canonical input includes branch, transaction date, timestamp, amount, source staff/service/payment/section labels, and other approved non-sensitive classification fields. Exact-identical rows retain multiplicity using `occurrence_id`; this does not claim identity for indistinguishable duplicate bills. `branches.latest_observed_sync_run_id` and `latest_applied_sync_run_id` are separate same-branch references. `sync_runs` has no global digest uniqueness, so every attempt is retained.

## Runtime and migration identities

The PostgreSQL database owner (`stylora_iq_owner`) remains a NOLOGIN role. `stylora_iq_migrator` is a separate LOGIN role with no SUPERUSER/CREATEDB/CREATEROLE and no database ownership. It owns only schema `stylora` in each database and receives CONNECT; migrations run only as this role. `stylora_iq_app` remains separate and never receives database/schema ownership, schema CREATE, or administrator privileges. Alembic requires an explicit `ALEMBIC_DATABASE_NAME`; it never falls back to the runtime database name, preventing an accidental target migration.

Runtime grants are explicit: app can SELECT on branches and UPDATE only its latest-observed/latest-applied run pointer columns; SELECT on approved catalogues; SELECT/INSERT on customers and staff identities; SELECT/INSERT/UPDATE on transactions; SELECT/INSERT/UPDATE/DELETE on transaction_services; SELECT/INSERT/UPDATE on sync_runs and review candidates; SELECT/INSERT on issues and rejected rows; and SELECT/INSERT only on transaction_revisions and audit_logs. Audit and revision rows are append-only for the app. No table DELETE is granted except replaceable transaction-service links. New table privileges are not automatic: migrations must grant them explicitly and tests verify them.

### Migration identity manual setup

Before any migration is applied, an administrator will create `stylora_iq_migrator` as a LOGIN with `NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT`, set its password interactively, grant CONNECT on `stylora_iq` and the separate `stylora_iq_test`, and create schema `stylora AUTHORIZATION stylora_iq_migrator` in each database. The migration identity owns no database and receives no privileges on `public`. Its password is stored separately as `MIGRATION_DATABASE_PASSWORD` in ignored `.env`. The `stylora_iq_app` role receives no migration privileges. Migration tests run against `stylora_iq_test` first; applying to `stylora_iq` is a separate step after test success and review.

## Financial and privacy rules

- Raw customer names and mobile numbers are not database columns. `customer_id` is optional; missing identity never rejects a valid bill.
- `bill_amount_inr` occurs only on `transactions`. Never sum after joining one-to-many tables. Do not infer service prices from a combined bill.
- Use `NUMERIC(12,2)`/`Decimal`; zero bills remain and get review flags; future rows stay quarantined.
- Source row number is a snapshot-only locator, never a transaction identifier.
- Additive revision `f1ef0478bc88` adds nullable `transactions.staff_source` and explicit sync-run counters needed for label preservation and operations monitoring. It adds no table or privilege and is tested on the isolated database before production application.
- Additive revision `d38f8db4f7f4` adds typed before/after source values to `transaction_revisions`; it adds no table or privilege and is tested on the isolated database before production application.
- No branch beyond PKPLY or staff/service/product catalogue entries are seeded. At the Phase 2B milestone no live transactions or synchronization engine existed; current Phase 2C–2F implementation and live-import acceptance state are tracked in `PROJECT_STATUS.md`.
