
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

## AI Business Analyst

The AI Business Analyst allows users to ask business
questions in natural language and receive analytical
insights and practical recommendations.

### Prerequisites

- PostgreSQL must be running.
- Ollama must be installed and running.
- The qwen3.5:9b model must be available locally.
- STYLORA IQ must be configured correctly.

### Accessing the AI Business Analyst

1. Start STYLORA IQ:

       uv run python run_app.py

2. Open http://localhost:8501.
3. Select the required branch from the sidebar.
4. Select the reporting period.
5. Navigate to Artificial Intelligence.
6. Open AI Business Analyst.
7. Enter a business question.

### Example Questions

Revenue:
- How is the salon performing this month?
- Compare November revenue with the previous period.
- Which salon section contributes the most revenue?

Customers:
- What percentage of customers are repeat customers?
- How can we improve customer retention?

Services:
- Which services are most popular?
- Which service combinations are frequently purchased?

Staff:
- Summarize staff-associated business performance.

Trends:
- Which days have the highest recorded revenue?
- What are the major business trends?

Customer Segmentation:
- Explain the current RFM customer segments.
- Suggest ways to improve customer engagement.

### Conversation Management

The AI analyst supports follow-up questions within
the current conversation.

Use the Clear Conversation button to start a new
conversation.

Changing the reporting scope resets the conversation.

### Analysis Details

The analysis details section displays:

- Number of LLM calls.
- Number of analytics tool calls.
- Analytics tools used.
- Input and output token usage.
- Agent execution status.

### Response Time

The AI model runs locally on the host computer.

Response times depend on hardware, model loading,
question complexity and analytics execution time.

Complex questions may take several minutes.

### Troubleshooting

If the AI analyst fails to respond:

1. Confirm that Ollama is running.
2. Verify the installed model using:

       ollama list

3. Check local API connectivity using PowerShell:

       Invoke-RestMethod http://localhost:11434/api/tags

4. Confirm PostgreSQL is running.
5. Retry the question.

### Privacy and Data Handling

The AI analyst is configured to use local Ollama
inference rather than a cloud LLM API.

Analytics tools are designed to retrieve structured
business metrics through the existing read-only
analytics engine.

Avoid entering customer names, phone numbers,
passwords or other confidential information into
the chat interface.

An additional privacy review remains deferred.

### Important Limitations

AI-generated insights may contain inaccuracies.

Always verify important numerical claims using
the existing analytics dashboard.

Recorded revenue does not represent profit.

Staff-associated revenue does not independently
measure employee productivity.

AI recommendations should support business
decisions rather than replace human judgment.


### Multi-Branch Reporting

The Executive Overview supports two reporting scopes:

- All Branches: Consolidated performance across active branches.
- Selected Branch: Detailed analytics for the sidebar-selected branch.

The Branch Analytics page allows comparison of selected branches.

The Sync Status and Data Quality pages support consolidated
and individual branch views.

Manual synchronization applies to the selected branch.
The automatic scheduler processes all configured branches
every 20 hours while running.

Salon section charts are available for PKPLY.
Other branches display alternative business trends because
their source worksheets do not contain salon section data.


## Multi-Branch Operation

### All Branches Mode

Use the consolidated Overview page to monitor total
recorded revenue, bill counts, average bill value,
branch contributions and combined revenue trends.

### Selected Branch Mode

Select a branch from the sidebar to access detailed
revenue, customer, service, staff and trend analytics.

### AI Business Analyst

Choose All Branches for financial comparisons across
the business.

Choose Selected Branch for detailed branch-specific
analysis.

Changing the reporting scope resets the conversation.

Always verify AI-generated figures and recommendations
against the deterministic dashboard.

### Synchronization

Automatic synchronization processes all configured
branches sequentially every 20 hours after a cycle.

Use the Sync Status page to monitor branch-level
synchronization and manually refresh a selected branch.