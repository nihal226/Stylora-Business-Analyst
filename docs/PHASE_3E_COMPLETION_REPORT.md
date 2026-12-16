# STYLORA IQ Phase 3E Completion Report

**Status:** implemented and verified; Phase 3F is authorized to proceed.

## Delivered

- Deterministic Recency, Frequency and Monetary customer metrics.
- Identified-customer-only RFM population.
- Transparent 1–5 distinct-value rank scoring.
- Consistent tied-value scores.
- Constant-distribution handling.
- Mutually exclusive and collectively exhaustive segment rules.
- Aggregate segment counts, percentages, revenue, average spending and R/F/M summaries.
- Safe unavailable and empty-population handling.
- No customer-level pseudonymous IDs in responses.

## RFM definitions

- **Recency:** calendar days from the explicit reporting date to the customer's latest active observed bill.
- **Frequency:** active recorded bill count within the observation window.
- **Monetary:** Decimal sum of active recorded bill amounts within the observation window.
- **Observation window:** inclusive requested reporting dates.
- **Branch scope:** selected branch only.
- **Eligible population:** identified pseudonymous customers only.
- **Future boundary:** transactions after the reporting date are excluded.

## Scoring method

The implementation uses deterministic distinct-value ranks:

- Sort distinct metric values.
- Constant distributions receive score 3.
- For frequency and monetary, higher values receive higher scores.
- For recency, lower values receive higher scores.
- Tied values receive the same score.
- Scores are mapped across 1–5.

The response records the method, population size and distinct-value counts.

## Segment rules

Rules are evaluated in order:

1. Champions: R=5, F=5, M=5.
2. Loyal customers: R>=4, F>=4, M>=4.
3. Potential loyal customers: R>=4, F>=3, M>=3.
4. Recently observed customers: R>=4, F<=2, M<=2.
5. Customers needing attention: R>=3, F>=3, M>=3.
6. At-risk customers: R<=2, F>=3, M>=3.
7. Inactive or hibernating customers: R<=2, F<=2, M<=2.
8. Other customers: all remaining combinations.

These are heuristic business classifications, not confirmed churn predictions.

## Modified files

- `backend/src/stylora_iq/analytics/rfm.py`
- `backend/src/stylora_iq/analytics/metrics.py`
- `backend/src/stylora_iq/analytics/repository.py`
- `backend/src/stylora_iq/analytics/schemas.py`
- `backend/src/stylora_iq/analytics/service.py`
- `tests/test_analytics.py`
- `tests/test_db_integration.py`
- `README.md`
- `AGENTS.md`
- `docs/PROJECT_STATUS.md`
- `docs/PHASE_3_DESIGN.md`
- `docs/METRIC_DEFINITIONS.md`
- `docs/PHASE_3E_COMPLETION_REPORT.md`

## Test coverage

Added unit and PostgreSQL integration coverage for:

- Empty customer populations.
- Small populations.
- Tied RFM values.
- Constant distributions.
- Zero-value bills.
- Future reporting boundaries.
- Unidentified customers.
- Inactive transactions.
- Deterministic scoring.
- Segment exclusivity.
- Segment revenue reconciliation.
- Branch isolation.

The full isolated suite completed with:

- **79 tests discovered**
- **79 passed**
- **0 failed**
- **0 skipped**
- **25.490 seconds**

## Production verification

Read-only production reconciliation:

- Freshness available: `True`
- Applied checkpoint: `ef39e785-d4d1-4d76-9082-aab86337aaf0`
- Applied status: `no_change`
- Eligible identified customers: `7,907`
- Eligible recorded revenue: `INR 6,513,393.00`
- Segment count: `6`
- Segment customer sum: `7,907`
- Segment revenue sum: `INR 6,513,393.00`
- Scoring method: `distinct_value_rank`
- Constant distribution: `False`

Segment customer and revenue totals reconcile exactly to the eligible identified-customer population.

## Limitations

- RFM uses available source history starting 2026-01-01.
- RFM frequency is recorded bill count, not physical visits.
- RFM monetary is recorded bill value, not profit or settlement.
- Segments are heuristic classifications, not confirmed churn predictions.
- Customer-level IDs are intentionally not emitted.
- No machine-learning dependency was introduced.
- No API, frontend, AI, forecasting or Docker work is included.
- Phase 3F is the next sequential subphase.
