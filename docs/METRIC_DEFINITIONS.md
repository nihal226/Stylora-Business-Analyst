# STYLORA IQ Metric Definitions

This is the authoritative metric contract for Phase 3A through Phase 3H. Implementations are in `stylora_iq.analytics.metrics`; SQL aggregation is in `analytics.repository`. Currency is INR for PKPLY. All transaction metrics use active bills in the selected branch and inclusive business-date range, and are evaluated against one applied database snapshot.

| ID | Formula | Aggregation / missing handling | Important limitation |
| --- | --- | --- | --- |
| `bill_count` | `COUNT(transaction_id)` | Count each active transaction once. Valid empty result: 0. | Bills are not necessarily visits. |
| `recorded_revenue` | `SUM(bill_amount_inr)` | PostgreSQL `NUMERIC(12,2)` and Python `Decimal`; valid empty result: 0.00. | Not profit, settlement, or service revenue. |
| `average_bill_value` | revenue / bill count, rounded to 0.01 with `ROUND_HALF_UP` | Null for zero bills; zero remains a valid average. | Not a service price. Zero-value bills are included. |
| `identified_customer_bill_count` | Count bills with non-null pseudonymous `customer_id` | Unidentified bills remain included in count and revenue. | Indicates ID availability, not contact validity. |
| `distinct_pseudonymous_customer_count` | `COUNT(DISTINCT customer_id)` | Null IDs excluded; compute separately over the complete range. | Calendar-bucket distinct counts are not additive; IDs do not link people across branches. |
| `customer_identity_coverage_percent` | identified bills / bill count × 100, rounded to 0.01 percentage point with `ROUND_HALF_UP` | Null for zero bills. | Measures pseudonym availability, not population coverage. |

## Shared dimensions and filters

- **Branch:** required; Phase 3A pilot accepts PKPLY data but filter validation is branch-neutral for future branch expansion.
- **Date:** `transaction_date`, stored as a business date. Default minimum is 2026-01-01. Start and end are inclusive.
- **Active status:** `is_active = true`; deactivated history is not in current business totals.
- **Granularity:** day, Monday-based week, month, calendar quarter, year. Each bucket uses a half-open start/end boundary.
- **Applied checkpoint:** only a valid branch `latest_applied_sync_run_id` with successful/no-change status is considered available. A missing checkpoint is unavailable, not a zero result.

## Source and arithmetic contract

Revenue and bill counts query `stylora.transactions` without joining `transaction_services`, avoiding multiplication when a bill has multiple services. Service links have no allocated bill amount. Decimal values are serialized as fixed-point strings; no float arithmetic is used. Customer IDs are pseudonymous branch-scoped HMACs; metric outputs never return them.

## Phase 3B revenue metrics

| ID | Formula | Missing handling |
| --- | --- | --- |
| `identified_customer_revenue` | `SUM(bill_amount_inr) WHERE customer_id IS NOT NULL` | Valid empty result: INR 0.00. |
| `identified_customer_average_spending` | identified revenue / identified bill count, rounded to 0.01 | Null when identified bill count is zero. |
| `mtd_revenue` | revenue from month start through requested end date | Valid empty result: INR 0.00. |
| `ytd_revenue` | revenue from January 1 through requested end date | Valid empty result: INR 0.00. |
| `previous_period_revenue` | revenue in the immediately preceding same-duration range | Valid empty result: INR 0.00. |
| `revenue_absolute_growth` | current revenue - previous revenue | Valid positive, zero or negative growth. |
| `revenue_percentage_growth` | absolute growth / previous revenue × 100 | Null when previous revenue is zero. |
| `average_daily_revenue` | requested-range revenue / inclusive calendar-day count | Valid zero range: INR 0.00. |
| `best_reporting_day` | highest-revenue date containing an active bill | Null when no active bill exists. |
| `worst_reporting_day` | lowest-revenue date containing an active bill | Null when no active bill exists. |
| `section_revenue_breakdown` | grouped active bill count/revenue by canonical salon section | Unmapped bills use the `Unmapped` category. |
| `payment_revenue_breakdown` | grouped active bill count/revenue by canonical payment category | Unmapped bills use the `Unmapped` category. |

MTD and YTD use the requested report end date and are not truncated by the requested start date. Previous-period comparison uses the immediately preceding range with the same inclusive duration. Average daily revenue includes calendar days without bills in the denominator; it does not infer operating days. Breakdown rows reconcile to overall revenue without joining `transaction_services`.

## Phase 3C customer metrics

| ID | Formula | Missing handling |
| --- | --- | --- |
| `distinct_identified_customers` | `COUNT(DISTINCT customer_id)` | Valid empty result: 0. |
| `average_spending_per_identified_customer` | identified revenue / distinct identified customers | Null when customer count is zero. |
| `average_bills_per_identified_customer` | identified bill count / distinct identified customers | Null when customer count is zero. |
| `repeat_customer_count` | customer with more than one recorded bill | Valid empty result: 0. |
| `first_observed_customer_count` | customer whose first observed date falls in selected period | Valid empty result: 0. |
| `returning_customer_count` | selected-period customer with prior observed activity | Valid empty result: 0. |
| `recorded_frequency_distribution` | customer count grouped by active recorded bill count | Empty period returns no buckets. |
| `customer_recency_days` | reporting date - latest observed active bill date | Null when no selected customer exists. |
| `period_retention_rate` | retained selected-period customers / previous-period customers × 100 | Null when previous-period customer count is zero. |
| `cohort_retention_rate` | target-month returning customers / cohort size × 100 | Null for future cells; zero for observed zero-return cells. |

First-observed means first activity in available history, which starts 2026-01-01. Repeat customers are based on recorded bill count, not physical visits. Period retention uses previous-period identified customers as the denominator. Cohort matrices use first-observed month and configurable future horizon.

## Phase 3D service, payment and staff metrics

| ID | Formula | Missing handling |
| --- | --- | --- |
| `service_occurrence_count` | `COUNT(transaction_services)` for a service | Valid empty result: 0. |
| `service_distinct_bill_count` | `COUNT(DISTINCT transaction_id)` containing service | Valid empty result: 0. |
| `service_bill_percentage` | distinct bills containing service / active bill count × 100 | Null when active bill count is zero. |
| `payment_category_trend` | bill count/revenue grouped by period and canonical payment category | Unmapped category is safe. |
| `staff_associated_bill_count` | active bills with a staff identifier | Valid empty result: 0. |
| `staff_associated_revenue` | sum bill amounts with a staff identifier | Valid empty result: INR 0.00. |
| `staff_label_coverage_percent` | staff-associated bill count / active bill count × 100 | Valid empty result: 0.00. |

Service percentages are non-additive. No service or staff revenue allocation is inferred. Existing staff attribution supports one staff identifier per bill.

## Phase 3E RFM metrics

| ID | Formula | Missing handling |
| --- | --- | --- |
| `rfm_recency_days` | reporting date - latest active identified bill date | Empty population returns no customer rows. |
| `rfm_frequency` | active recorded bill count within observation window | Empty population returns no customer rows. |
| `rfm_monetary` | sum active recorded bill amounts within observation window | Empty population returns no customer rows. |
| `rfm_segment` | ordered transparent R/F/M conditions | Empty population returns no segment rows. |

RFM scoring uses deterministic distinct-value rank scores from 1–5. Lower recency is better. Tied values receive the same score. Constant distributions receive score 3. Segment rules are heuristic and not churn predictions.

## Phase 3F trend and anomaly metrics

| ID | Formula | Missing handling |
| --- | --- | --- |
| `daily_revenue_trend` | `SUM(bill_amount_inr) GROUP BY transaction_date` | Missing dates are valid zero revenue. |
| `rolling_average_revenue` | configurable trailing average including current period | Uses available periods when history is short. |
| `weekday_business_pattern` | weekday bill/revenue averages over calendar weekday occurrences | No-bill occurrences remain zero. |
| `median_mad_anomaly` | `abs(observed - prior_median) / prior_MAD` | Unavailable for insufficient history or zero MAD. |
| `hour_of_day_activity` | bill count/revenue grouped by Asia/Kolkata submission hour | Unavailable when no reliable timestamp exists. |

Anomalies use prior observations only and exclude the evaluated observation. They require investigation and are not evidence of fraud or misconduct. Hour-of-day uses form submission time, not service start/completion time.

## Phase 3G branch metrics

| ID | Formula | Missing handling |
| --- | --- | --- |
| `branch_revenue_contribution` | branch revenue / selected available branch revenue × 100 | Unavailable when no available branch revenue exists. |
| `branch_growth` | current branch revenue - previous comparable branch revenue | Percentage growth is null for zero previous revenue. |

Consolidated bill count and revenue sum available branch snapshots. A global distinct-customer count is unavailable because branch-scoped pseudonymous IDs are not globally comparable.

## API contract status

Phase 3H exposes aggregate analytics through a modular FastAPI router. It preserves exact Decimal strings, currency/timezone metadata, freshness metadata and safe error codes. It does not expose customer-level IDs or raw source labels.

## Phase 3I data-quality metrics

| Metric | Formula or source | Missing handling |
| --- | --- | --- |
| Issue count by category | `COUNT(data_quality_issues)` grouped by `issue_code` | Run-scoped; not added across runs. |
| Distinct affected transactions | `COUNT(DISTINCT transaction_id)` for a run/category | Null issue transaction IDs are excluded. |
| Affected eligible percentage | distinct affected active transactions / eligible active transactions × 100 | Null when no eligible transactions exist. |
| Identification coverage | identified active bills / eligible active bills × 100 | Null when no eligible transactions exist. |
| Missing section coverage | active bills with null/missing source section / eligible bills × 100 | Exact source label null is distinguished from unmapped label. |
| Missing staff coverage | active bills with no staff identifier/source / eligible bills × 100 | Valid zero where no missing attribution exists. |
| Missing service coverage | active bills with no `transaction_services` link / eligible bills × 100 | Valid zero where every bill has at least one link. |
| Unmapped catalogue label count | source label with no approved known mapping | Uses existing normalization rules. |
| Zero-value bills | active bills with `bill_amount_inr = 0.00` | Valid zero count. |
| Rejected rows | `COUNT(rejected_rows)` for a specific sync run | Run-scoped. |
| Quarantined rows | `sync_runs.rows_quarantined` for a specific sync run | Run-scoped. |
| Pending reconciliation reviews | `COUNT(sync_review_candidates WHERE status='pending')` | Branch-scoped. |

Observed snapshot diagnostics belong to `latest_observed_sync_run_id`. Applied diagnostics belong to `latest_applied_sync_run_id`. Historical counts sum records across runs and are not unique-current counts. An unavailable applied checkpoint makes applied coverage unavailable rather than zero.

## Current acceptance status

The current test inventory is 88 tests. The full isolated `stylora_iq_test` run completed with 88 passed, 0 failed and 0 skipped in 26.079 seconds. Synthetic integration fixtures cover active zero-value bills, unidentified-customer bills, multiple service links, inactive exclusion, valid checkpoints with no matching period, unavailable checkpoints, exact Decimal serialization, customer counts/coverage, MTD/YTD boundaries, period growth, breakdown reconciliation, all reporting granularities, customer retention, cohort boundaries, branch isolation, service combinations, payment status, staff attribution, RFM ties, constant distributions, future boundaries, trend rolling averages, anomaly spikes, zero variance, partial periods, hour-of-day behavior, multi-branch comparison, modular API contracts and run-scoped/historical data-quality populations.

## Reporting-period caveats

Range totals represent the exact requested inclusive dates. Period buckets represent calendar periods and may extend beyond the selected range at the first or last bucket; values in buckets are still restricted to requested dates. The previous-period helper returns the prior full aligned calendar bucket. Comparing a partial selected range to a previous partial period is not yet implemented.

No Phase 3C+ metric is defined here. In particular, no service attribution, product sales/consumption, profit, customer lifetime value, RFM, forecast, anomaly or cross-branch person metric may be inferred from these foundation metrics.
