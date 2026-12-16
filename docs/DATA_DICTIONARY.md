# Phase 1 data dictionary

Source: `STYLORA - PKPLY` → `Income`, row 2 headers, row 3 onward. The API request begins at `A2:Q`; row 1 is not read.

| Source | Treatment |
|---|---|
| Month (A) | Ignore; derive from validated Date in a later feature. |
| Date (B) | Read as an unformatted Sheets value; convert date serials from the Sheets epoch and parse text dates using the verified `en_US` locale (with day-first fallback when month-first is invalid). Retain rows on/after 2026-01-01. |
| Timestamp (C) | Read as a numeric Sheets date-time serial when stored as a date; optional submission time, never label as arrival/completion time. |
| Customer Name (D) | Transiently checked for missingness; never returned, logged, or persisted by the Phase 1 preview. |
| Mobile Number (E) | Transiently used to derive a keyed pseudonymous ID if a secret is configured; never returned or logged. |
| Gender (F) | Preserve as source text for later normalization. |
| Staff Name (G) | Preserve source text and derive a stable name-based staff key. |
| Work Details [Row 1] (H) | Split into service labels; each bill remains one transaction. |
| Bill Amount (I) | Read as an unformatted number or source text and parse to Decimal INR; invalid values exclude the row from valid-bill counts. |
| Payment Mode (J) | Basic deterministic label normalization. |
| Score (K) | Disregard. |
| Product Name (L) | Not interpreted until an approved catalogue is provided. |
| Service At (M) | Normalize common Gents/Womens labels; keep section separate from branch. |
| Unnamed (N), Remark (O), Work Details [Row 2] (P), Unnamed (Q) | Disregard. |

The preview returns row numbers, branch/date, pseudonymous customer ID, staff and service fields, exact bill amount, payment/section, and generic quality flags. It does not output customer names or mobile numbers.
