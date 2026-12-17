# STYLORA IQ — Revised Phase 4 Design Specification (Streamlit Business Dashboard)

Status: Approved for Phase 4A–4H implementation on branch `phase-4-dashboard`.
Baseline checkpoint: `v0.3.0` (`705330f`), 16-table `stylora` schema (`d38f8db4f7f4`), 88 passing automated tests.

> Note: The earlier React/TypeScript Phase 4 plan was cancelled. STYLORA IQ uses a pure-Python Streamlit dashboard directly reusing the verified `stylora_iq.analytics` service layer, preserving the existing modular FastAPI router (`stylora_iq.api`) for future integrations.

## 1. Scope and Objectives

Build a local, read-only, responsive, multi-page Streamlit business intelligence dashboard for a salon franchise owner, grounded strictly in STYLORA IQ's deterministic `Decimal` / PostgreSQL `NUMERIC(12,2)` analytics engine, without duplicating metric calculations or exposing customer PII/pseudonyms.

### Subphase Plan (Phase 4A–4H)

| Subphase | Scope |
| --- | --- |
| **4A** | Streamlit foundation: `dashboard/` package, `st.navigation` multipage entrypoint, localhost-only `.streamlit/config.toml`, global branch/date/preset filters, theme/CSS, reusable KPI/chart/table/state/tooltip/freshness components, `Decimal` formatting, `uv` dependencies |
| **4B** | Executive Overview & Revenue pages (KPIs, MTD/YTD, growth, monthly/granular trends, payment & section breakdowns, best/worst days, identified vs. unidentified revenue, INR formatting) |
| **4C** | Customer Analytics & RFM Segmentation pages (first-observed vs. returning, repeat vs. single-bill, frequency distribution, intervals, retention, cohort heatmap, 8 heuristic RFM segments with explicit caveats) |
| **4D** | Service, Staff & Payment Analytics pages (occurrences vs. distinct bills, combinations, single/multi-service bills, section demand, catalogue status; staff-associated metrics; payment trends/statuses; strict non-additive rules) |
| **4E** | Trends, Anomalies & Branch Analytics pages (daily/weekly/monthly rolling trends, weekday patterns, median/MAD anomalies, submission-hour activity with semantics caveat, single-branch PKPLY state & multi-branch comparison) |
| **4F** | Data Quality & Synchronization Monitoring pages (observed vs. applied vs. historical vs. pending review separation; read-only sync status, freshness, duration, sanitized failure codes, scheduler-disabled indicator) |
| **4G** | Aggregate Reports (CSV, XLSX via `openpyxl`, print-friendly HTML/report view with spreadsheet formula-injection protection), checkpoint-aware bounded Streamlit caching, backend query/section optimization with cold/warm benchmarks, localhost trust-boundary security |
| **4H** | Full-stack verification: all 88 existing tests + new unit, AppTest, export, cache, privacy, and isolated `stylora_iq_test` integration tests; `uv run streamlit` startup check; compilation, lock, encoding, and whitespace verification; complete documentation suite |

## 2. Architecture & Component Boundaries

```text
PostgreSQL 19.0 (127.0.0.1:5432, stylora_iq / stylora_iq_test)
   │  Least-privilege role: stylora_iq_app
   │  Transaction mode: REPEATABLE READ + SET TRANSACTION READ ONLY
   ▼
stylora_iq.analytics (Authoritative Business Logic)
   ├── AnalyticsService (section-scoped & composite methods)
   ├── AnalyticsRepository (SQLAlchemy Core aggregations)
   ├── Pure Calculators: customer.py, dimensions.py, rfm.py, trends.py, metrics.py
   └── Schemas & Filters: frozen dataclasses, Decimal precision
   ▲
   ├── stylora_iq.api.router (Existing modular FastAPI APIRouter retained for future API use)
   └── dashboard/ (Streamlit Multipage UI)
         ├── app.py (st.navigation entry point, shared sidebar filters & freshness banner)
         ├── config.py (dashboard settings, date presets, branch target)
         ├── data_access.py (checkpoint-aware @st.cache_data wrappers & read-only status queries)
         ├── formatting.py (Decimal-safe INR formatting, null/unavailable labels)
         ├── exports.py (sanitized CSV, XLSX, print-friendly aggregate reports)
         ├── components/ (kpi, charts, tables, filters, states)
         └── pages/ (12 multipage modules covering 4B–4G)
```

### Key Architectural Rules

1. **No Duplicated Business Logic:** Dashboard pages only invoke `dashboard.data_access` (which delegates to `AnalyticsService` and read-only sync metadata queries) and `METRIC_DEFINITIONS` for tooltips.
2. **Exact Decimal & Unavailable Semantics:** Monetary and percentage calculations remain `Decimal` in Python/SQL; `None` (unavailable checkpoint, zero previous revenue, insufficient anomaly history, zero MAD) is rendered explicitly as `Unavailable` with its reason code, never coerced to `0`.
3. **Zero PII Exposure:** `customer_id` (`cust_*`), customer names, mobile numbers, raw rejected rows, OAuth tokens, and database passwords are never queried for display, cached in Streamlit UI payloads, or exported.
4. **Read-Only Production Posture:** Dashboard startup and navigation never trigger migrations, Google Sheets sync, continuous scheduling, or production writes.
5. **Localhost Binding & Trust Boundary:** `.streamlit/config.toml` binds strictly to `127.0.0.1` (`headless = true`, `gatherUsageStats = false`). Access relies on the local Windows user session trust boundary; LAN/internet exposure is disabled unless separate authentication and TLS are approved and deployed.

## 3. Performance & Caching Design (Phase 4G)

1. **Backend Section-Scoped Queries:** Add lightweight section-scoped service methods (`get_overview_summary`, `get_revenue_report`, `get_customer_report`, `get_service_report`, `get_payment_report`, `get_staff_report`, `get_rfm_report`, `get_trend_report`, `get_freshness`) alongside `get_report()` so individual dashboard pages avoid computing all 7+ analytics sections simultaneously, and remove redundant queries inside `get_report()`.
2. **Checkpoint-Aware Bounded Caching:**
   - First perform a lightweight read of `(branch_id, latest_applied_sync_run_id, applied_status, applied_finished_at)` (never long-cached).
   - Pass `applied_sync_run_id` into `@st.cache_data(ttl=300, max_entries=128)` keys alongside `(database_target, branch_id, start_date, end_date, granularity, auth_scope)`.
   - Any newly applied sync run immediately invalidates cached analytics via the changed checkpoint UUID.

## 4. Testing & Verification Strategy (Phase 4H)

- **Existing Regression Suite:** All 88 existing backend tests (`tests/test_*.py`).
- **New Dashboard & Backend Tests:**
  - `dashboard` formatting, formula-injection sanitization, CSV/XLSX export structure, and PII-exclusion tests.
  - `streamlit.testing.v1.AppTest` tests across multipage views using synthetic `AnalyticsService` / `FakeService` data (testing KPI rendering, filter changes, empty/unavailable/error states, exports).
  - Cache-key isolation and checkpoint-invalidation tests.
  - Read-only / section-scoped `AnalyticsService` parity tests against `get_report()` (plus isolated `stylora_iq_test` verification where DB tests are enabled).
- **Build & Repo Hygiene:** `py_compile`, `uv lock --check --offline`, UTF-8 verification, `git diff --check`, and secret-pattern checks.
