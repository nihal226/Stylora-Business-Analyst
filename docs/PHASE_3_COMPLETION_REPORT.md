# STYLORA IQ — Consolidated Phase 3 Completion Report

**Status:** Phase 3A through Phase 3I complete and verified. Phase 4 is not started.

## 1. Completion status

| Stage | Status |
| --- | --- |
| 3A | Analytics foundation complete and approved |
| 3B | Revenue and financial analytics complete |
| 3C | Customer analytics and retention complete |
| 3D | Service, payment and staff analytics complete |
| 3E | RFM segmentation complete |
| 3F | Trends, anomalies and peak periods complete |
| 3G | Branch analytics and comparison complete |
| 3H | Modular analytics API router complete |
| 3I | Data quality and final verification complete |

## 2. Implemented capabilities

Phase 3 provides deterministic, repeatable-read PostgreSQL analytics for revenue, customers, services, payments, staff, RFM, trends, anomalies, branches and data quality.

The implementation includes:

- exact Decimal/NUMERIC financial aggregation;
- active-bill and applied-checkpoint filters;
- MTD/YTD and comparable-period growth;
- identified-customer revenue and coverage;
- repeat/single-bill customers and cohort/retention matrices;
- service occurrence/distinct-bill metrics;
- payment trends and staff-attributed summaries;
- deterministic RFM scoring and segments;
- rolling trends, weekday patterns, median/MAD anomalies and submission-hour activity;
- synthetic multi-branch comparison;
- modular FastAPI aggregate routes;
- run-scoped, applied and historical data-quality analytics.

## 3. Files and infrastructure

Core implementation is under `backend/src/stylora_iq/analytics/` and `backend/src/stylora_iq/api/`. Existing SQLAlchemy models, read-only app role, repeatable-read connection, filters, period utilities, metric registry and response dataclasses are reused.

No database migration or permission expansion was required. FastAPI is a thin analytics dependency; no public listener or full application integration was introduced.

## 4. Metric and design decisions

- One source transaction is one bill.
- Revenue and bill counts never join `transaction_services`.
- Service occurrences and distinct bills are separate metrics.
- Bill-associated service/staff revenue is explicitly non-additive.
- No profit, expenses, margins or service revenue allocations are fabricated.
- Missing customer identities do not remove bills or revenue.
- A bill with multiple service links remains one bill.
- A period with no bills is a valid zero period when an applied checkpoint exists.
- An unavailable checkpoint is unavailable, not zero.
- Previous-period percentage growth is null for zero previous revenue.
- First-observed customer means observed in available history, not first-ever salon visit.
- RFM segments are heuristic classifications, not confirmed churn predictions.
- Hour-of-day use is Google Form submission activity only.
- Historical quality observations are never de-duplicated into current issue counts.
- Branch customer IDs are not globally comparable.

## 5. API endpoint inventory

The modular `/analytics` router includes overview, revenue, time-series, MTD/YTD, previous comparison, daily performance, section, payment, customer, retention, cohort, service, staff, RFM, trend, anomaly, branch, freshness and data-quality routes. API contracts are documented in `docs/API_CONTRACT.md`.

No public listener or full application integration is created.

## 6. Automated test results

Final isolated suite:

- **88 tests discovered**
- **88 passed**
- **0 failed**
- **0 skipped**
- **26.079 seconds**

The suite uses `stylora_iq_test` for integration tests and synthetic fixtures.

## 7. Production reconciliation

Read-only production state remained unchanged:

- Active bills: 19,998
- Recorded revenue: INR 6,994,415.00
- Identified customer bills: 18,477
- Unidentified customer bills: 1,521
- Identified customer revenue: INR 6,513,393.00
- Distinct pseudonymous customers: 7,907
- Repeat customers: 3,467
- Single-bill customers: 4,440
- Transaction-service links: 22,420
- RFM segment customer sum: 7,907
- RFM segment revenue sum: INR 6,513,393.00
- Monthly bucket count: 12
- Monthly bill and revenue sums reconcile exactly
- Applied/observed checkpoint: `ef39e785-d4d1-4d76-9082-aab86337aaf0`
- Status: `no_change`

No production business records were modified.

## 8. Data quality analytics results

The latest observed/applied run has 6,493 issue observations, 6,147 distinct affected transactions, 54 rejected rows and 14 quarantined rows.

Historical successful-run observations are 19,479 issue rows and 162 rejected-row rows; these remain separate from current snapshot quality. Pending reconciliation reviews are zero.

Applied-snapshot coverage includes:

- 19,998 eligible bills
- 30.74% affected eligible percentage
- 4,880 missing sections
- 1 unmapped section
- 429 unmapped payments
- 19,998 unmapped services
- 9 zero-value bills
- No missing or unmapped staff at the verified snapshot

## 9. Performance benchmarks

Five repeated read-only production executions:

| Function | Median | Maximum |
| --- | ---: | ---: |
| Composite monthly analytics | 10,052.99 ms | 11,143.47 ms |
| PKPLY branch comparison | 8,295.39 ms | 8,378.88 ms |
| Data quality | 107.57 ms | 180.42 ms |

Composite responses intentionally aggregate several independent sections. No N+1 customer or service pattern was identified. Data quality is efficient because it uses run-keyed issue/rejection/review queries.

## 10. Security and permission verification

- PostgreSQL remains loopback-only.
- Runtime app identity remains least privilege.
- Analytics uses repeatable-read transaction-level read-only mode.
- Test and production Alembic consistency found no new upgrade operations.
- Dependency lock verification passed.
- No temporary elevated permissions remain.
- No credentials or raw customer PII were exposed.
- No source-sheet or production synchronization write occurred.
- Continuous scheduling remains disabled.

## 11. Known limitations

- Source history begins 2026-01-01.
- No immutable worksheet transaction ID exists.
- RFM and cohort results are pseudonymous, not verified person identity.
- Month source-column values are not persisted independently.
- Service catalogue mappings are unavailable in the production snapshot.
- Hour-of-day activity uses Google Form submission timestamps, not arrival or salon service time.
- A day with no bills is not assumed to be closed or operating.
- No profit, expense, service revenue allocation or employee productivity metric is inferred.
- Historical quality observations are intentionally repeated.
- Phase 3I does not expose a public listener or full application authentication.

## 12. Git workspace status

The repository remains with existing dirty/untracked project files. No commit or push was performed. Most project files are untracked, so users should preserve existing changes and inspect them before staging.

## 13. Phase 4 prerequisites

Before Phase 4:

- formal review of this consolidated report;
- approval for full FastAPI application integration;
- approval for production authentication and authorization;
- approval for frontend scope;
- approval for deployment or Docker;
- approval for continuous scheduling and external automation;
- approval for any production migration or permission change.
