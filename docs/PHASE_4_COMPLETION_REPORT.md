
# Phase 4 - Business Intelligence Dashboard

## 1. Objective

Provide a simple, responsive and user-friendly dashboard
for monitoring salon business performance and trends.

## 2. Implementation Status

| Phase | Description | Status |
| --- | --- | --- |
| 4A | Streamlit dashboard foundation | Implemented |
| 4B | Executive overview and revenue analytics | Implemented |
| 4C | Customer intelligence and RFM | Implemented |
| 4D | Service, staff and payment analytics | Implemented |
| 4E | Business trends and branch comparison | Implemented |
| 4F | Data quality and synchronization status | Implemented |
| 4G | Excel and CSV reports | Implemented |
| 4H | Testing and bug fixes | Regression suite passed |

## 3. Technology Stack

- Streamlit: dashboard interface.
- Plotly: interactive visualizations.
- Pandas: presentation and aggregate report tables.
- OpenPyXL: Excel workbook generation.
- SQLAlchemy: database access.
- PostgreSQL: persistent business data.
- uv: Python dependency management.

The dashboard directly consumes the existing Python
analytics service. A separate API server is not required.

## 4. Dashboard Pages

### Executive and Financial

- Executive Overview
- Revenue Analytics

### Customers and Segments

- Customer Intelligence
- RFM Segmentation

### Operations and Dimensions

- Service Analytics
- Staff Analytics
- Payment Analytics

### Trends and Branches

- Business Trends
- Branch Analytics

### Governance and Reports

- Data Quality
- Sync Status
- Aggregate Reports

## 5. Implemented Capabilities

- Global branch and date-range filters.
- Daily, weekly and monthly business trends.
- Revenue, bill count and average bill value.
- Customer retention and repeat-customer analytics.
- RFM customer segmentation.
- Service popularity and demand.
- Staff-associated business analytics.
- Payment distribution and trends.
- Weekday and submission-hour activity.
- Branch comparison and consolidated totals.
- Data quality and synchronization monitoring.
- Aggregate Excel and CSV downloads.
- Analytics caching and freshness indicators.

## 6. Bug Fixes

Payment and salon section classification now prioritize
canonical database labels and fall back to existing
source-label normalization when canonical IDs are absent.

Payment breakdowns, payment activity status and payment
period trends use the corrected classification.

No database migration or source spreadsheet modification
was required.

Date filters were confirmed by the user to be working
as intended.

Growth calculation changes were deferred by user decision.

Additional performance optimization was not required
because the existing dashboard was sufficiently responsive.

## 7. Verification

Regression test results dated 2026-12-17:

- Tests executed: 97
- Passed: 97
- Failed: 0
- Errors: 0
- Skipped: 0
- Execution time: 27.534 seconds

Existing analytics, database integration, ingestion,
OAuth, synchronization and dashboard tests passed.

The newly added pages and export utilities require
manual acceptance verification or additional targeted
automated tests.

## 8. Security and Privacy

- Dashboard is bound to localhost.
- Analytics database access remains read-only.
- Google Sheets access remains read-only.
- No customer names or phone numbers are exported.
- Individual customer pseudonyms remain internal.
- Spreadsheet formula injection protection is applied
  to exported text values.
- Credentials and environment secrets remain outside Git.

## 9. Known Limitations

- Only the PKPLY branch contains production data.
- Historical analytics begin on 2026-01-01.
- Comparisons extending before that date may have
  incomplete historical coverage.
- Submission-hour activity does not represent confirmed
  customer arrival times.
- Staff-associated revenue is not profit or commission.
- Service-level revenue allocation is unavailable.
- Continuous synchronization is not yet enabled.
- OAuth External Testing requires periodic reauthorization.
- Machine learning and advanced anomaly visualization
  are deferred.
- Service-by-section classification requires separate
  verification.

## 10. Running the Dashboard

From the project root:

```powershell
uv run streamlit run dashboard/app.py --server.address 127.0.0.1
```

## 11. Next Phase

Phase 5 - Automatic Google Sheets Synchronization.

The objective is to refresh the local PostgreSQL database
approximately every five minutes while the application
is running, using the existing synchronization engine.

Docker packaging and deployment remain deferred.
