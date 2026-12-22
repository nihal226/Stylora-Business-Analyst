# Project status

Updated: 2026-12-16

## Current phase

Phase 0–3 (including Phase 3A–3I) are complete and verified at checkpoint `v0.3.0` (`705330f`). Revised Phase 4 (Streamlit Business Dashboard) is in progress on branch `phase-4-dashboard`. Continuous production scheduling remains disabled.

## Phase 4 progress (Streamlit Business Dashboard)

- **Phase 4 design:** `docs/PHASE_4_DESIGN.md` updated for the Streamlit + Plotly + Pandas + OpenPyXL architecture.
- **Phase 4A (Streamlit foundation):** Complete and verified (`dashboard/`, `.streamlit/config.toml`, `uv` lock updated, `tests/test_dashboard_foundation.py` passing).
- **Phase 4B (Executive overview & revenue):** Complete and verified (`dashboard/pages/overview.py`, `dashboard/pages/revenue.py`, `tests/test_dashboard_pages.py` passing).
- **Phase 4C (Customer analytics & RFM):** Complete and verified (`dashboard/pages/customers.py`, `dashboard/pages/rfm.py`, `AppTest` passing).
- **Phase 4D (Service, staff & payment analytics):** Complete and verified (`dashboard/pages/services.py`, `dashboard/pages/staff.py`, `dashboard/pages/payments.py`, `AppTest` passing).
- **Phase 4E–4H:** Pending sequential implementation.

## Phase 3A analytics foundation

- Added deterministic, read-only analytics filters, calendar periods, metric registry, query repository and standardized response contracts. Production reads use one PostgreSQL repeatable-read transaction marked read-only and are scoped to the applied checkpoint.
- Production aggregate verification: **19,998** active PKPLY bills; **INR 6,994,415.00** recorded revenue; **7,907** distinct pseudonymous customers; **22,420** active transaction-service links. Monthly, payment-source and section grouped totals reconcile to overall revenue.
- Applied and observed source checkpoints both match `ef39e785-d4d1-4d76-9082-aab86337aaf0`. No duplicate active fingerprint-occurrence keys or service-link keys were found.
- Historical diagnostics have 19,479 quality issue observations and 162 rejected-row observations across three sync snapshots; these are historical run observations, not unique current counts.
- User-run Phase 3A verification: **72 tests passed in 25.112 seconds, zero failures and zero skipped**.
- Added acceptance coverage for active zero-value bills, active unidentified-customer bills, multiple service links, inactive exclusion, valid applied checkpoints with no matching period, valid-zero versus unavailable semantics, exact Decimal serialization, and customer identity counts/coverage.
- Test-database and production-database Alembic checks reported no new upgrade operations. Temporary migration authorization flags were removed.
- User-run production reconciliation: freshness available; applied checkpoint `ef39e785-d4d1-4d76-9082-aab86337aaf0`; status `no_change`; 19,998 active bills; INR 6,994,415.00 recorded revenue; 18,477 identified-customer bills; 7,907 distinct pseudonymous customers; 12 monthly buckets; bucket bill and revenue sums reconcile to 19,998 and INR 6,994,415.00.
- `uv lock --check --offline` passed using a workspace-local cache.
- No production business data, schema, permissions, scheduler, Google Sheet or OAuth configuration was changed or accessed by analytics. The local PostgreSQL connection used the configured runtime credential; no credential was displayed or changed.
- See `PHASE_3A_COMPLETION_REPORT.md`. Phase 3A is formally approved.

## Phase 3B revenue and financial analytics

- Added Phase 3B response models and repository primitives for revenue totals, MTD/YTD, same-duration previous-period comparison, absolute/percentage growth, average daily revenue, best/worst reporting days, identified-customer revenue/spending, and section/payment breakdowns.
- Reused Phase 3A filters, applied-checkpoint transaction, repository connection, period utilities, metric registry and Decimal response serialization.
- Revenue and bill counts remain direct `stylora.transactions` aggregates. Multiple service links do not multiply bills or revenue.
- Zero previous-period revenue produces valid absolute growth and a null percentage growth; unavailable checkpoints remain distinct from valid zero results.
- Current full test inventory: **88 tests**. The isolated `stylora_iq_test` run completed with **88 passed, 0 failed and 0 skipped in 26.079 seconds**.
- Test-database and production-database Alembic checks reported no new upgrade operations. The production reconciliation remained unchanged and matched the Phase 3A baseline.
- See `PHASE_3B_COMPLETION_REPORT.md`. Phase 3B is formally approved.

## Phase 3C customer analytics and retention

- Added deterministic customer overview, first-observed/returning activity, recorded-frequency distribution, customer recency and intervals, period retention, configurable activity classifications and monthly cohort retention matrix.
- Reused the Phase 3A applied-checkpoint transaction, filters, repository connection and response serialization. Pseudonymous customer IDs remain internal and are never emitted.
- Repeat-customer count uses more than one recorded bill; this is a bill-frequency metric, not evidence of distinct physical visits.
- First-observed terminology is used because available source history begins 2026-01-01.
- Future cohort cells are unavailable; observed periods with zero returning customers remain valid zero results.
- Read-only production verification: 7,907 distinct identified customers, 18,477 identified bills, 1,521 unidentified bills, INR 6,513,393.00 identified revenue, 3,467 repeat customers and 4,440 single-bill customers.
- Full isolated suite: 76 passed, 0 failed, 0 skipped in 24.868 seconds.
- See `PHASE_3C_COMPLETION_REPORT.md`.

## Phase 3D service, payment and staff analytics

- Added service occurrence counts, distinct bill counts, popularity ranking, combinations, single/multi/missing service bill profiles, salon-section demand and reporting-period demand.
- Reused Phase 3B payment breakdown and added payment trends, contribution percentages and missing/unmapped/other status analysis.
- Added staff-associated bill/revenue summaries, distinct identified customers, service occurrence demand, period trends, label coverage and missing/unmapped attribution.
- Service and staff analytics do not allocate bill revenue across services or staff.
- Existing model supports one staff identifier per bill; multi-staff attribution is not inferred.
- Production verification: 22,420 service occurrences across 19,998 bills, payment breakdown and revenue reconcile to 19,998/INR 6,994,415.00, 56 staff identifiers, 100% staff-label coverage.
- Full isolated suite: 77 passed, 0 failed, 0 skipped in 25.186 seconds.
- See `PHASE_3D_COMPLETION_REPORT.md`.

## Phase 3E RFM segmentation

- Added deterministic Recency/Frequency/Monetary metrics for identified customers within the selected observation window.
- Added transparent distinct-value rank scoring from 1–5 with tied values receiving consistent scores.
- Constant distributions score 3 for each dimension.
- Added mutually exclusive and collectively exhaustive heuristic segments: Champions, Loyal, Potential Loyal, Recently Observed, Need Attention, At Risk, Inactive/Hibernating and Other.
- Added aggregate segment counts, percentages, revenue, average spending, average R/F/M and average R/F/M scores.
- Customer-level pseudonymous IDs remain internal and are never emitted.
- Production verification: 7,907 eligible identified customers, INR 6,513,393.00 eligible revenue, 6 segments, segment customer and revenue totals reconcile exactly.
- Full isolated suite: 79 passed, 0 failed, 0 skipped in 25.490 seconds.
- See `PHASE_3E_COMPLETION_REPORT.md`.

## Phase 3F trend, anomaly and peak-period analytics

- Added daily, weekly and monthly recorded-revenue, bill-count, average-bill-value and distinct-customer trends.
- Added configurable rolling averages, period-over-period changes and monthly contribution patterns.
- Added day-of-week business patterns based on calendar weekday occurrences.
- Added deterministic prior-baseline median/MAD anomaly detection for daily revenue, bill count, average bill value and service demand.
- Added structured unavailable states for insufficient history and zero MAD.
- Added highest/lowest recorded activity days and Asia/Kolkata hour-of-day activity from reliable `submitted_at`.
- Production verification: 348 daily points, 50 weekly points, 12 monthly points, 7 weekday patterns, 19,996 timestamp-covered bills and peak hour 18.
- Full isolated suite: 81 passed, 0 failed, 0 skipped in 22.321 seconds.
- See `PHASE_3F_COMPLETION_REPORT.md`.

## Phase 3G branch analytics and comparison

- Added explicit multi-branch filter validation and branch comparison response contracts.
- Added branch-scoped revenue, bill count, average bill value, customer coverage, service demand, growth and contribution.
- Added consolidated selected-branch totals with no fabricated global distinct-customer count.
- Added unavailable checkpoint and empty-period handling per branch.
- Synthetic branch tests verify isolation, unequal coverage, missing checkpoints and empty branch periods.
- Production verification: one selected PKPLY branch, 19,998 bills, INR 6,994,415.00, 100% contribution and applied checkpoint `ef39e785-d4d1-4d76-9082-aab86337aaf0`.
- Full isolated suite: 83 passed, 0 failed, 0 skipped in 22.369 seconds.
- See `PHASE_3G_COMPLETION_REPORT.md`.

## Phase 3H analytics API endpoints

- Added a minimal modular FastAPI router over existing analytics services.
- Added overview, revenue, time-series, MTD/YTD, comparison, daily, section, payment, customer, retention, cohort, service, staff, RFM, trend, anomaly, branch and freshness routes.
- Added a Phase 3I data-quality contract route returning a safe pending error.
- Preserved Decimal serialization, branch/date/granularity validation, result-size bounds and safe error codes.
- No full FastAPI application, public listener, authentication deployment or frontend was introduced.
- Full isolated suite: 86 passed, 0 failed, 0 skipped in 38.422 seconds.
- See `PHASE_3H_COMPLETION_REPORT.md` and `API_CONTRACT.md`.

## Phase 3I data quality and final verification

- Added run-scoped quality issue/category and distinct-affected-transaction analytics.
- Added observed-snapshot, applied-checkpoint and historical diagnostic populations.
- Added rejected/quarantined row counts, latest success/failure, latest observed/applied pointers and pending review counts.
- Added eligible coverage, identification coverage, missing section/staff/service coverage, unmapped label counts and zero-value bill counts.
- Replaced the Phase 3H data-quality placeholder route with the completed `/analytics/data-quality` service.
- Production observed/applied snapshot: 6,493 issue observations, 6,147 distinct affected transactions, 54 rejected rows and 14 quarantined rows.
- Historical totals: 19,479 issue observations and 162 rejected-row observations remain historical run observations.
- Pending reconciliation reviews: 0.
- Production coverage: 19,998 eligible bills, 6,147 affected transactions, 30.74% affected percentage, 4,880 missing sections, 429 unmapped payments, 1 unmapped section, 19,998 unmapped services and 9 zero-value bills.
- Full isolated suite: 88 passed, 0 failed, 0 skipped in 26.079 seconds.
- Test and production Alembic checks: no new upgrade operations.
- See `PHASE_3I_COMPLETION_REPORT.md` and `PHASE_3_COMPLETION_REPORT.md`.

## Production database and reconciliation

- PostgreSQL 19.0 is loopback-only at `127.0.0.1:5432`. The approved 16-table schema is at Alembic revision `d38f8db4f7f4` in both `stylora_iq` and `stylora_iq_test`.
- App identity remains least privilege: CONNECT only at database level, no TEMP, SUPERUSER, CREATEDB, CREATEROLE, database ownership, owner-role membership or schema CREATE. Audit and revision write permissions are append-only; these were verified by PostgreSQL integration tests.
- Active PKPLY bills: **19,998**. Recorded revenue: **INR 6,994,415.00**. Distinct pseudonymous customer IDs: **7,907**. Service links: **22,420**. No duplicate active fingerprint-occurrence keys or duplicate service-link keys were found. Customer table keys are unique.
- Monthly, payment-mode and section bill counts and Decimal amounts reconcile exactly to the total revenue. See `DATA_QUALITY_REPORT.md` for detailed aggregates.
- The latest observed and applied checkpoints both point to `ef39e785-d4d1-4d76-9082-aab86337aaf0`.
- Diagnostic history is sync-run scoped: each of the initial import and two later successful runs has 6,493 quality issues and 54 rejected-row records. Repeated records are historical observations, not unique current issues or duplicated bills.

## Authenticated live sync results

| Run | Status | Source rows | Accepted | Inserted | Unchanged | Pending review | Rejected | Quarantined | Retries | Duration |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `c92ce094-4c2b-4501-8bdf-748a8ee493c7` | no_change | 50,702 | 19,998 | 0 | 19,998 | 0 | 54 | 14 | 0 | 18.93 s |
| `ef39e785-d4d1-4d76-9082-aab86337aaf0` | no_change | 50,702 | 19,998 | 0 | 19,998 | 0 | 54 | 14 | 0 | 16.27 s |

Both runs preserved the initial financial state. Average measured run duration was **17.60 seconds**. Each full read uses one Sheets `values.get` request; retries were zero. This gives approximately 283 seconds of idle time at the default 300-second interval. The 300-second proposal remains reasonable for this pilot. Synthetic benchmarks measured 36.22 MiB peak for building/parsing 50,702 rows and 140.79 MiB peak for a 20,000-row PostgreSQL no-change reconciliation under `tracemalloc` (26.46 seconds, zero API calls, rolled-back test transaction). These are not production live-run memory readings.

## Implementation and verification

- Read-only PKPLY `Income` ingestion; deterministic date/Decimal validation; future quarantine; safe rejection codes; HMAC customer pseudonyms; no raw customer name/mobile persistence.
- Full-snapshot matching with canonical fingerprints and occurrence multiplicity, pending review for ambiguity, revision history for approved corrections, rollback and branch-level concurrency lock.
- Fixed SQLAlchemy mixed-parameter `CompileError` in diagnostic issue insertion; regression reproduced before correction and passes with a 20,000-row unchanged/mixed-change synthetic scenario.
- Scheduler uses a configurable interval (verified at 300 seconds), bounded exponential backoff, graceful shutdown, branch locking, and noninteractive OAuth expiry handling. Scheduler tests and database integration use `stylora_iq_test` only.
- **64 tests passed**, including PostgreSQL integration tests. Checks include idempotence, financial precision, branch isolation, rollback/checkpoint preservation, OAuth expiry, scheduler shutdown/retries and append-only permissions.
- Alembic `check` reported no differences on both databases. `uv lock --check --offline` passed. `.env` is Git-ignored; scan found no private-key PEM, access-token or refresh-token patterns in source, tests, and docs. No machine-specific user/workspace paths were found in Python source or Alembic files.
- No production sync was run by this verification session; it was read-only. No production business data, source sheet, organization policy, or permissions were changed.

## Known limitations and boundaries

- The worksheet has no immutable source transaction ID. Five identical non-sensitive fingerprint groups (13 bills, 8 extra occurrences) remain as source multiplicities; the system never auto-merges them.
- Month-column validation cannot be refreshed from PostgreSQL because the Month source value is not persisted. The latest EDA report states this limitation.
- OAuth External Testing refresh grants have a seven-day expiration limitation; attended reauthorization may be required. No paid services or policy changes were made.
- Live run memory is not stored in `sync_runs`; only the synthetic parsing memory benchmark is available. The database currently stores per-run diagnostics as intended historical evidence.
- The foreground continuous scheduler is opt-in, and no Windows background service has been installed.

## Next approval boundary

The final Phase 2 report is in `PHASE_2_COMPLETION_REPORT.md`; consolidated and subphase reports are in `PHASE_3_COMPLETION_REPORT.md`, `PHASE_3A_COMPLETION_REPORT.md` through `PHASE_3I_COMPLETION_REPORT.md`. Phase 3 is complete. Wait for review before Phase 4, Docker, frontend, production continuous scheduling, new branches, paid services or external deployment.


## Phase 4 - Business Intelligence Dashboard

- Implemented a local Streamlit dashboard with 12 pages.
- Reused the existing analytics engine and PostgreSQL database.
- Added business trends and branch comparison.
- Added data quality and synchronization monitoring.
- Added aggregate Excel and CSV report downloads.
- Corrected payment and salon section classification.
- Retained existing date filters and growth calculations.
- Dashboard responsiveness accepted by the user.
- Regression suite: 97 passed, 0 failed, 0 skipped.
- Regression execution time: 27.534 seconds.
- See `PHASE_4_COMPLETION_REPORT.md`.

## Current Project Status

| Phase | Description | Status |
| --- | --- | --- |
| 0 | Planning and requirements | Complete |
| 1 | Google Sheets ingestion and EDA | Complete |
| 2 | Data engineering and persistence | Complete |
| 3 | Business intelligence engine | Complete |
| 4 | Business intelligence dashboard | Implemented; final acceptance pending |
| 5 | Automatic synchronization | Next |
| 6 | Predictive machine learning | Deferred |
| 7 | AI business assistant | Planned |
| 8 | Multi-branch expansion | Planned |
| 9 | Docker and local deployment | Planned |

## Next Approval Boundary

Complete dashboard acceptance verification and commit
Phase 4 before proceeding to Phase 5.

Continuous synchronization remains disabled until
Phase 5 is implemented and verified.


## Phase 5 — Automatic Synchronization

Status: Complete

- Automatic synchronization on application startup.
- Configured synchronization interval: 20 hours.
- Manual Sync Now dashboard control.
- Manual refresh and analytics cache invalidation.
- Unified application launcher.
- Port conflict prevention and process cleanup.
- All 97 existing regression tests passed.

Automatic dashboard polling was intentionally omitted to keep the application simple.

## Next Approval Boundary

Phase 5 implementation is complete.

Phase 6 (Predictive Machine Learning) is deferred.

The next planned development phase is Phase 7 — AI Business Assistant.

## Phase 7 — AI Business Analyst

Status: Implementation and Functional Validation Complete
Release: v0.7.0 (Pending)

### Completed Features

- Local AI inference using Ollama and Qwen 3.5 9B.
- Native Python agent orchestration.
- Seven business analytics tools.
- Automatic tool selection and execution.
- Integration with the existing analytics engine.
- Streamlit AI Business Analyst interface.
- Conversation history and follow-up questions.
- Branch and reporting period awareness.
- Token usage and execution tracking.
- Revenue metric enrichment.
- Configurable execution limits.
- AI accuracy disclaimer.

### Testing

- Total tests: 107
- Passed: 107
- Failed: 0
- Errors: 0
- Skipped: 0
- Execution time: 27.811 seconds
- Live dashboard verification: Passed

### Known Limitations

- AI-generated responses may contain hallucinations.
- Important figures require dashboard verification.
- Local inference latency depends on hardware.
- Additional hallucination optimization deferred.
- Additional privacy review deferred.

### Completion Report

See PHASE_7_COMPLETION_REPORT.md.

## Next Development Phase

Phase 8 — Multi-Branch Integration

Objectives:

- Integrate the remaining four salon branches.
- Configure independent branch data sources.
- Reuse the existing ingestion and synchronization engine.
- Enable branch-specific dashboards.
- Enable consolidated business analytics.
- Validate branch-level revenue reconciliation.
- Enable cross-branch performance comparisons.
- Extend AI analyst support to additional branches.

The existing architecture will be retained.
Unnecessary architectural complexity will be avoided.

### Phase 8A–8F: Multi-Branch Integration and Synchronization

**Status:** Implementation complete.

- Configured all five STYLORA branches: PKPLY, KGM, PBVR, ODKLY and NDBSRY.
- Implemented branch-specific worksheet mappings and date normalization.
- Retained a shared Google OAuth configuration with read-only access.
- Integrated all five branches into a single PostgreSQL database.
- Implemented branch-aware reconciliation, review handling and duplicate prevention.
- Implemented sequential multi-branch synchronization every 20 hours.
- Updated the application launcher to start the dashboard and synchronization scheduler together.
- Added a dashboard port availability check.
- Verified successful manual synchronization across all five branches.
- Restored original scheduler tests and added multi-branch scheduler tests.

**Validation:**
- All five branches returned no_change during manual synchronization.
- Zero new insertions or pending review candidates.
- Regression suite expanded to 131 tests.

**Remaining work:**
- Phase 8G: Multi-branch dashboard and consolidated analytics.
- Phase 8H: Multi-branch AI Business Analyst.
- Phase 8I: Final validation, documentation and release.

**Known limitations:**
- Google OAuth testing-mode authorization may require periodic renewal.
- Continuous synchronization requires the application to remain running.
- A complete 20-hour recurrence has not been observed.


### Phase 8G — Multi-Branch Dashboard

Status: Complete

Implemented:
- All Branches and Selected Branch executive overview.
- Consolidated revenue, bill count and average bill value.
- Branch performance and revenue contribution charts.
- Consolidated revenue and bill count trends.
- Revenue chart formatting in Indian lakhs.
- Multi-branch synchronization monitoring.
- Consolidated data quality monitoring.
- Branch-specific manual synchronization.
- Removed redundant sidebar branch comparison selector.
- Alternative charts for branches without salon section data.

Validation:
- 133 automated tests passed.
- Zero failures, errors or skips.
- Existing single-branch analytics preserved.
- Consolidated dashboard rendering tests added.
- No database schema changes.
- No additional dependencies.

Limitations:
- Global distinct customer counts remain unavailable.
- Salon section analytics are currently supported only for PKPLY.
- Consolidated UI tests use a single-branch synthetic fixture.
- Consolidated trends reconcile totals but do not enforce
  identical synchronization checkpoints across reports.


## Phase 8 — Multi-Branch Integration

Status: Implementation complete; release pending.

- Phase 8A: Complete
- Phase 8B: Complete
- Phase 8C: Complete
- Phase 8D: Complete
- Phase 8E: Complete
- Phase 8F: Complete
- Phase 8G: Complete
- Phase 8H: Complete
- Phase 8I: Final release validation

All five branches are integrated into the centralized
database, dashboard, synchronization scheduler and
local AI Business Analyst.

Next phase: Phase 9 — Docker and Local Deployment.