# Development plan

## Phase 1 — Data ingestion

- Configure read-only Google Sheets authentication for the PKPLY `Income` tab.
- Inspect the live header and formatted date/time values once credentials and Viewer access are configured.
- Validate headers, parse rows beginning at source row 3, apply the 2026-01-01 date boundary, and produce sanitized ingestion counts.
- Confirm live results with the owner before treating the source interpretation as validated.
- Durable incremental sync, correction handling, and database persistence depend on the Phase 2 schema and repository.

## Phase 2 — Data engineering and database

- Finalize PostgreSQL schema before database implementation.
- Implement SQLAlchemy models and Alembic migrations for the pilot only.
- Store source row identity and source fingerprints to upsert corrections and prevent repeat ingestion.
- Add reconciliation, data quality issue tracking, service catalogue, and approved product catalogue.
- Keep exact monetary values in decimal/numeric types.

## Later phases

Implement metric definitions and analytics before dashboards, automation, forecasting, or the AI assistant. Multi-branch support beyond schema design requires explicit approval.
