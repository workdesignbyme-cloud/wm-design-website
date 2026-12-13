# WM BUSINESS HUB

Multi-business operations platform for WM Design.

## Deployment safety
This foundation is isolated on branch `wm-business-hub-foundation`. It does not change the live Render service or the existing WM AI Command Center deployment.

## Businesses
- WM Design — design, signage, print, advertising media, production and installation.
- Cardii by WM Design — cards, gifts, favors, product tags, gift sets, packaging and thank-you cards.
- IndoGem — product commerce, inventory, orders and shipments.
- LINE Sticker / Digital Product — digital projects, sticker packs, assets and publishing records.
- Future Business — configurable additional business modules.

## Architecture
- Responsive web application.
- Modular monolith with business-scoped data.
- PostgreSQL schema foundation.
- Role-based access control and audit logging.
- Channel adapters for Facebook/Instagram, LINE OA and web forms, subject to each platform's API permissions.
- Existing Render service remains untouched until database and deployment wiring are verified.

## Database status
Render workspace inspection found no Render PostgreSQL instance. The existing WM AI Command Center service has no database connection environment variable. Its current event and push-subscription collections are in-memory and are not a durable business database.

No existing Google Sheets connector is available in this session, so external spreadsheets have not been inspected or modified. Do not run the SQL migration until the owner confirms the existing database provider or approves provisioning a new database.

## Initial structure
- `schema/0001_core.sql` — core multi-business tables and initial business records.
- `docs/architecture.md` — system boundaries, modules and rollout plan.
