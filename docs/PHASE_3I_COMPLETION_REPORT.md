# STYLORA IQ Phase 3I Completion Report

**Status:** complete and verified. Phase 3 is complete; Phase 4 is not started.

## Delivered

- Run-scoped and historical data-quality analytics.
- Current observed snapshot diagnostics.
- Applied checkpoint diagnostics.
- Historical diagnostic observations.
- Unresolved reconciliation-review counts.
- Quality issue counts by category.
- Distinct affected transaction counts.
- Eligible-transaction affected percentages.
- Customer identification, missing section/staff/service and unmapped-label coverage.
- Rejected, quarantined and zero-value bill counts.
- Latest successful and failed synchronization metadata.
- Latest observed and applied checkpoint metadata.
- Applied-checkpoint unavailable states.
- Completed `/analytics/data-quality` route.
- Final read-only reconciliation and benchmark evidence.

## Data-quality populations

The response keeps four populations separate:

1. `observed_snapshot`: latest observed source snapshot/run.
2. `applied_snapshot`: latest applied business checkpoint/run.
3. `historical_*`: all persistent run observations across synchronization history.
4. `pending_reconciliation_review_count`: current unresolved candidates.

Historical issue and rejection records are observations, not unique current issues or unique rejected bills.

## Metric definitions

- Issue count: `COUNT(data_quality_issues.issue_id)` for the selected sync run.
- Distinct affected transactions: `COUNT(DISTINCT data_quality_issues.transaction_id)` for the selected run and reporting period.
- Affected percentage: distinct affected active transactions / eligible active transactions × 100.
- Identification coverage: active bills with pseudonymous customer ID / eligible active bills × 100.
- Missing section: source section label is null and no mapped section ID is used.
- Unmapped section/payment/service/staff: source label exists but the persisted approved mapping is unavailable or explicit normalization produces no known mapping.
- Missing service: active bill has no `transaction_services` row.
- Rejected rows: run-scoped `rejected_rows`.
- Quarantined rows: run-scoped `sync_runs.rows_quarantined`.
- Pending reviews: current candidates with `status='pending'`.
- Unavailable checkpoint: coverage and applied diagnostics return `applied_checkpoint_unavailable` rather than zero.

## Production verification

The applied and observed checkpoints remain:

- `ef39e785-d4d1-4d76-9082-aab86337aaf0`
- status `no_change`

Production reconciliation:

| Measure | Result |
| --- | ---: |
| Active bills | 19,998 |
| Recorded revenue | INR 6,994,415.00 |
| Identified customer bills | 18,477 |
| Unidentified customer bills | 1,521 |
| Distinct pseudonymous customers | 7,907 |
| Identified customer revenue | INR 6,513,393.00 |
| Repeat customers | 3,467 |
| Single-bill customers | 4,440 |
| Transaction-service links | 22,420 |
| Monthly buckets | 12 |
| RFM eligible customers | 7,907 |
| RFM eligible revenue | INR 6,513,393.00 |
| Submission timestamp coverage | 19,996 |
| Peak submission hour | 18 |

Monthly, payment, section, identified/unidentified and RFM totals reconciled.

Data-quality production state:

| Population | Result |
| --- | ---: |
| Observed issue observations | 6,493 |
| Distinct affected transactions | 6,147 |
| Observed rejected rows | 54 |
| Observed quarantined rows | 14 |
| Historical issue observations | 19,479 |
| Historical rejected observations | 162 |
| Pending reviews | 0 |
| Eligible active bills | 19,998 |
| Affected eligible bills | 6,147 |
| Affected percentage | 30.74% |
| Missing section | 4,880 |
| Unmapped section | 1 |
| Missing staff | 0 |
| Unmapped staff | 0 |
| Missing service | 0 |
| Unmapped service | 19,998 |
| Unmapped payment | 429 |
| Zero-value bills | 9 |

These values are read from the current snapshot and historical run records. They are not hard-coded application constants.

## API route

`GET /analytics/data-quality`

Parameters:

- `branch_id`
- `start_date`
- `end_date`
- optional `granularity`

The route returns observed/applied snapshots, historical counts, category counts, coverage, synchronization status and pending review counts. It uses existing read-only analytics infrastructure and safe error codes.

## Tests

Full isolated suite:

- **88 tests discovered**
- **88 passed**
- **0 failed**
- **0 skipped**
- **26.079 seconds**

Coverage includes synthetic repeated diagnostics, run-scoped versus historical counts, multiple issues on one transaction, rejected/quarantined rows, unavailable checkpoints, pending reviews, empty periods, missing/unmapped labels, zero-value bills, branch isolation, API correctness and sensitive-information leakage.

## Performance benchmarks

Read-only production access; one branch, 19,998 active bills unless noted. Five repeated executions:

| Function | Dataset scope | Median | Maximum |
| --- | --- | ---: | ---: |
| Composite monthly analytics response | Full PKPLY 2026 period, 19,998 bills | 10,052.99 ms | 11,143.47 ms |
| Branch comparison | PKPLY only | 8,295.39 ms | 8,378.88 ms |
| Data-quality analytics | PKPLY 2026 period | 107.57 ms | 180.42 ms |

The composite response performs many aggregate sections in one read-only snapshot. No N+1 customer-row or service-link query was observed in the benchmark; the cost is the breadth of repeated independent SQL aggregates. Branch comparison remains branch-by-branch and intentionally avoids a global customer identity sum. Data-quality reads are bounded by indexed sync-run and issue/review queries.

Representative functions benchmarked: revenue summary, monthly aggregation, customer overview/retention/cohorts, service/staff analytics, RFM, trends/anomalies, branch comparison, data quality and composite response.

## Alembic and dependency verification

- Test database Alembic: no new upgrade operations detected.
- Production database Alembic: no new upgrade operations detected.
- Temporary migration authorization removed.
- `uv lock --check --offline`: passed.
- No dependency migration or schema change was required.

## Security verification

- Runtime database permissions remain least privilege.
- Analytics connections used repeatable-read transaction-level read-only mode.
- Synthetic integration rows were rolled back or isolated in `stylora_iq_test`.
- No production business records were modified.
- No production synchronization or scheduling was started.
- No credentials or raw customer personal data were emitted.
- No machine-specific source paths were introduced.
- The hour-of-day response is explicitly labeled as Google Form submission time, not service or arrival time.

## Known limitations

- Service catalogue mappings are unavailable in the current snapshot, so every source service is reported as unmapped.
- `submitted_at` is submission time, not salon service start or completion time.
- Customer identities are branch-scoped pseudonyms.
- Data-quality historical values intentionally repeat across successful snapshots.
- Production continuous scheduling remains disabled.
- No Phase 4 frontend, deployment, authentication or public listener was implemented.
