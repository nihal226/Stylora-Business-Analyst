# Proposed full-snapshot synchronization strategy

Status: Phase 2C–2F engine, CLI and scheduler are implemented and verified. Both authenticated live full-snapshot runs completed `no_change`: 50,702 source rows, 19,998 accepted, zero inserted, 19,998 unchanged, 54 rejected, 14 quarantined, zero retries. They advanced the observed/applied checkpoint to the second run. The run durations were 18.93s and 16.27s. Read-only Sheets access remains mandatory; only the approved PKPLY Income snapshot may be persisted. Production continuous scheduling remains disabled.

## Source identity limitation

The Income worksheet has no immutable transaction ID. Row numbers change under insertions, deletions, or reordering. A changed fingerprint could mean correction, new visit, or duplicate submission; an absent fingerprint could mean deletion or incomplete source capture. No algorithm can perfectly resolve these cases from current columns. Do not use row numbers as identities, automatically merge duplicates, or automatically apply ambiguous changes. An immutable source UUID is the preferred future remedy, but adding a sheet column requires separate approval.

## Fingerprint and occurrence identity

Use a stable canonical serialization (UTF-8, sorted object keys, normalized date/Decimal/timestamp representations and explicit nulls) of non-sensitive source attributes: branch, transaction date, submission timestamp, exact preserved service-label sequence, amount, source payment/section labels, and other approved classification fields. Exclude customer name, mobile, HMAC customer ID, and `CUSTOMER_ID_SECRET`. Fingerprint as SHA-256 over that canonical representation; include a stored `fingerprint_version` and migration strategy. Thus changing or rotating customer pseudonymization does not alter transaction matching identity.

For exact-identical rows, retain multiplicity with an occurrence identifier such as `(fingerprint_version, fingerprint, occurrence_ordinal)` within the branch snapshot. Reordering rows leaves the multiset and counts unchanged. Occurrence ordinals distinguish count, not the real-world identity of otherwise identical bills; never claim to track a particular identical row across snapshots. Preserve the exact source service label sequence in the fingerprint so multiple services do not create multiple bills or inflate revenue.

If fingerprint rules change, dual-compute old and new versions for a migration window, reconcile counts, then switch only after approved migration. Never silently rewrite historical IDs. No customer PII or fingerprint preimage is logged or stored.

## Per-branch full-snapshot flow

1. Acquire a PostgreSQL advisory lock scoped to `branch_id` (or a lease with expiration) so runs for the same branch cannot overlap. Different branches may run independently.
2. Create a `sync_runs` row for every attempt with a unique UUID and `started` status. Do not impose global uniqueness on snapshot digest. Every retry/attempt remains auditable.
3. Read the entire configured Income range through OAuth read-only scope. Validate expected header and response completeness; compute a snapshot digest and safe aggregate counts. An empty/truncated/unexpectedly reduced response is not complete merely because the API returned HTTP success.
4. Store latest observed snapshot/run separately from latest applied business state in the separate `branches.latest_observed_sync_run_id` and `branches.latest_applied_sync_run_id` pointers. Record even an observed snapshot that requires review; advance latest applied only with an atomic business-state commit.
5. Parse deterministically with spreadsheet locale, `Decimal`, and the Asia/Kolkata business date. Keep valid rows from 2026-01-01 onward; quarantine future dates; keep invalid financial rows in `rejected_rows`; missing identity/product never rejects a valid bill.
6. Compare old and new snapshot multisets by versioned fingerprints and occurrence counts. Reordering alone changes nothing. New multiplicity can insert bills only when not ambiguous. A 1-to-1 changed candidate is not automatically a correction unless evidence is uniquely deterministic under approved rules; otherwise persist a pending review candidate and keep its prior active transaction unchanged.
7. Detect removals only after a successful complete snapshot. Suspected deletions become review candidates; do not physically delete or deactivate automatically. A partial failure never implies deletion.
8. In one database transaction, apply only safe new bills and approved corrections, append `transaction_revisions` for each approved correction, persist issue/rejection/audit records, and advance the latest-applied pointer. Any failure rolls all these changes back. Record failed attempt status separately if possible; never change prior committed business state.
9. A run with identical applied multiset is `no_change`. A run that has unresolved review candidates is `review_required`; it records the observed state while retaining the previous applied state. Other completed runs are `succeeded`. Failures are `failed`.

## Event handling

| Source/system event | Handling |
| --- | --- |
| Initial historical import | Process all valid bills at or after 2026-01-01; count exact identical multiplicity. Invalid/future rows are reviewable but not active financial rows. |
| New transaction | Insert only when it is genuinely additional multiplicity and not part of an ambiguous correction/duplicate candidate. |
| Repeated identical snapshot | Record a new operational attempt as `no_change`; do not duplicate bill records. Preserve identical row multiplicity. |
| Historical correction | Changed fingerprint creates a candidate. If uniquely resolved under approved matching rules or approved by a reviewer, update active transaction and append before/after safe revision fields. Otherwise pending candidate; do not add a second active bill. |
| Row insertion/reordering | Compare multisets, not positions. Reordering has no business effect. |
| Source removal | Flag candidate after a complete snapshot; review before changing active state. No hard deletes. |
| Future row becomes eligible | A complete future snapshot still observes it, but it stays out of active analytics until its transaction date is <= Asia/Kolkata business date. On a later run it can be inserted through normal reconciliation; its fingerprint does not depend on the run date. |
| Network/API failure | Retry transient 429, 5xx, and timeout errors with bounded exponential backoff and jitter. Do not retry auth/permission/schema errors indefinitely. Mark run failed; retain last applied state. |
| Database/transaction failure or process crash | PostgreSQL rollback preserves prior state. On restart, inspect `started` runs, mark abandoned attempts failed after a safe timeout, and rescan full snapshot. Do not advance applied checkpoint before commit. |
| Data-quality issue | Accepted transaction has typed issue code. Missing date/amount is rejected with reason code; future date is quarantined. No sensitive cell values in issue payloads. |

## Completeness and suspicious reductions

Require expected headers, successful pagination/range retrieval, parse completion, and a source digest before considering a snapshot complete. Compare counts and fingerprint multiplicity with the last successful observation/applied state. A configurable reduction threshold should mark `review_required`, never authorize deletes. Large additions/reductions, unexpectedly empty data, missing prior date ranges, malformed responses, or inconsistent totals require review. Initial baseline can be exempted after explicit operator confirmation. Keep observed and applied pointers distinct so a suspicious but complete read is retained for diagnostics without changing active business facts.

## Database integrity and financial correctness

- Use branch-scoped composite foreign keys; take a per-branch advisory lock.
- A bill exists only in `transactions`; `transaction_services`, revisions, issues, and review candidates never contain bill revenue.
- Current revenue queries sum the active `transactions.bill_amount_inr` one time each, using `NUMERIC(12,2)`/`Decimal`. Never infer service price from a bill total.
- Potential duplicate matches are review candidates only. Repeated customer visits and multiple services are not duplicates on their own.
- Apply all changes for one run atomically. Keep revisions append-only; current analytics use active transaction values, not revision history.

## Interval and OAuth operation

`SYNC_INTERVAL_SECONDS` defaults to 300 seconds; continuous scheduling remains explicitly opt-in through the dedicated daemon command. Use a per-branch lock and persist attempt state before any later scheduler is enabled. OAuth requests only read-only Sheets access; callback URLs/codes, refresh/access tokens, OAuth client JSON, names, mobile values, and raw rows are never logged. Keep tokens in Windows Credential Manager and secrets outside Git. An External OAuth app left in Testing has a seven-day refresh grant limitation for these scopes and will require interactive reauthorization; this is unsuitable for unattended continuous sync. Do not weaken organization policy or enable billing to work around expiry.
