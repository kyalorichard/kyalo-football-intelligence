# KFI Phase 2 commercial operations

Apply migration `006_commercial_lifecycle.sql` after migrations 001-005.

## Daily subscription lifecycle
Run `PYTHONPATH=api python api/scripts/subscription_reminders.py` once daily in UTC. The worker creates in-app 7/3/1-day reminders and marks past-due active terms inactive. It does not automatically charge or renew a customer. Renewal remains a new, user-initiated Pesapal checkout until recurring-payment capability is explicitly onboarded and tested.

## Email delivery
Run `PYTHONPATH=api python api/scripts/email_outbox_worker.py` every 1-5 minutes. Configure:
- `DATABASE_URL`
- `SUPABASE_URL`
- `SUPABASE_SERVICE_ROLE_KEY` (secret; server-side only)
- `RESEND_API_KEY`
- `EMAIL_FROM` (a sender/domain verified in Resend)

The worker sends only queued events. It uses Supabase Admin Auth to resolve a user's email when the outbox row does not contain one. It retries with bounded exponential backoff and records delivery state. Never expose service-role or Resend keys to the browser or commit them to Git.

## Customer self-service and approvals
Customers can request cancellation of their current active subscription and request a refund against a paid order. Requests do not cancel access or issue money automatically. Finance/operations administrators review them. An approved refund is explicitly marked `approved_pending_provider`; the provider refund must be completed in Pesapal's merchant portal or a supported provider refund API before an administrator marks the request completed and the payment order refunded.

## Payment reconciliation
Finance administrators record the amount and currency shown on the provider settlement statement. KFI compares these with its stored order and records matched/mismatch outcomes. This is a ledger reconciliation workflow, not an automatic bank settlement import or a substitute for Pesapal transaction-status verification.

## Advertising analytics
Campaign reporting uses delivery counters and event records for impressions and clicks. CTR is clicks / impressions; no user identity is required for anonymous ad events. Existing campaign totals remain available as historical counters.

## Security and production gates
- All customer actions are scoped to the authenticated Supabase user ID.
- Administrator decisions are role-gated and audited.
- Refund approval is not equivalent to a completed refund.
- Payment automation remains disabled until merchant sandbox/live verification and settlement reconciliation have passed.
- Apply migrations in order in staging first; run API tests and verify all new flows before production.
