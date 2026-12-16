# STYLORA IQ Analytics API Contract

Phase 3H provides a modular FastAPI router only. It does not create a public application listener or full application integration.

## Router

```python
from stylora_iq.api import create_analytics_router

router = create_analytics_router()
```

The router prefix is `/analytics`.

## Common parameters

- `branch_id`: uppercase 2–32-character branch identifier.
- `start_date`: inclusive business date.
- `end_date`: inclusive business date.
- `granularity`: `day`, `week`, `month`, `quarter`, or `year`.
- `limit`: 1–1000 for bounded result lists.

## Endpoint inventory

| Route | Purpose |
| --- | --- |
| `GET /analytics/overview` | Complete analytics response |
| `GET /analytics/revenue` | Revenue analytics section |
| `GET /analytics/revenue/time-series` | Period buckets |
| `GET /analytics/revenue/mtd-ytd` | MTD/YTD values |
| `GET /analytics/revenue/comparison` | Previous-period comparison |
| `GET /analytics/revenue/daily` | Daily trend points |
| `GET /analytics/revenue/sections` | Salon-section breakdown |
| `GET /analytics/payments` | Payment analytics |
| `GET /analytics/customers` | Customer analytics |
| `GET /analytics/customers/retention` | Customer retention |
| `GET /analytics/customers/cohorts` | Cohort matrix |
| `GET /analytics/services` | Service analytics |
| `GET /analytics/staff` | Staff analytics |
| `GET /analytics/rfm` | RFM segment summaries |
| `GET /analytics/trends` | Trend analytics |
| `GET /analytics/anomalies` | Anomaly statuses and records |
| `GET /analytics/branches` | Explicit selected-branch comparison |
| `GET /analytics/freshness` | Applied checkpoint freshness |
| `GET /analytics/data-quality` | Run-scoped, applied, historical and current quality analytics |

## Response conventions

- Decimal values are fixed-point strings.
- Currency and timezone metadata are preserved.
- Freshness includes applied checkpoint status, time and age.
- Unavailable data is distinguished from valid zero results.
- Customer-level pseudonymous IDs are not emitted.
- Raw source labels and customer/mobile values are not emitted.
- Result lists are bounded by `limit`.

## Error conventions

Invalid branch/date/granularity inputs return:

```json
{
  "detail": {
    "error_code": "invalid_analytics_filter"
  }
}
```

Database query failures return status 503 with `analytics_query_failed`.

Data-quality route parameters include `branch_id`, `start_date`, `end_date` and optional `granularity`. It returns standardized issue categories, coverage percentages, observed/applied run snapshots, historical observation totals, latest success/failure and pending reconciliation reviews.

## Security and deployment boundary

No public network listener, authentication deployment or full application integration is introduced by Phase 3H. Full application integration and production authentication remain Phase 4 prerequisites.
