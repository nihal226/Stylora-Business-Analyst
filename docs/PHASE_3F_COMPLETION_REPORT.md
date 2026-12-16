# STYLORA IQ Phase 3F Completion Report

**Status:** implemented and verified; Phase 3G is authorized to proceed.

## Delivered

- Daily, weekly and monthly recorded-revenue trends.
- Bill-count, average-bill-value and distinct-customer trends.
- Configurable trailing rolling averages.
- Period-over-period changes.
- Monthly contribution patterns.
- Day-of-week business patterns.
- Highest and lowest recorded activity days.
- Deterministic median/MAD anomaly detection.
- Structured insufficient-history and zero-MAD unavailable states.
- Asia/Kolkata hour-of-day bill/revenue activity using reliable `submitted_at`.
- Explicit peak-hour result and unavailable reason.

## Reporting semantics

- Daily series fills missing calendar dates with valid zero revenue and bill count.
- A no-bill date is not assumed to be a closed operating day.
- Weekly/monthly points expose partial-period flags.
- Rolling averages include the current period and use available history.
- Period changes compare selected and immediately preceding same-duration ranges.
- Anomaly baselines use prior observations only and exclude the observation being evaluated.
- Hour-of-day uses parsed form submission time, not service start/completion time.
- No salon opening hours are inferred.

## Anomaly method

The implementation uses median/MAD:

- Compute prior median baseline.
- Compute prior median absolute deviation.
- Calculate `abs(observed - baseline) / MAD`.
- Flag observations above the configurable threshold.
- Insufficient history returns `insufficient_history`.
- Zero MAD returns `zero_mad`.
- Detected anomalies are observations requiring investigation, not evidence of fraud or misconduct.

## Modified files

- `backend/src/stylora_iq/analytics/config.py`
- `backend/src/stylora_iq/analytics/metrics.py`
- `backend/src/stylora_iq/analytics/repository.py`
- `backend/src/stylora_iq/analytics/schemas.py`
- `backend/src/stylora_iq/analytics/service.py`
- `backend/src/stylora_iq/analytics/trends.py`
- `tests/test_analytics.py`
- `tests/test_db_integration.py`
- `README.md`
- `AGENTS.md`
- `docs/PROJECT_STATUS.md`
- `docs/PHASE_3_DESIGN.md`
- `docs/METRIC_DEFINITIONS.md`
- `docs/PHASE_3F_COMPLETION_REPORT.md`

## Test coverage

Added unit and PostgreSQL integration coverage for:

- Stable historical series.
- Synthetic spikes and drops.
- Zero variance.
- Insufficient history.
- Missing observations.
- Partial periods.
- Weekday normalization.
- Deterministic anomaly detection.
- Reliable and unavailable timestamp handling.
- No future-data leakage.
- Rolling average boundaries.
- Service demand trends.

The full isolated suite completed with:

- **81 tests discovered**
- **81 passed**
- **0 failed**
- **0 skipped**
- **22.321 seconds**

## Production verification

Read-only production reconciliation:

- Freshness available: `True`
- Applied checkpoint: `ef39e785-d4d1-4d76-9082-aab86337aaf0`
- Applied status: `no_change`
- Daily trend count: `348`
- Weekly trend count: `50`
- Monthly trend count: `12`
- Service-demand period rows: `12`
- Weekday pattern count: `7`
- Hourly analytics available: `True`
- Timestamp coverage count: `19,996`
- Peak hour: `18`
- Anomaly status count: `4`
- Detected anomaly records: `52`

The 19,996 timestamp-covered bills are consistent with the existing data-quality report that two active bills lack stored parsed submission timestamps.

## Limitations

- Hour-of-day uses form submission time, not service start/completion time.
- No salon opening hours are inferred.
- Anomaly records are investigation signals, not fraud or misconduct evidence.
- No future forecasting is performed.
- The source has no reliable immutable transaction timestamp beyond parsed submission time.
- No API, frontend, AI, forecasting or Docker work is included.
- Phase 3G is the next sequential subphase.
