# STYLORA IQ Phase 3C Completion Report

**Status:** implemented and verified; Phase 3D is authorized to proceed.

## Delivered

- Customer overview for identified pseudonymous customers.
- Identified and unidentified bill counts.
- Customer identification coverage.
- Identified-customer revenue and average spending.
- Average recorded bills per identified customer.
- Repeat-customer and single-bill customer counts.
- First-observed and returning customer breakdown.
- Recorded bill-frequency distribution.
- Customer recency and interval summaries.
- Same-duration period retention.
- Configurable recent, inactive and dormant activity thresholds.
- Monthly cohort retention matrix with unavailable future cells.
- Branch-isolated, read-only analytics over the applied checkpoint.

## Implementation details

### Response contract

`AnalyticsResponse.customers` contains:

- `overview`
- `activity`
- `frequency`
- `retention`
- `classification`
- `cohorts`
- Reporting and available-history dates

Pseudonymous customer IDs remain internal repository/calculator inputs and are never emitted in the response.

### Repository and calculator

- `AnalyticsRepository.customer_activity_rows()` reads active identified transaction rows directly from `stylora.transactions`.
- `analytics.customer.build_customer_analytics()` computes customer aggregates from those rows.
- `AnalyticsService._build_customer_analytics()` executes within the existing repeatable-read, transaction-level read-only connection.
- Existing Phase 3A filters, applied checkpoint, totals and Decimal serialization are reused.

### Reporting semantics

- First-observed means the first observed activity in available database history, which starts 2026-01-01.
- A selected-period customer with prior observed activity is returning.
- Repeat-customer count uses more than one recorded bill in the selected period.
- A bill is a transaction row, not necessarily a distinct physical visit.
- Period retention uses the immediately preceding same-duration range and previous-period identified customers as its denominator.
- Cohort size is the number of identified customers first observed in the cohort month.
- Future cohort cells are unavailable; observed zero-return cells are valid zero results.
- Customer activity classifications are configurable and do not claim permanent churn.

## Metric formulas

| Metric | Formula |
| --- | --- |
| Distinct identified customers | `COUNT(DISTINCT customer_id)` |
| Average spending per identified customer | identified revenue / distinct identified customers |
| Average bills per identified customer | identified bill count / distinct identified customers |
| Repeat-customer count | customer with more than one recorded bill |
| First-observed customer count | customer whose first observed date falls in selected period |
| Returning-customer count | selected-period customer with prior observed activity |
| Recorded frequency distribution | customer count grouped by recorded bill count |
| Customer recency | reporting date - latest observed active bill date |
| Period retention rate | retained selected-period customers / previous-period customers × 100 |
| Cohort retention rate | target-month returning customers / cohort size × 100 |

Average and median frequency, recency and interval values use `Decimal` rounding to 0.01.

## Modified files

- `backend/src/stylora_iq/analytics/config.py`
- `backend/src/stylora_iq/analytics/customer.py`
- `backend/src/stylora_iq/analytics/metrics.py`
- `backend/src/stylora_iq/analytics/repository.py`
- `backend/src/stylora_iq/analytics/schemas.py`
- `backend/src/stylora_iq/analytics/service.py`
- `tests/test_analytics.py`
- `tests/test_db_integration.py`
- `README.md`
- `AGENTS.md`
- `docs/PROJECT_STATUS.md`
- `docs/PHASE_3B_COMPLETION_REPORT.md`
- `docs/PHASE_3_DESIGN.md`
- `docs/METRIC_DEFINITIONS.md`
- `docs/PHASE_3C_COMPLETION_REPORT.md`

## Test coverage

Added unit and PostgreSQL integration coverage for:

- Single-bill and repeat customers.
- Customers active before the reporting period.
- Multiple bills on the same day.
- Unidentified customers.
- Empty periods.
- Cohort boundaries.
- Future cohort cells.
- Inactive transactions.
- Branch isolation.
- Historical coverage limitations.
- Deterministic reporting dates.
- Configurable activity threshold validation.

The full isolated suite completed with:

- **76 tests discovered**
- **76 passed**
- **0 failed**
- **0 skipped**
- **24.868 seconds**

## Production verification

Read-only production reconciliation:

- Freshness available: `True`
- Applied checkpoint: `ef39e785-d4d1-4d76-9082-aab86337aaf0`
- Applied status: `no_change`
- Active bill count: `19,998`
- Recorded revenue: `INR 6,994,415.00`
- Distinct identified customers: `7,907`
- Identified bill count: `18,477`
- Unidentified bill count: `1,521`
- Identified-customer revenue: `INR 6,513,393.00`
- Average spending per identified customer: `INR 823.75`
- Average bills per identified customer: `2.34`
- Repeat-customer count: `3,467`
- Single-bill customer count: `4,440`
- First-observed customer count: `7,907`
- Returning-customer count: `0`
- Cohort count: `12`
- Cohort size sum: `7,907`

The production reconciliation is consistent with the existing baseline. The zero returning-customer count is expected because the selected full-year period begins at the configured 2026-01-01 history start.

## Limitations

- Available customer history begins 2026-01-01; first-observed is not a verified first-ever salon visit.
- Recorded bill frequency is not a physical visit count.
- Multiple bills on the same day may represent one or more actual visits.
- No customer-level pseudonymous IDs are emitted.
- No permanent churn claim is made.
- No API, frontend, AI, forecasting or Docker work is included.
- Phase 3D is the next sequential subphase.
