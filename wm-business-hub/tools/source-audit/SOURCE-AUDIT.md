# WM BUSINESS HUB — read-only data discovery & backup foundation

This is an executable, owner-operated **read-only** source audit tool. The
existing schema branch, live Google Sheets, Apps Script, Render and Business
Hub production remain untouched. No database import is implemented or authorized
by running the tool.

The authoritative scope is the user's eight sources recorded in the 14 Dec
conversation and the existing data-source inventory. The registry in
`source_audit.py` is deliberately restrictive:

| Source key | Scope |
|---|---|
| jobs | รายการงานและกำไร ปี 2569 |
| customers | ฐานข้อมูลและประวัติลูกค้า |
| ledger | บันทึกรายรับ–รายจ่าย |
| documents | ตั้งค่าเอกสารขายและใบเสร็จ |
| line | LINE OA — inventory only, no private chat access |
| billing | Existing Billing App — inventory only |
| command_center | Existing WM/EMY Command Center — inventory only |
| website | Existing WM website — inventory only |

**Explicitly excluded:** ค้นหารหัสงานผลิต MEMOIR and รายการงานทดลอง, and
any external workbook ID. No LINE_Leads or other historical source outside this
exact registry is fetched in this phase. The file names and tabs are not used to
authorize an arbitrary spreadsheet ID.

## Run locally

Python 3.10+. From `wm-business-hub/tools/source-audit/`:

```sh
python source_audit.py inventory
python -m pip install 'openpyxl>=3.1,<4'
python -m unittest discover -s tests -v
```

### Offline (no credential or network needed)

Obtain an authorized .xlsx export of each selected approved spreadsheet. Create
an **external private** manifest. Example (one source, replace the file path):

```json
[
  {
    "key": "jobs",
    "spreadsheet_id": "1Dl3Sa2AnQtreBTSE3lRg7l24IYGm9x319gC2noSAaz8",
    "path": "/private/exports/WM-jobs.xlsx"
  }
]
```

Then run, keeping all input/output outside Git repositories:

```sh
python source_audit.py offline --manifest /private/exports/manifest.json \
  --out /private/backups/wm-2026-12-23 --confirm-wm-only
```

An XLSX does not prove its originating Google spreadsheet ID. The report labels
this mode `operator_attested_export_not_verified_google_id`. The operator must
confirm the exported file belongs to the declared source. Files or tabs
identified as MEMOIR are rejected/skipped. Unknown headers are marked for review,
not assigned inferred columns.

### Live Google Sheets read-only mode

Requires deliberately supplied service account credentials with existing lawful
Viewer access to the selected exact WM worksheets. Do not replace existing
Render or production service account keys; a read-only account is preferable.
The tool requests the `spreadsheets.readonly` OAuth scope and uses GET only
against the fixed Google Sheets endpoint. No ambient credentials are used.
Never send credentials in chat or commit them to GitHub.

```sh
python -m pip install 'google-auth[requests]>=2,<3'
export GOOGLE_APPLICATION_CREDENTIALS=/private/readonly-service-account.json
python source_audit.py google --source jobs --source customers --source ledger \
  --source documents --out /private/backups/wm-google-2026-12-23 --confirm-wm-only
```

The tool checks the returned spreadsheet ID and approved worksheet ID before
reading rows. It refuses unknown sources and redirects. No live Google API
access was used in development; credential/access configuration remains to be
verified by the owner.

## Output and mapping safeguards

The output must be a **new private directory** outside a Git working tree,
parent directory already created. Files are 0600, directory 0700 on supporting
systems; permissions on other platforms should be checked by the operator.
The generated manifest contains SHA-256 hashes for integrity checking. Raw
snapshots contain customer and financial data; these must not be uploaded or
shared by default. Full-file encryption and external backup retention policy
are separate operator responsibilities.

- Each snapshot preserves visible permitted tab values and formulas, tab title,
  Google gid if known, source ID, and capture timestamp. Hidden tabs, config,
  settings, credential-related tabs and known MEMOIR names are metadata-only.
  The tool intentionally does **not** copy tokens or settings values.
- No formatting, charts, file attachments, revision history, Apps Script or full
  workbook binary is included. Formula and value API reads are sequential and
  not an atomic export; for exact backups preserve the authorized original XLSX
  separately. XLSX cached calculations may be stale or absent.
- Bounds (250,000 cells per tab/read; 2,000,000 per source across values/formulas)
  cause a clear refusal rather than silently truncating or pretending a partial
  snapshot is complete. No data are saved if source collection fails.
- Mapping uses explicit recognized header labels, avoids positional guesses,
  does not treat total or dashboard rows as job/finance records, and produces
  review counts for missing values, invalid amounts, balance discrepancies and
  duplicate slip refs. Raw job statuses/amounts are preserved. There is no
  automatic VAT, withholding, ledger or profit correction.
- Default mapping output includes only aggregate counts and matched column
  numbers. Optional `--include-records` creates a private row preview with
  source sheet/tab, row locator and original raw values. Row locators are
  provisional; they are not immutable IDs across sorting or sheet edits. Before
  a later migration, review sample mappings, develop durable row identifiers and
  deduplicate with human approval. No auto-link of customers or payments.

## Permissions foundation and production gate

`allowed(Actor(...), source, purpose)` is a small, default-deny policy for a
future authenticated server. It distinguishes summary, raw rows, inventory and
owner/admin backup. The caller of this function must supply the actor from
verified server-side membership, not a user-controlled role or business code.
It denies any non-WM business, MEMOIR, unknown source, raw LINE and all writes.
Accounting can inspect raw jobs/ledger/documents, not raw customer histories.
Designer/production/viewer roles are not granted financial raw access here.

The CLI itself relies on the local operator's OS permissions and explicitly
supplied Google Viewer credentials, not this future application-role policy.
It is **not a live authorization service**. Existing multi-business schema
still requires actual server authentication, role/membership enforcement,
PostgreSQL RLS including junction/child records, and tests for cross-tenant
isolation before a production API. The schema migration has not been run.
No existing records are changed by this branch.

## Verified locally

Six tests exercise the exact allowlist, explicit exclusions, default-deny
role/business separation, fake authenticated GET responses with identity
validation and config skipping, real synthetic XLSX parsing/attestation,
formula preservation, private output file permissions/hash manifest,
unknown headers, outstanding discrepancy and duplicate reference detection.
Tests contain only synthetic data.
