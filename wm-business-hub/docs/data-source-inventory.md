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
