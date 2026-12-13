# KFI Commercial Operations Extension (Migration 004)

## Scope
Migration 004 adds advertiser invoices, customer support tickets and threaded messages, a platform settings registry, and controlled administrator provisioning. Apply only after migrations 001-003 in isolated staging.

## Advertiser billing and revenue
Finance/operations administrators can create invoices, issue them, record a verified payment reference, or void them. Amounts are integer minor units and remain denominated in their original currency (KES, USD or ETB). Revenue reporting separates subscription payments and paid advertising invoices by currency; it does not convert currencies or combine totals. This is an invoice register, not an accounting ledger or payment processor. Mark invoices paid only after independently reconciling funds.

## Customer support
Authenticated customers can create tickets, view their own tickets, and reply while a ticket is open. Support/operations administrators can triage, assign, prioritize, respond to and resolve tickets. Ticket ownership is enforced server-side. Email notifications, attachments, SLA timers and customer-facing support UI are not included in this backend milestone.

## Administrator provisioning
Only an active super_admin can provision scoped operations, finance, content or support roles and suspend/reactivate those roles. Public self-service role assignment is not provided. Super-admin bootstrap and changes to super-admin status remain manual database operations. Provisioning requires an existing Supabase Auth UUID; it does not create an Auth identity or send an invitation. Changes are audit logged.

## Platform settings
The allow-listed registry supports maintenance mode, support contact, advert delivery toggle and default currency. Only super-admin can change settings; secrets are not stored here. Maintenance mode is configuration metadata until individual routes and UI consume it.

## API additions
Customer support: /v1/support/tickets. Admin support: /v1/admin/support/tickets. Advertiser invoices: /v1/admin/advertiser-invoices. Revenue: /v1/admin/revenue. Admin users: /v1/admin/users. Platform settings: /v1/admin/settings.

## Deployment safeguards
Apply migrations 001-004 to staging only. Confirm the first super-admin is bootstrapped. Provision scoped admins using existing test Auth UUIDs. Verify ticket ownership and role-denial paths before enabling admin UI. No production migration, deployment, invoice payment, email notification or Auth invitation is performed by this change.
