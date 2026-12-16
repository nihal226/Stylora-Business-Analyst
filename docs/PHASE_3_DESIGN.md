# Phase 3 — Business Analytics and Intelligence Design

## Approval boundary

Phase 3A provides the deterministic, read-only analytics foundation. Phase 3B adds revenue and financial analytics on that foundation. Neither stage implements a web API, dashboard, machine learning, an LLM, forecasting, Docker, or business-data writes. Later work requires separate approval. The PostgreSQL applied checkpoint is the source of truth; live Sheets ingestion remains an upstream process.

## Phase map

| Stage | Scope | Status |
| --- | --- | --- |
| 3A | Analytics package, filters, metric definitions, query and response contracts | Formally approved complete |
| 3B | Revenue and financial analytics | Formally approved complete |
| 3C | Customer analytics and retention | Implemented and verified |
| 3D | Service, payment and staff analytics | Implemented and verified |
| 3E | RFM segmentation | Implemented and verified |
| 3F | Trend and anomaly analysis | Implemented and verified |
| 3G | Branch analytics and comparison | Implemented and verified |
| 3H | Modular analytics API router | Implemented and verified |
| 3I | Data quality, final acceptance/performance validation and documentation | Implemented and verified |

## Phase 3A layout and responsibility

`backend/src/stylora_iq/analytics/` contains independent configuration, validated filters, calendar-period utilities, repository queries, service orchestration, safe errors, metric definitions and response dataclasses. It depends on the existing SQLAlchemy models and loopback-only application engine. It does not load OAuth settings or introduce dependencies.

The repository accepts a SQLAlchemy connection so callers can hold one database snapshot. Production service reads use PostgreSQL `REPEATABLE READ` plus `SET TRANSACTION READ ONLY`, looking up the branch's `latest_applied_sync_run_id` and aggregating within the same transaction. A missing/unusable applied checkpoint returns `freshness.available=false` and null totals. A valid checkpoint with no matching rows returns zero counts/revenue, with average and coverage null because their denominator is zero.

## Filters and time semantics

Requests specify an uppercase branch identifier, inclusive start/end business dates, and one of `day`, `week`, `month`, `quarter`, or `year`. Dates before the configured data start date (2026-01-01 by default) are rejected. Calendar buckets are aligned to local business dates: weeks start Monday; quarters start Jan/Apr/Jul/Oct. Bucket endpoints are represented as half-open ranges. Previous-period utilities return the immediately preceding full calendar bucket; partial-range comparisons must be explicitly designed by a later stage.

Transaction dates are already stored as business `DATE` values and use the branch's configured timezone metadata (PKPLY: `Asia/Kolkata`). Timestamps, where used by ingestion, represent form submission time rather than service completion. Reporting never reinterprets a transaction date as an instant.

## Query rules

- Restrict every query by branch, active status and inclusive transaction-date range.
- Count and sum directly from `transactions`; do not join one-to-many service links into bill totals.
- Use PostgreSQL `NUMERIC(12,2)` and Python `Decimal`; JSON-ready responses encode amounts as fixed-point strings.
- Calculate distinct customers on the full requested range; bucket distinct counts are non-additive.
- Exclude null customer identities from distinct counts, but include those bills and their revenue everywhere else.
- Keep pseudonymous customer identifiers branch scoped. Never emit identities in analytics responses.
- Do not infer profit, visits, service-level revenue, inventory usage or product sales from bill data.
- Freshness is based on the applied run, not the last attempted/observed run.

## Phase 3A response contract

`AnalyticsResponse` includes branch, currency, business timezone, granularity, requested range, generation timestamp, freshness metadata, optional range totals, and ordered period buckets. `DataFreshness` gives availability, a safe reason code, applied run identifier/status/time and age. The pure dataclass `to_dict()` serializer preserves Decimal values as exact strings. Safe exceptions expose stable codes only; SQLAlchemy errors are not re-raised with driver messages or bound parameters.

## Implemented metrics

The Phase 3A foundation metrics and Phase 3B revenue metrics, including formulas, filters, null rules and limitations, are maintained in [METRIC_DEFINITIONS.md](METRIC_DEFINITIONS.md) and `analytics.metrics.METRIC_DEFINITIONS`. Future metrics must be defined there before exposure.

## Privacy, security and operating boundaries

Analytics is read-only and uses the existing least-privilege runtime identity. No migration, permission change, credential access, OAuth call, source-sheet mutation, scheduler start or production write is part of Phase 3A. Logs and responses must not contain names, mobile numbers, raw source rows, tokens, connection strings, SQL parameters or fingerprints. Synthetic integration data is restricted to `stylora_iq_test` and rolled back.

## Validation plan

Phase 3A checks filter validation, timezone-to-business-date conversion, period boundaries, previous-period behavior, Decimal output and empty-vs-unavailable semantics. PostgreSQL integration tests use synthetic bills with multiple services, active zero values, unidentified customers and inactive rows to prove bill revenue is counted once and inactive data is excluded. A separate integration case verifies a valid applied checkpoint with no matching period returns zero totals, while a missing checkpoint returns unavailable data.

Phase 3B checks MTD/YTD boundaries, same-duration previous-period comparison, zero previous-period handling, Decimal growth, average daily revenue, best/worst reporting days, identified-customer revenue/spending, section/payment breakdown reconciliation, all five granularity buckets and inactive/missing-identity behavior.

Phase 3C checks customer overview, first-observed/returning activity, frequency distribution, recency and intervals, period retention, configurable inactivity classifications, cohort boundaries, future cohort availability, inactive/missing identity handling and branch isolation.

Phase 3D checks service occurrence/distinct-bill counts, repeated service labels, unmapped and missing services, single/multi-service bills, service combinations and section/period demand. Payment checks cover category trends, contribution, average bill value and missing/unmapped/other statuses. Staff checks cover mapped/missing/unmapped attribution, staff-associated revenue/bills, customer counts, service occurrence demand and period trends.

Phase 3E checks empty and small populations, constant distributions, tied RFM values, future reporting boundaries, unidentified/inactive exclusions, deterministic scoring, segment exclusivity and revenue reconciliation.

Phase 3F checks stable and spiked series, zero variance, insufficient history, missing observations, partial periods, weekday normalization, deterministic anomaly detection, reliable/unavailable timestamp handling and no future-data leakage.

Phase 3G checks single-branch reporting, synthetic multiple branches, cross-branch isolation, branch filtering, consolidated reconciliation, missing branch data, unequal historical coverage and empty branch periods.

Phase 3H checks valid and invalid requests, date/branch/granularity validation, empty/unavailable responses, Decimal serialization, safe error responses, result-size limits, read-only database behavior and sensitive-information leakage.

The current test inventory is 86 tests. The full isolated `stylora_iq_test` run completed with 86 passed, 0 failed and 0 skipped in 38.422 seconds. Production validation remains aggregate-only and read-only: checkpoint, counts, Decimal totals and slice reconciliation. Phase 3I work is authorized by completing Phase 3H checks.

## Phase 3B revenue responsibilities

Phase 3B extends `AnalyticsResponse` with a `revenue` section while preserving the Phase 3A `totals` and `buckets` contracts. It uses the existing repository connection and applied checkpoint. MTD and YTD are calculated through the requested end date; previous-period comparison uses the immediately preceding range with the same inclusive duration. A zero previous-period revenue yields valid absolute growth and a null percentage growth.

Average daily revenue divides requested-range revenue by inclusive calendar days. Best and worst reporting days are selected only from dates containing active bills; zero-bill dates are not assumed to be operating or closed days. Section and payment breakdowns use approved catalogue labels with a safe `Unmapped` category and reconcile to overall revenue.

## Phase 3C customer responsibilities

Phase 3C adds a `customers` response section. It uses only identified pseudonymous customer IDs internally and emits aggregate counts, rates, dates and revenues. First-observed means the first observed activity in the available database history, not a verified first-ever salon visit. Repeat-customer count is based on more than one recorded bill; it is not a physical-visit count.

Period retention uses the immediately preceding same-duration period as its denominator. Monthly cohorts use first-observed month and a configurable future horizon. Future cells are unavailable; observed cells with zero returning customers are valid zero results.

## Phase 3D dimension responsibilities

Phase 3D adds `services`, `payments` and `staff` response sections. Service analytics counts occurrence rows and distinct bills, but never allocates bill revenue across services. Payment analytics reuses Phase 3B breakdown and adds period trends and status categories. Staff analytics uses one existing staff identifier per bill, so no multi-staff additive revenue is inferred.

## Phase 3E RFM responsibilities

Phase 3E adds an `rfm` response section. Recency is calendar days from reporting date to latest observed active bill. Frequency is active recorded bill count within the observation window. Monetary is Decimal recorded revenue within the window. Identified customers only are eligible.

Scoring uses deterministic distinct-value ranks. Lower recency receives a higher score; higher frequency and monetary receive higher scores. Tied values receive the same score. Constant distributions receive score 3. Segment rules are ordered, mutually exclusive and collectively exhaustive. Segments are heuristic classifications, not confirmed churn predictions.

## Phase 3F trend responsibilities

Phase 3F adds a `trends` response section. Daily, weekly and monthly trend points include rolling averages and partial-period indicators. Period changes compare the selected range to the immediately preceding same-duration range.

Anomaly detection uses prior observations only and a transparent median/MAD method. Insufficient history and zero MAD are explicit unavailable states. Anomalies require investigation and are not evidence of fraud or misconduct.

Hour-of-day analytics use parsed Asia/Kolkata form submission timestamps only. No salon opening hours or service completion times are inferred.

## Phase 3G branch responsibilities

Phase 3G adds `get_branch_comparison()` with explicit selected branch IDs. Each branch is evaluated with its own applied checkpoint and branch-scoped customer/service data. Consolidated financial totals sum available branch rows. A global distinct-customer count is intentionally unavailable because branch-scoped customer IDs are not globally comparable.

## Phase 3H API responsibilities

Phase 3H provides a modular `APIRouter` only. It reuses existing analytics services and does not duplicate business calculations. It does not create a public application listener, authentication deployment or frontend. Full application integration remains in Phase 4.

## Limitations carried forward

No API or user interface exists. There is no approved product catalogue or evidence for service-level price allocation. HMAC customer IDs do not support cross-branch identity matching. The worksheet has no immutable source transaction ID, so analytics relies on the already reconciled and applied business snapshot. Freshness measures applied-run completion time and should not be interpreted as source edit time.
