# WM BUSINESS HUB — Source Mapping: รายการงานและรายรับรายจ่าย 2569

## Source
- Uploaded source: รายการงาน... PDF (178 pages), provided in the current conversation.
- Source type: PDF export/printout, not an editable workbook. The underlying sheet tabs, formulas, validation rules, hidden rows/columns, and Apps Script cannot be inspected from this PDF.
- Handling rule: read-only source. No source edits and no database writes have been performed.

## What the PDF contains (observed)
1. Monthly job/revenue register for 2026 (พ.ศ. 2569): status, date/time, customer/project description, total amount, paid amount, 3% withholding, outstanding amount, production cost, net profit.
2. Monthly summary tables for revenue years 2567, 2568, 2569 and a blank/zero 2570 section.
3. Monthly recurring expense schedules for 2569 and 2570, with payment date, expense description, amount and monthly total.
4. Other operational quota/usage rows (e.g. Pro quota remaining/used) appear in the early pages; semantics need owner confirmation before modeling.

## Proposed mapping to WM BUSINESS HUB
| Source concept | Proposed destination | Notes |
|---|---|---|
| Customer name / customer label | customers + customer_businesses | Preserve source text; normalize only in a separate field after review. |
| Job description | jobs.title / jobs.description | Keep original wording and project shorthand. |
| Status (CLOSED, WAITING, IN PROGRESS) | jobs.status | Preserve source value mapping; do not infer payment status from job status. |
| Date/time | jobs.created_at or source_date | Keep original source date separately; date may reflect intake time. |
| Total amount | quotations.total or job financial snapshot | Need confirm whether this means quoted total, invoice total, or booked revenue. |
| Paid amount | payments.amount | Only create payment rows when source supports payment date/amount. |
| 3% withholding | payment withholding field / separate tax-withheld ledger entry | Do not classify as VAT. Confirm accounting treatment. |
| Outstanding amount | derived balance from approved invoice/payment records | Keep source-reported balance for reconciliation; don't overwrite with computed value. |
| Production cost | job_items / expenses linked to job | Need preserve cost breakdown where available; do not assume one cost per job. |
| Net profit | derived reporting metric | Recompute only after source values are reconciled; retain source-reported profit for comparison. |
| Monthly revenue summary | reporting aggregates | Summary rows are not transactions and must not be imported as duplicate revenue. |
| Recurring personal/household expenses | separate personal_finance ledger or excluded from business P&L | Includes house installment, utilities, internet, Shopee, PCX installment, shares and other personal entries; owner classification required. |
| Quota / usage | resource_usage (provisional) | Meaning and units require confirmation. |

## Data quality / reconciliation flags from visible extracts
- Some monthly totals differ between detailed job pages and annual/monthly summary tables.
- September 2569 summary shows a reported outstanding balance of 30,000 while the monthly job list/summary columns need row-level reconciliation.
- October and November 2569 production-cost figures in one annual summary extract appear materially inconsistent with detailed monthly job rows. Do not import summary cost totals as authoritative until checked.
- Some records have zero-valued amounts and/or blank dates; preserve them as source records and flag for review rather than deleting.
- Some job rows contain shorthand codes (e.g. ST, VN, JF, NC, LB, AW, PW, MN, BC); keep these raw until a code dictionary is supplied.
- 3% withholding is present in some records and should remain distinct from VAT. Apply only where explicitly recorded.

## Safe import plan
1. Obtain the editable workbook (.xlsx) or read-only access to the source sheet to inspect all tabs, formulas, filters, validation, hidden ranges and scripts.
2. Extract PDF records into a staging dataset with source page, row label, raw text, parsed values and confidence flags.
3. Separate job transactions, payments, costs, monthly summaries, household expenses and quota usage.
4. Reconcile monthly totals against source summaries and flag differences; no automatic balancing or silent correction.
5. Have the owner approve the mapping and ambiguous classifications.
6. Run a dry-run import and produce counts, duplicate candidates, unmatched values and reconciliation report.
7. Back up the existing database and obtain approval before any production write.

## Explicit non-actions
- No SQL migration has been applied.
- No Render production deployment has been performed.
- No existing Google Sheet or Apps Script has been changed.
- No PDF summary totals have been treated as verified ledger balances.
