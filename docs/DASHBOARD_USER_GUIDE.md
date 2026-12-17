
# STYLORA IQ - Dashboard User Guide

## Starting the Application

Open a terminal in the project directory and run:

```powershell
uv run streamlit run dashboard/app.py --server.address 127.0.0.1
```

Open http://localhost:8501 in a browser.

## Using the Dashboard

1. Select the salon branch.
2. Select the desired date range.
3. Select the reporting granularity.
4. Navigate to the required analytics page.
5. Review the metrics, charts and tables.

## Available Analytics

- Executive Overview: overall business performance.
- Revenue: financial trends and comparisons.
- Customers: repeat customers and retention.
- RFM: customer segmentation.
- Services: service popularity and demand.
- Staff: staff-associated business activity.
- Payments: payment method distribution.
- Trends: daily, weekly and monthly patterns.
- Branches: branch performance comparison.
- Data Quality: missing and unmapped information.
- Sync Status: latest synchronization information.
- Reports: downloadable Excel and CSV reports.

## Downloading Reports

1. Open Aggregate Reports.
2. Select the required branch and date range.
3. Download the complete Excel workbook or select
   an individual report for CSV download.

## Data Freshness

The dashboard displays the latest successfully applied
database snapshot.

Automatic Google Sheets synchronization will be
introduced in Phase 5.

## Stopping the Application

Press Ctrl+C in the terminal running Streamlit.

## Privacy

The application is intended for authorized local use.
Do not expose the dashboard to the public internet.
Business reports should be shared only with authorized
recipients.
