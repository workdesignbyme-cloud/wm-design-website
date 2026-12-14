# Existing Data Sources — WM BUSINESS HUB

## Confirmed from the user's existing project files

### 1. Google Sheet: งานเข้า 2026
- Identified in the existing WM Design finance/dashboard project notes as the existing business-data sheet.
- Preserve it as the current source of truth during discovery.
- Do not overwrite, rename, restructure, or import into a new destination until the live sheet and its tabs/columns have been inspected and backed up.
- The project notes explicitly recommend retaining it and connecting it later.

### 2. Google Sheet: LINE_Leads
- Existing spreadsheet ID: `10qPeBEzVye8cc5o9j6YMD9AEai8bS7qsyUuu3Y_rdfU`
- Tab: `LINE_Leads`
- Existing integration notes describe structured lead-event logging with timestamp, source, pseudonymous customer key, intent, service category, lead stage, message type, image received, message summary, AI reply sent, and portfolio requested.
- The sheet has not been accessed or modified as part of this foundation work.

## Explicit exclusions — not WM Design data sources

The following Google Sheets belong to external work intake for the MEMOIR shop and must be excluded from WM Design CRM, job costing, revenue, expense, customer, and profitability imports or reports:

- `ค้นหารหัสงานผลิต MEMOIR` — MEMOIR shop's external-work production code and pricing lookup.
- `รายการงานทดลอง` — MEMOIR shop's external-work intake/test job list.

Do not connect, sync, migrate, aggregate, or use either source for WM Design reporting. Keep the original Google Sheets intact; this exclusion applies to the WM BUSINESS HUB source map only. If a future multi-business module is created for MEMOIR, handle it as a separate business with separate permissions and reporting, never as WM Design data.

## Access limitation
The current session has no connected Google Sheets connector. The Library contains project notes and exported workbooks, but those do not grant live access to the Google Sheets documents. Before building a live sync, obtain an authorized Google Sheets connection or a current export and inspect the actual tabs, headers, formulas, and existing Apps Script.

## Migration safeguards
- Read-only discovery first.
- Export and preserve a backup.
- Map existing columns to the new normalized schema.
- Preserve original row identifiers and timestamps where available.
- Deduplicate imports with stable source keys.
- Run a dry-run comparison before any write.
- Never overwrite the existing sheet as part of the initial rollout.


## Owner-confirmed WM Design source systems — 14 Dec 2026

The owner explicitly identified the following as the valid WM Design systems and working references. These are the authoritative source list for the WM Design scope. The two MEMOIR external-work sheets listed above remain excluded.

### Core Google Sheets
1. **รายการงานและกำไร ปี 2569 | WM Design**
   - URL: https://docs.google.com/spreadsheets/d/1Dl3Sa2AnQtreBTSE3lRg7l24IYGm9x319gC2noSAaz8/edit?gid=374013190#gid=374013190
   - Spreadsheet ID: `1Dl3Sa2AnQtreBTSE3lRg7l24IYGm9x319gC2noSAaz8`
   - Browser inspection confirmed a large workbook with 45 visible tabs, including งานเข้า-ออก WM Design, งานเข้า 2024/2025/2026, รายการงานและกำไร, บันทึกต้นทุน, บันทึกรายการ (Data Entry), สรุปผล (Summary & P&L), สรุปรายได้ประจำปี, ข้อมูลลูกค้า, รายจ่ายอื่นๆ, and price-reference tabs. The workbook also contains historical and project-specific tabs; inspect and classify each before importing.
2. **ฐานข้อมูลและประวัติลูกค้า | WM Design**
   - URL: https://docs.google.com/spreadsheets/d/1vCzOike8NEq7ZQtlE8XSLA9Q7_9-pNe48Emb0bud-Mk/edit?gid=74508601#gid=74508601
   - Spreadsheet ID: `1vCzOike8NEq7ZQtlE8XSLA9Q7_9-pNe48Emb0bud-Mk`
   - Browser inspection confirmed 27 visible tabs, including ค้นหาลูกค้า, ค้นหาลูกค้าและราคา, ทะเบียนเรตราคา, ประวัติรวม, แหล่งข้อมูล, and ต้นทาง 01–23. Treat the source tabs and lookup/aggregation tabs distinctly; inspect formulas and source lineage before migration.
3. **บันทึกรายรับ–รายจ่าย | WM Design**
   - URL: https://docs.google.com/spreadsheets/d/165IEyKa_GLV914KWqrycTr17H7ybFBHdbBMnv__XRT8/edit?gid=0#gid=0
   - Spreadsheet ID: `165IEyKa_GLV914KWqrycTr17H7ybFBHdbBMnv__XRT8`
   - Browser inspection confirmed the workbook title and two visible tabs: ชีต1 and ตาราง Pivot 1. Detailed rows and formulas still require inspection.
4. **ตั้งค่าเอกสารขายและใบเสร็จ | WM Design**
   - URL: https://docs.google.com/spreadsheets/d/1nWYLTLKxXcWO4XOp9ZIJVxu9P5hu0-pwor_iLDhfab0/edit?gid=0#gid=0
   - Spreadsheet ID: `1nWYLTLKxXcWO4XOp9ZIJVxu9P5hu0-pwor_iLDhfab0`
   - Browser inspection confirmed four visible tabs: `DocHeader`, `DocItems`, `Settings`, `LineConfig`. Field definitions, formulas, and the actual Apps Script source are not yet verified.

### Connected operational systems
5. **LINE Official Account / LINE chat**
   - URL: https://chat.line.biz/U0b546bbf37c5d8be97f1e4af57069c7c/
   - Use as an operational conversation source only within the account's authorized access. Do not assume that all chat history, attachments, or private user data can be ingested automatically.
6. **Work Design - Billing System (Google Apps Script web app)**
   - URL: https://script.google.com/macros/s/AKfycbwJHQXVgI69F_FU1X0VD1BOtnhf3CftmpG6uvJRCrTTV2jyZ-eGZvcAocGUCOoXky9s/exec
   - The deployed page title was visible in the browser, but its Apps Script source code and deployment settings have not yet been inspected. Do not infer its internal implementation from the URL or title.
7. **WM AI COMMAND CENTER (Render)**
   - URL: https://wm-ai-command-center.onrender.com/
   - Browser inspection showed the dashboard interface, login prompt, channel sections, LINE Relay status, and notification/Push controls. The visible dashboard showed zero received events at inspection time. This does not prove that no data exists elsewhere.
8. **WM Design website**
   - URL: https://workdesignbyme-cloud.github.io/wm-design-website/?utm_source=chatgpt.com
   - Browser inspection confirmed the public website content and service/portfolio navigation. Keep this public website separate from the business-data backend.

### Inspection status and handling rules
- The four Google Sheets and the listed web systems above were visible in the connected browser under the WM Design Google account at inspection time.
- Browser extraction exposed workbook titles, some sheet/tab names, and limited selected-cell/context data. It did **not** provide a complete export of every row, formula, attachment, chat, or Apps Script source. Therefore this inventory records verified source identities and partial structure, not a claim that all underlying records have already been copied or fully archived.
- Preserve each source unchanged. Before migration, obtain full exports/backups, inspect all tabs/headers/formulas and scripts, map provenance, reconcile duplicates, and run a dry run.
- Treat financial and customer data as confidential. Keep secrets, access tokens, and passwords out of this repository.
- Maintain the previously established finance rules: VAT is included only when explicitly specified; do not infer payment status from job status; keep personal/household expenses separate from WM Design business P&L.
