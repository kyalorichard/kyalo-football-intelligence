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
- Advert campaign creation, placement, status changes, pause and archive.
- Service catalogue availability and access-tier metadata changes.
- Administrator audit log for changes performed through the control centre.

## Important integration boundaries

- The advert tables and campaign manager are implemented, but public advert delivery, creative review, impression/click tracking, invoicing and advertiser self-service are not yet connected. A campaign marked active is an administrative record, not proof that an advert is being displayed.
- Payment administration is currently read-only. Refunds, reversals, manual settlement and provider dispute handling must be implemented with provider verification and approval controls before use.
- Subscription status changes can grant or remove API entitlement. Manual activation should only be performed after independently confirming payment or an approved comp/partner arrangement. Record the reason in the audit trail before expanding manual grant workflows.
- The service catalogue is an administrative source of configuration. Each protected API route and UI feature still needs to enforce the configured access level. Do not assume changing a catalogue tier automatically secures every feature.
- Customer profile email and account disable/delete controls are intentionally absent. Those require a separate secure Supabase Auth administrative integration with a narrowly scoped server-side secret and stronger audit controls.
- No live payment activation, production migration or production deployment is part of this development milestone.

## Operational safeguards

- Require individual named administrator accounts; never share one login.
- Keep the first administrator bootstrap process manual and out of public registration.
- Restrict database access to the API and trusted operators.
- Review the audit log after subscription, campaign or service changes.
- Do not expose admin endpoints to unauthenticated clients.
- Keep staging and production Supabase projects, database URLs and payment credentials separate.
