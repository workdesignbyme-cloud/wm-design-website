# WM BUSINESS HUB — read-only readiness gate

This owner-operated foundation is **not a production integration**. The live
Google path is intentionally limited to metadata and a single bounded header
row on eligible sources; it never exports live rows, formulas, customer
history, payment records, credentials, or a raw workbook. There is no
database import, write API, or migration in this branch.

## Source scope

The existing registry contains four spreadsheet identities and four
inventory-only sources. An exact spreadsheet ID is necessary, but it does
not establish ownership of all its rows or tabs.

| Key | Readiness scope |
|---|---|
| jobs | Exact registered workbook/worksheet metadata only; must establish a separately verified WM-only source before raw use |
| customers | Exact registered workbook/worksheet metadata only; a search/lookup view is not an attested customer-history feed |
| ledger | Exact registered worksheet metadata; one bounded header row only |
| documents | Exact registered header worksheet metadata; one bounded header row only |
| line, billing, command_center, website | Inventory only; no fetching through this CLI |

MEMOIR, arbitrary workbook IDs, unknown/hidden/config/credential tabs and
formula-derived cross-business data are not valid WM sources. A successful
metadata check never grants a production role or permission to read a row.

## Read-only preflight

Python 3.10+. Install only the dependencies you need:

    python -m pip install 'google-auth[requests]>=2,<3' 'openpyxl>=3.1,<4'
    python -m unittest discover -s tests -v

The live preflight requires an explicitly supplied service account with
existing lawful Viewer access; no ambient credentials are used. Use a
private credential file and do not commit it to GitHub or replace existing
production keys.

    export GOOGLE_APPLICATION_CREDENTIALS=/private/readonly-service-account.json
    python source_audit.py google --source jobs --source customers --source ledger --source documents --confirm-wm-only

The request uses read-only Sheets OAuth scope and fixed-host GET requests.
The preflight checks exact returned workbook ID, unique registered worksheet
ID, visible sheet, expected source/header scope, grid bounds and the exact
returned range; no other worksheet is fetched. The status JSON contains
registry keys, counts and readiness only. It emits no source IDs, tab names,
header text, raw values, formulas, customer names or amounts. It creates no
snapshot. For jobs/customers it stops at metadata. For eligible ledger and
document sources a header mismatch is a review requirement, not permission
to guess fields. Any invalid/hidden/mismatched scope fails closed.

The previously available live full-workbook snapshot operation is blocked.
The current user's connected Sheets account can be used to validate exact
source metadata and bounded headers separately; that is not proof the
future runtime service account has authorization.

## Offline synthetic / operator-attested exports

Offline analysis does not contact Google or the network. It is permitted
only for an externally attested ledger or document export; jobs/customers
remain blocked until the WM-only source boundary is established. The
accepted offline sheet titles are limited to the exact ledger/header/items
scope already declared by this foundation. All other visible tabs are
skipped, as are hidden or credential-related tabs. An XLSX file alone cannot
prove its originating spreadsheet ID.

Create a private manifest (never commit it or its data):

    [{"key":"documents","spreadsheet_id":"<registered ID>","path":"/private/exports/WM-documents.xlsx"}]

Then run with an output directory that does not already exist:

    python source_audit.py offline --manifest /private/exports/manifest.json --out /private/backups/wm-audit --confirm-wm-only

Operator attestation is required: the file belongs to the declared source,
the permitted tabs are exclusively WM, and output storage is appropriate.
Snapshots contain original raw data and must stay out of Git working trees
and other shared destinations. The tool writes private directories (0700)
and files (0600 on supporting systems), SHA-256 hashes, and no overwrite of
previous backups. No financial values are corrected, no production records
or work identifiers are created or bound, and no private files are uploaded.
The optional preview contains provisional row locators, not immutable keys.

## Authorization and release gate

The role/business function is a small default-deny **policy foundation** for a
future authenticated adapter. The caller must supply actor identity from
verified server-side membership. It denies other businesses, raw LINE,
unknown sources and all writes. Accounting cannot read raw customer
histories. No new real team member or role has been assigned.

Before release:
1. Confirm a separately isolated, attested WM-only job and customer feed.
2. Confirm the actual team members, roles and exact permitted data.
3. Validate any future runtime identity's access and production API role
   enforcement, including child/junction records and cross-business tests.
4. Keep read-only staged until checks pass and the owner approves the release.

Do not deploy this branch or apply SQL migrations from this readiness task.

## Tests

Fifteen local test cases cover exact workbook identity, role/business
default-deny, no raw live reads, metadata-only mixed-source checks, bounded
ledger/document headers, unknown/hidden/changed/duplicate worksheet denial,
mismatched ranges, no header data emitted, synthetic spreadsheet mapping,
offline attestation, unknown offline tab exclusion and private output.
All tests are synthetic; no service account or live raw rows are used.
