# EMY — ฐานข้อมูลร่วมของ 11 โมดูล

This change does not modify the current Render service, existing login, LINE relay,
push notifications, Sheets, Billing, or ExpenseBot. It adds one new table
(`emy_org_records`) and authenticated APIs for the organizational workspace.

## Activation and rollout (not yet deployed)

1. Back up the existing browser data from each device using **สำรองข้อมูลจากเครื่องนี้**.
2. Review the shared-access model. Login still uses the app's existing shared
   dashboard password; everybody who knows it can see all 11 modules, including
   HR/recruitment. Do not use this for restricted HR or other confidential employee
   records until separate account roles/access controls are approved and built.
3. In Render for the existing `wm-ai-command-center` service, add
   `DATABASE_URL` securely using the existing Neon project's PostgreSQL connection
   string (TLS enabled, preferably the pooled endpoint for serverless PostgreSQL).
   Do not include credentials in GitHub, chat messages, screenshots or logs.
   Keep the existing Render settings and credentials.
4. Deploy a reviewed commit to the existing branch only after verifying the
   connection in a test environment. No URL change is required.
5. Sign in to the app from two devices. Check the workspace status reports
   **เชื่อมต่อฐานข้อมูลกลางแล้ว**. Create one non-sensitive test record on device
   A, refresh on device B, and verify that both show the same record.
6. If local data exists, select **นำข้อมูลเดิมจากเครื่องนี้เข้า** and approve the
   visible prompt. Keep the JSON backup. The import never overwrites records
   or deletes the browser data. Repeating imports cannot duplicate a record
   with the same module/id; conflicting or previously deleted records are
   skipped and reported. Data from different historic devices can still have
   distinct IDs for the same real-world item; reconcile those manually.
7. If the database connection is not configured, the app explicitly remains in
   the old local-only mode. If it is configured but unreachable, the app refuses
   writes instead of silently storing inconsistent data on the device.

## Data model and safety

- One row per module/id, original creation time, JSON title/lines, and a soft
  deletion timestamp. Past deletes cannot be revived by stale browser imports.
- Parameterized SQL; no private data printed by the new database error handler.
- Existing authentication and same-origin mutation protection remain in place.
- Record creation can be retried idempotently while the form remains open.
- No old Sheets or production records are imported automatically.
- A further iteration can add per-user authentication/role permissions and
  structured module-specific workflows; this foundation is deliberately limited
  to shared storage of the existing eleven module forms.

## Tests

From `wm-command-center`, run `npm ci` and `npm test`
(Node >= 20). Tests use a real embedded PostgreSQL engine (PGlite) and HTTP
clients locally, with fake credentials and no production data. They verify the
real SQL, all eleven module IDs, existing service behavior with no database,
login/CSRF protection, two-client sharing, migration without overwrites, deletion,
and persisted rows after server restart.

Production Neon/Render connection and live multi-device use are not verified
until the activation checklist passes. Do not infer deployment from this PR.
