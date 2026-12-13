# KFI Phase 2 commercial operations

Apply migration `006_commercial_lifecycle.sql` after migrations 001-005.

## Daily subscription lifecycle
Run `PYTHONPATH=api python api/scripts/subscription_reminders.py` once daily in UTC. The worker creates durable in-app and queued email reminders for 7, 3 and 1-day expiry windows, then marks ended active terms inactive and queues an expiry message. It does not automatically charge or renew a customer. Renewal remains a new, user-initiated Pesapal checkout until recurring-payment capability is explicitly onboarded and tested.

## Email delivery
Run `PYTHONPATH=api python api/scripts/email_outbox_worker.py` every 1-5 minutes. Configure:
- `DATABASE_URL`
- `SUPABASE_URL`
- `SUPABASE_SERVICE_ROLE_KEY` (secret; server-side only)
- `RESEND_API_KEY`
- `EMAIL_FROM` (a sender/domain verified in Resend)

The worker sends only queued events. It uses Supabase Admin Auth to resolve a user's email when the outbox row does not contain one. It retries with bounded exponential backoff and records delivery state. Never expose service-role or Resend keys to the browser or commit them to Git.

### GitHub Actions scheduling
The repository includes `.github/workflows/commercial-workers.yml`. GitHub scheduled workflows run only from the default branch, so merge the reviewed workflow to `main` before expecting scheduled execution. Add these repository Actions secrets:
- `KFI_DATABASE_URL`
- `KFI_SUPABASE_URL`
- `KFI_SUPABASE_SERVICE_ROLE_KEY`
- `KFI_RESEND_API_KEY`
- `KFI_EMAIL_FROM`

Optionally add repository variable `KFI_WEB_BASE_URL`. The email job runs every five minutes; the subscription lifecycle job runs daily at 01:15 UTC. Both support manual dispatch. Use a dedicated, least-privilege database role for the workers.

## Customer self-service and approvals
Customers can update their display name in Supabase Auth metadata, request cancellation of their current active subscription, request a refund against a paid order, and review the status of their requests. Requests do not cancel access or issue money automatically. Finance/operations administrators review them. An approved refund is explicitly marked `approved_pending_provider`; the provider refund must be completed in Pesapal's merchant portal or a supported provider refund API before an administrator marks the request completed and the payment order refunded.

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

## Staging deployment smoke checks

Before enabling checkout or scheduled workers in staging:

1. Apply database migrations 001-006 in order and verify each migration completed successfully.
2. Deploy the API and confirm `GET /health` returns HTTP 200. This is a liveness check only.
3. Confirm `GET /ready` returns HTTP 200 with `checks.database = "ok"`. It reports whether Supabase authentication is configured and whether Pesapal is disabled/configured; it never returns credentials.
4. Verify sign-up, sign-in, sign-out and expired-token handling against the staging Supabase project.
5. Keep `PAYMENTS_ENABLED=false` until Pesapal sandbox credentials and IPN registration are in place. Then test a sandbox checkout, successful IPN, duplicate IPN delivery, failed payment and payment-status lookup.
6. Create a test subscription and verify customer account access, 7/3/1-day reminder idempotency, expiry deactivation and queued email delivery. Use a verified staging sender/domain in Resend.
7. Verify customer cancellation/refund requests, role-scoped admin review, audit records and manual refund-reference completion.
8. Run a test settlement reconciliation with a deliberately matching and mismatching amount/currency.
9. Confirm ad impressions/clicks and campaign CTR with test traffic; do not use real customer data for synthetic checks.
10. Review application logs, database policies, CORS origins, rate limits, backups and rollback procedure before production approval.

Do not treat a successful liveness/readiness response as proof that payment, email or admin workflows are fully operational. Those integrations require the end-to-end checks above.
