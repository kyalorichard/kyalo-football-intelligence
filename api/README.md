# KFI API

## Local development
1. Create a virtual environment.
2. Install: `pip install -r api/requirements-dev.txt`.
3. Configure values from `api/.env.example` in the backend environment.
4. Run from the repository root: `PYTHONPATH=api uvicorn app.main:app --reload --port 8000`.
5. Health check: `http://localhost:8000/health`.

## Kenya payments
Apply migrations `001_commercial_platform.sql` through `007_marketing_growth.sql` in numeric order. Configure Pesapal sandbox credentials, register the public IPN endpoint using `python api/scripts/register_pesapal_ipn.py`, then set the returned `PESAPAL_IPN_ID`. Configure approved KES plan prices on the backend. See `docs/KFI_PAYMENT_INTEGRATION.md`.

Checkout amounts are selected from backend configuration; the browser never supplies the amount. Payment completion is confirmed by querying Pesapal's transaction-status endpoint from the IPN handler. The first release grants a 30-day term; renewals are customer-initiated until recurring-card enrollment is explicitly enabled and tested with the merchant account.

## Commercial lifecycle workers
- Run `PYTHONPATH=api python api/scripts/subscription_reminders.py` once daily in UTC to deactivate expired terms, create 7/3/1-day reminders and queue expiry emails.
- Run `PYTHONPATH=api python api/scripts/email_outbox_worker.py` every 1-5 minutes to deliver queued messages through Resend. Configure `SUPABASE_SERVICE_ROLE_KEY`, `RESEND_API_KEY`, and `EMAIL_FROM` as server-side secrets only.
- See `docs/PHASE_2_COMMERCIAL_OPERATIONS.md` for customer cancellation/refund requests, admin approvals, settlement reconciliation and commercial analytics.
- Refunds are manually executed in the provider portal; the API records approval and completion references but does not claim to issue provider refunds automatically.


## Marketing and growth
- Apply `database/migrations/007_marketing_growth.sql` after migration 006.
- See `docs/KFI_MARKETING_GROWTH_STRATEGY.md` for the growth funnel, campaign objectives, channel strategy, KPI definitions, consent safeguards and implementation roadmap.
- Migration 007 creates the marketing campaign/event, preference and referral data foundations. It does not send bulk marketing messages or automatically issue referral rewards.
