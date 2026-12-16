# STYLORA IQ development instructions

- Pilot only: branch PKPLY, Income worksheet, transaction dates from 2026-01-01.
- Google Sheets access must stay read-only. Never change the source workbook.
- Never log or print customer names, mobile numbers, secrets, or raw row contents.
- Use synthetic or anonymized data in tests.
- Treat the timestamp as form submission time, not service start/completion time.
- A bill is one transaction even if it lists multiple services; never duplicate its revenue.
- Product usage is not inventory consumption or evidence of a sale. Do not trust product values without an approved catalogue.
- Use Decimal for currency and Asia/Kolkata as the business timezone.
- Keep credentials in local ignored files or environment variables. Do not commit them.
- Do not add branches, paid integrations, or external deployment without explicit approval.
- Update docs/PROJECT_STATUS.md when a phase milestone changes.
- Use uv for Python dependencies and prefer small, phase-specific dependency sets.
- Phase 3A through Phase 3I are implemented and verified. Phase 3 is complete; do not begin Phase 4. Do not introduce frontend, AI, forecasting, Docker, production writes or schema/permission changes without a documented blocker.
- Analytics revenue and bill counts must aggregate transaction rows without joining one-to-many service links. Use SQL NUMERIC/Decimal and distinguish an unavailable applied checkpoint from a valid zero result.

## Phase 2 operating boundary

- Phase 2Câ€“2F has passed local and live PKPLY verification as of 2026-12-14. Keep production Sheets access read-only and do not repeat initial ingestion.
- Production continuous scheduling remains disabled. Do not install a background service or start Docker work. Phase 3A through Phase 3I are complete and verified. Wait for Phase 4 approval.
- The verified local pilot snapshot is 19,998 active bills and INR 6,994,415.00; two successive no-change runs inserted zero rows and preserved that revenue.
- Use `stylora_iq_test` for synthetic mutation, failure injection and scheduler integration tests. Verify its database name in test setup; never run destructive tests against `stylora_iq`.
- Keep synchronization diagnostics run-scoped. Repeated issues/rejections on successful snapshots are historical observations, not additional bills.
