# WM BUSINESS HUB — Architecture

## Runtime boundary
The current Render service `wm-ai-command-center` is an existing production service for notifications and command-center views. Its current server implementation stores events, sessions, and push subscriptions in process memory. These records are volatile across restarts and are not a durable CRM or finance database.

The new foundation is kept on a separate Git branch. Do not switch the production service to this branch until:
1. the intended existing database is identified and inspected;
2. schema compatibility and backups are confirmed;
3. secrets and connection settings are supplied through Render Environment;
4. migration is tested in a non-production environment;
5. the owner approves production deployment.

## Business modules
### WM Design
Leads, briefs, signage and print jobs, design approvals, quotations, deposits, production, installation, delivery, expenses and job profitability.

### Cardii by WM Design
Cards, gifts, favors, product tags, gift sets, packaging and thank-you cards. Custom order brief, personalization data, artwork proofing, approval history, production, quality control and shipment.

### IndoGem
Product catalog, batches, inventory, sales orders, payment records and shipments.

### LINE Sticker / Digital Product
Digital project briefs, sticker packs, individual assets, revision rounds, delivery packages, platform submissions and sales records.

### Future Business
Business registry supports additional businesses without changing the shared CRM and finance core. Each new business can add its own tables or JSONB metadata only where appropriate; do not put all business-specific data into one unvalidated JSON field.

## Channel ingestion
Create channel adapters behind a normalized lead/event interface:
- Web form: first-party form endpoint.
- LINE OA: signed LINE webhook.
- Facebook/Instagram: supported Meta webhooks and Lead Ads permissions.
Persist webhook events idempotently using the provider event ID. Do not claim access to private inbox content that the provider API does not expose.

## Security and data isolation
- Enforce business membership on every read and write.
- Apply PostgreSQL Row-Level Security before production.
- Never trust business_id supplied by a browser without validating the authenticated user's membership.
- Store passwords as modern password hashes; never store plaintext secrets in the repository.
- Keep secrets in Render Environment, not source control.
- Audit changes to financial, customer, and operational records.
- Use soft deletion or archival for business records; preserve financial history.

## Finance rules
- Store monetary amounts as NUMERIC, not floating-point.
- Default currency is THB.
- VAT is opt-in per document; when tax_enabled is false, do not add VAT or show a VAT line.
- Separate job status from payment status.
- Record deposits, interim payments, balances and refunds as separate payment entries.

## Rollout sequence
1. Confirm and inspect the existing database; export a backup.
2. Adapt the migration to the actual database and validate on a staging copy.
3. Implement authentication, membership and business switcher.
4. Implement CRM, lead capture and job management.
5. Implement quotations, payments, expenses and reports.
6. Implement business-specific modules.
7. Connect LINE, Meta and web forms.
8. Deploy to Render after staging acceptance.
