# Architecture

## Pilot boundary

The first deployment target is the PKPLY branch only. The source is the existing STYLORA - PKPLY Google spreadsheet's `Income` worksheet. Local development uses user OAuth through a Desktop app client and requests only the Sheets `spreadsheets.readonly` scope. The user's Google account must have Viewer access to the spreadsheet.

## Phase 1 data path

```text
Google Sheets API (Income!A2:Q, unformatted values)
    -> header validation (row 2)
    -> deterministic parsing and date boundary (records from row 3, 2026-01-01 onward)
    -> sanitized preview counts
```

The spreadsheet locale is verified as `en_US`, and its timezone as `Asia/Calcutta`; the configured worksheet GID matches `Income`. Numeric date/time cells are parsed as Sheets serials, while text dates use locale-aware parsing and a fallback for day-first entries that are impossible in month-first order. The current command does not persist or schedule data. Customer name/mobile cells are used only transiently for missingness and keyed identity derivation. They are never returned by the parser or included in preview output. The spreadsheet's manually calculated first row and unrelated tabs are excluded.

## Planned application path

```text
Google Sheets API -> ingestion/validation -> PostgreSQL
    -> SQLAlchemy models and Alembic migrations
    -> FastAPI business metric endpoints
    -> React + Tailwind owner interface
```

PostgreSQL 19 is present locally. Database design and persistence belong to Phase 2, after the source shape is verified. Business metrics will use deterministic SQL and exact numeric currency values. Forecasting and AI are later phases; neither is a source of truth for calculations.

## Phase 3 analytics path

The analytics package extends the PostgreSQL read path with:

- reusable branch/date/granularity filters;
- repeatable-read read-only database connections;
- transaction-level and dimension-level SQL repositories;
- deterministic customer, RFM, trend, anomaly, branch and data-quality calculators;
- stable dataclass response contracts and fixed-point Decimal serialization;
- a modular FastAPI analytics router without full application integration.

Data-quality analytics separates current observed snapshot diagnostics, applied checkpoint diagnostics, historical run observations and unresolved reconciliation reviews. It does not alter sync-run or review state.

## Trust boundaries

- OAuth client JSON remains outside the repository; tokens are stored in Windows Credential Manager.
- Google user OAuth access is read-only, but the scope covers the user's accessible Sheets, not only this spreadsheet.
- The frontend will not receive Google credentials or raw mobile numbers.
- External AI services are not configured; raw customer information must not be sent to them.
