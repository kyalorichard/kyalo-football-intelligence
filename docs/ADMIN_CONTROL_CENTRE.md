# KFI Administrator Control Centre

## Scope

The administrator control centre is available at `/admin` in the Next.js workspace. It calls authenticated FastAPI routes under `/v1/admin`; authorization is enforced server-side against the `kfi_admin_users` registry. Hiding a tab in the browser is not treated as an access-control boundary.

## Administrator roles

| Role | Capabilities |
|---|---|
| `super_admin` | All administrator functions |
| `operations_admin` | Customer directory, subscriptions, adverts, services, audit |
| `finance_admin` | Subscriptions, payments and audit |
| `content_admin` | Advert campaigns and service catalogue |
| `support_admin` | Customer directory, subscription and payment read access |

Only a trusted operator should be provisioned as an administrator. There is no public self-service role assignment endpoint. The first `super_admin` must be bootstrapped manually using a known Supabase Auth user UUID after migration 003 is applied.

## Database migration

Apply migrations in order to an isolated staging database:

1. `001_commercial_platform.sql`
2. `002_pesapal_payments.sql`
3. `003_admin_control_centre.sql`

Bootstrap an initial administrator in the Supabase SQL editor:

```sql
INSERT INTO kfi_admin_users (user_id, role, status)
VALUES ('<AUTH-USER-UUID>', 'super_admin', 'active');
```

Replace the placeholder with the UUID of the trusted staging account. Do not commit user IDs, access tokens, service-role keys or provider secrets to source control.

## Current administration capabilities

- Overview metrics for active subscriptions, paid and pending orders, current-month paid order value, active advert campaigns, active services and fixture catalogue size.
- Customer directory based on subscription and payment records. The UI displays Auth UUIDs, not email addresses; the API does not use a Supabase service-role key to enumerate private Auth profiles.
- Subscription review and manual status/plan/period-end administration, with audit entries.
- Read-only payment transaction monitoring. Payment state remains controlled by verified payment-provider events.
- Support queue assignment to an active support, operations or super administrator, with server-side role validation and audit logging.
- First-response SLA monitoring: urgent 1 hour, high 4 hours, normal 24 hours and low 72 hours. The API reports pending, met or breached based on the first administrator response timestamp. These are initial operational targets, not contractual guarantees.

- Advert campaign creation, placement, scheduling, budget metadata, status changes, pause and archive.
- Public sponsored placements on the homepage, dashboard, fixtures, predictions and performance pages, with basic impression and click counters.
- Service catalogue availability and access-tier metadata changes.
- Administrator audit log for changes performed through the control centre.

## Important integration boundaries

- Public advert delivery and basic impression/click counters are connected to the listed customer pages. Fraud-resistant measurement, frequency caps, creative moderation, advertiser invoicing, reporting exports and advertiser self-service remain future work. Campaigns only display when active and inside their configured schedule.
- Payment administration is currently read-only. Refunds, reversals, manual settlement and provider dispute handling must be implemented with provider verification and approval controls before use.
- Subscription status changes can grant or remove API entitlement. Manual activation should only be performed after independently confirming payment or an approved comp/partner arrangement. Record the reason in the audit trail before expanding manual grant workflows.
- The service catalogue now controls minimum membership tiers and maintenance/disabled state for the subscriber prediction endpoints and research backtesting endpoint. Additional services must use the same server-side service-access dependency before their tiers can be changed safely.
- Customer profile email and account disable/delete controls are intentionally absent. Those require a separate secure Supabase Auth administrative integration with a narrowly scoped server-side secret and stronger audit controls.
- No live payment activation, production migration or production deployment is part of this development milestone.

## Operational safeguards

- Require individual named administrator accounts; never share one login.
- Keep the first administrator bootstrap process manual and out of public registration.
- Restrict database access to the API and trusted operators.
- Review the audit log after subscription, campaign or service changes.
- Do not expose admin endpoints to unauthenticated clients.
- Keep staging and production Supabase projects, database URLs and payment credentials separate.


## Latest operational diagnostics

The operations administrator can use read-only football diagnostics in the Platform Operations Centre:

- `GET /v1/admin/identity-review`: groups exact normalized fixture identity candidates, unresolved team/competition identity fields and provider score/status conflicts. Samples are capped at 40 per category. It is diagnostic only: no automatic merge, delete or correction action is performed.



- `GET /v1/admin/football-integrity`: compares the fixture catalogue and prediction ledger. It reports upcoming fixtures without a forecast, completed fixtures whose forecasts remain unsettled, orphan predictions and duplicate prediction fixture IDs. A missing forecast is a review item, not automatically a model failure; insufficient history or missing provider data can legitimately prevent forecast generation.
- `GET /v1/admin/capabilities`: returns the authenticated administrator's role and effective workspace capability list. API dependencies remain the security boundary; hiding a frontend tab is not authorization.

The marketing analytics endpoint also reports queued, sent and failed marketing-email outbox counts, repeated failures (three or more attempts), and the oldest pending message. The Admin Marketing Growth Centre displays this delivery queue alongside campaign events. Email is the only enabled publishing channel; other channel selections are planning metadata and must not be represented as delivered campaigns.


## Support service-level policy

The administrator support queue exposes assignment and first-response SLA fields. Assignments accept only active users with support_admin, operations_admin or super_admin roles. The initial first-response targets are 1 hour for urgent, 4 hours for high, 24 hours for normal and 72 hours for low priority. The first administrator-authored message is treated as the first response. SLA status is calculated at read time; no background scheduler or automated escalation has been configured.

## Protected development browser acceptance

The Vercel development preview is protected by Vercel Deployment Protection. GitHub Actions browser acceptance therefore requires the repository secret KFI_DEV_VERCEL_BYPASS_SECRET, created from the Vercel project's protection-bypass token. The workflow passes it only as the x-vercel-protection-bypass request header. Keep this secret scoped to the development preview and never use it for production.
