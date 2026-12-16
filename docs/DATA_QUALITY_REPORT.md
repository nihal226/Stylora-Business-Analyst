# STYLORA IQ - PKPLY 2026 Data Quality and EDA Report

Generated: 2026-12-14  
Source: STYLORA - PKPLY, `Income` worksheet only  
Latest verified run: `ef39e785-d4d1-4d76-9082-aab86337aaf0` (`no_change`)  
Branch: PKPLY | Currency: INR | Business timezone: Asia/Kolkata

## Scope and method

Calculations are deterministic using Python `Decimal` and PostgreSQL aggregate queries. Each accepted transaction row counts as one bill. Revenue is summed once from active transaction rows, never from the one-to-many service-link table. Google Sheets access remains read-only. Customer names, mobile numbers, raw rows, credentials and tokens are not included.

The latest successful synchronization observed 50,702 source rows: 19,998 accepted, 30,636 before the pilot start date, 14 future-dated rows quarantined, and 54 rejected. The user reports the source monthly, payment and salon-section previews reconciled; this report independently rechecks those dimensions against the persisted snapshot and database.

## 1. Row reconciliation

| Measure | Rows |
| --- | ---: |
| Source transaction rows processed | 50,702 |
| Included in active pilot analytics | 19,998 |
| Excluded before 2026-01-01 | 30,636 |
| Future-dated and quarantined | 14 |
| Rejected for required date/amount validation | 54 |

Reconciliation: **50,702 = 19,998 + 30,636 + 14 + 54**. Future rows and rejected rows do not contribute to active financial analytics.

## 2-6. Transaction dates and recorded revenue

- Earliest active transaction date: **2026-01-01**
- Latest active transaction date: **2026-12-13**
- Active 2026 bills: **19,998**
- Recorded 2026 revenue: **INR 6,994,415.00**
- Average recorded bill value: **INR 349.76**
- Valid zero-value bills: **9**, retained with informational flags

### Monthly bills and recorded revenue

| Month | Bills | Revenue |
| --- | ---: | ---: |
| January | 1,658 | INR 657,777.00 |
| February | 1,394 | INR 432,442.00 |
| March | 1,826 | INR 576,618.00 |
| April | 1,850 | INR 609,932.00 |
| May | 1,728 | INR 564,295.00 |
| June | 1,376 | INR 437,826.00 |
| July | 1,692 | INR 503,130.00 |
| August | 2,159 | INR 874,219.00 |
| September | 1,766 | INR 597,738.00 |
| October | 1,828 | INR 685,014.00 |
| November | 1,860 | INR 694,764.00 |
| December | 861 | INR 360,660.00 |
| **Total** | **19,998** | **INR 6,994,415.00** |

Monthly bill counts and amounts both reconcile to the active transaction total.

## 7-10. Staff, service, payment and section summaries

- Distinct staff identifiers present on active bills: **56**. This counts identifiers observed in transaction history and does not imply 56 active employees.
- Distinct preserved service labels: **84**. No approved service catalogue mapping is inferred.
- Bills without any service link: **0**. Multiple services remain linked to one bill without multiplying revenue.

### Payment mode

| Group | Bills | Revenue |
| --- | ---: | ---: |
| Cash | 6,359 | INR 1,840,394.00 |
| GPay | 13,210 | INR 4,897,121.00 |
| Unmapped | 429 | INR 256,900.00 |
| **Total** | **19,998** | **INR 6,994,415.00** |

### Salon section

| Section | Bills | Revenue |
| --- | ---: | ---: |
| Gents | 10,840 | INR 2,759,454.00 |
| Women's | 4,277 | INR 2,564,224.00 |
| Unmapped | 1 | INR 3,300.00 |
| Missing | 4,880 | INR 1,667,437.00 |
| **Total** | **19,998** | **INR 6,994,415.00** |

Payment and section bill counts and amounts both reconcile to total recorded revenue.

## 11. Missing, invalid and unapproved values

Counts below describe the latest successful run. Rejected rows are represented as source-row issues with no transaction foreign key; missing customer or product information does not reject an otherwise valid bill.

| Field | Missing/invalid/unmapped observations |
| --- | ---: |
| Date | 17 rows missing transaction date; no unparseable-date rejection in this snapshot |
| Bill Amount | 13 missing; 37 invalid (including nonnumeric or otherwise invalid amounts) |
| Timestamp | 2 active bills have no stored parsed timestamp; 1 invalid timestamp flag was recorded |
| Customer Name | 1 missing |
| Mobile Number | 1 missing; 1,520 invalid |
| Gender | 0 missing in active bills |
| Staff Name | 0 missing in active bills |
| Service details (`Work Details [Row 1]`) | 0 active bills without a service link |
| Payment Mode | 0 missing; 429 unmapped |
| Service At | 4,880 missing; 1 unmapped |
| Product values | Excluded from analysis pending an approved catalogue |

Score, Work Details [Row 2], Remark, and unnamed columns remain disregarded. Product values are not treated as inventory consumption or proof of sale.

## 12. Data-quality flags

The latest successful run records **6,493 issue rows**. Issue codes are generated at most once per source row/type; rejected and quarantined rows have no transaction ID by design, so their affected source-row counts are shown.

| Flag type | Severity | Count | Affected rows/bills |
| --- | --- | ---: | ---: |
| Future transaction date | Warning | 14 | 14 quarantined source rows |
| Invalid bill amount | Critical | 37 | 37 rejected source rows |
| Invalid mobile number | Warning | 1,520 | 1,520 active bills |
| Invalid submission timestamp | Warning | 1 | 1 active bill |
| Missing bill amount | Critical | 13 | 13 rejected source rows |
| Missing customer name | Informational | 1 | 1 active bill |
| Missing mobile number | Warning | 1 | 1 active bill |
| Missing salon section | Warning | 4,880 | 4,880 active bills |
| Missing transaction date | Critical | 17 | 17 rejected source rows |
| Zero-value bill | Informational | 9 | 9 active bills |
| **Total flag rows** |  | **6,493** | Types overlap across source rows |

The latest successful synchronization ran twice with identical results. Issue and rejection records are intentionally historical and scoped to a `sync_run_id`: each successful snapshot has its own 6,493 issue rows and 54 rejection rows. The database therefore contains 19,479 quality-issue rows and 162 rejected-row records across the initial ingestion and two no-change runs. This records what each run observed; it is not a count of unique current issues. Failed runs in this history have no linked diagnostics because their transactions rolled back.

## 13. Potential duplicate transactions

There are **5 groups comprising 13 bills** with identical canonical non-sensitive source fingerprints, or **8 excess occurrences** beyond one row per group. These exact matches may be legitimate repeated bills. The synchronization system preserves occurrence multiplicity; it does not delete or merge them. Repeated visits and multiple services are not treated as duplicates on their own.

The two successful no-change syncs each reported 19,998 unchanged and **0 inserted**. Database uniqueness checks found zero duplicate active fingerprint-occurrence keys and zero duplicate service-link keys. Customer identities are unique by their branch-scoped primary key; 7,907 distinct pseudonymous IDs are present.

## 14. Rejected-row reasons

| Rejection reason | Rows |
| --- | ---: |
| Invalid bill amount | 37 |
| Missing transaction date only | 4 |
| Missing transaction date and bill amount | 13 |
| **Unique rejected rows** | **54** |

Missing customer identity, missing service detail, and unapproved product information do not by themselves reject a valid financial transaction.

## 15. Month, Date and Timestamp checks

For active bills, the persisted transaction date and Asia/Kolkata-local submission date compare as follows:

| Check | Bills |
| --- | ---: |
| Same local calendar date | 19,809 |
| Submission date after transaction date | 187 |
| Submission date before transaction date | 0 |
| Missing/unparsed timestamp | 2 |

Timestamp is Google Form submission time, not arrival or service completion time. Month values are not stored in the normalized transaction model, so the Month-column-to-Date consistency check cannot be independently refreshed from PostgreSQL. The previous source-level check found no mismatches, but that result is historical; refresh it from a new authenticated read-only source preview if needed.

## Phase 3I analytics state

The latest observed/applied run remains `ef39e785-d4d1-4d76-9082-aab86337aaf0`.

| Data-quality population | Current result |
| --- | ---: |
| Observed-snapshot quality issue observations | 6,493 |
| Distinct affected transactions | 6,147 |
| Observed-snapshot rejected rows | 54 |
| Observed-snapshot quarantined rows | 14 |
| Historical issue observations across successful runs | 19,479 |
| Historical rejected-row observations | 162 |
| Pending reconciliation reviews | 0 |
| Eligible active transactions | 19,998 |
| Distinct affected eligible transactions | 6,147 |
| Affected eligible percentage | 30.74% |
| Missing salon section | 4,880 |
| Unmapped salon section | 1 |
| Missing staff | 0 |
| Unmapped staff | 0 |
| Missing service | 0 |
| Unmapped service | 19,998 |
| Unmapped payment | 429 |
| Zero-value bills | 9 |

Historical issue/rejection values are run-scoped observations and must not be reported as unique current issues or rejected bills.

## Severity and limitations

- **Critical:** 54 rejected rows have missing/invalid required date or amount values, leaving revenue completeness for those rows unknown. Review source rows through the authorized sheet interface; this report does not expose them.
- **Warning:** 14 future rows are quarantined; invalid mobile numbers, missing/unmapped salon sections and unmapped payment modes affect identity or classification analysis. They do not remove valid bills from revenue.
- **Informational:** Missing customer name and zero-value bills are retained. Product values remain excluded until approved catalogue values exist.
- Source-row-level Month consistency and raw-column completeness cannot be reconstructed from the normalized database because those values are not persisted. The report contains only aggregates and safe issue codes.
- Revenue is recorded bill value, not profit, bank reconciliation, service-level pricing, or product consumption.
