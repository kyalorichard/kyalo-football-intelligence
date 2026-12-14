# KFI Commercial Platform – Implementation Blueprint

## Decisions
- Hybrid architecture: retain the existing Streamlit/Python analytics application and add a customer-facing Next.js application.
- Global target market.
- Payments: M-Pesa and international cards, subject to merchant-country eligibility and provider approval.
- Existing data ingestion: OpenFootball default, football-data.org optional, API-Football disabled unless its account status is resolved.
- Existing PostgreSQL ledgers remain the source of truth: `kfi_fixtures`, `kfi_prediction_ledger`, `kfi_team_match_stats`, and `kfi_model_performance`.

## Repository layout
- `app/streamlit_app.py`: internal analytics and model operations; retained.
- `src/kfi/`: existing ingestion, modelling, identity, storage and evaluation modules; retained.
- `api/`: FastAPI service for customer-facing read APIs and account entitlements.
- `web/`: Next.js commercial frontend.
- `database/migrations/`: commercial schema changes.
- `docs/`: architecture, deployment and operations.

## Service boundaries
1. Streamlit remains the internal research and operational dashboard.
2. Existing KFI ingestion and prediction workflows populate the PostgreSQL fixture and prediction ledgers.
3. FastAPI reads the existing ledgers; it must not independently regenerate forecasts per page request.
4. Supabase Auth owns customer identity. The API validates access tokens against Supabase Auth.
5. Subscription state is stored in `kfi_subscriptions`; payment provider webhooks update it idempotently through `kfi_payment_events`.
6. Next.js is the customer experience and calls FastAPI for fixtures, predictions and entitlements.

## Initial API
- `GET /health`: liveness.
- `GET /v1/fixtures`: fixture catalogue.
- `GET /v1/predictions`: limited public prediction feed.
- `GET /v1/premium/predictions`: authenticated subscriber feed.
- `GET /v1/account`: account and entitlement summary.

The first API foundation is intentionally read-only. Payment initiation and webhook handlers must be implemented only after the chosen merchant account, callback URLs, provider credentials and test environments are confirmed.

## Subscription catalogue
- Free: public match previews and limited prediction summaries.
- Starter: $3/month.
- Professional: $7/month.
- VIP: $15/month.
- Enterprise/API: negotiated pricing and usage limits.

Prices are initial commercial hypotheses. Display local currency and taxes only after payment-provider and market configuration.

## Payments
- M-Pesa: integrate through an eligible licensed payment aggregator or supported merchant API for the merchant's registered country. Validate callback signatures, transaction references and idempotency.
- Cards: use a card processor that explicitly supports the merchant's country, settlement bank and subscription billing. Do not assume Stripe eligibility.
- Never store PAN or CVV. Use hosted checkout/tokenized payment methods.
- Payment success is confirmed only by verified server-to-server webhook/callback, never by a browser redirect.
- Do not enable betting operator affiliate links until country-specific rules and the affiliate contract have been reviewed.

## Security and reliability
- Keep all secrets in deployment environment variables; never commit keys.
- Restrict CORS to the deployed web origin.
- Validate Supabase user tokens server-side.
- Enforce paid entitlements on the API, not only in frontend UI.
- Rate-limit public and API-key routes.
- Log payment event IDs and status, not payment credentials.
- Apply least-privilege database roles; use a read-only role for public fixture/prediction routes.
- Add audit trails for subscription state changes.
- Preserve timestamped predictions and settle only against verified completed results.

## Deployment topology
- Streamlit Community Cloud: existing internal application.
- Vercel: Next.js web application.
- Managed Python host/container: FastAPI service.
- Supabase: PostgreSQL and Auth.
- Configure API CORS and frontend/API base URLs per environment.

## Delivery sequence
1. Commercial platform foundation (this branch): API skeleton, commercial schema, frontend scaffold and documentation.
2. Validate DB connectivity using the Supabase Session Pooler where direct connections are unavailable.
3. Add fixture/prediction API integration tests against a staging database.
4. Build customer frontend pages and Supabase Auth.
5. Enable Pesapal checkout only after merchant approval, credentials, IPN registration and sandbox verification.
6. Add entitlement management, API keys and usage metering.
7. Deploy staging, perform security and payment sandbox tests, then launch.

## Environment variables
API: `DATABASE_URL`, `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `ALLOWED_ORIGINS`.
Web: `NEXT_PUBLIC_SUPABASE_URL`, `NEXT_PUBLIC_SUPABASE_ANON_KEY`, `NEXT_PUBLIC_KFI_API_URL`.
Never put service-role keys or payment secrets in `NEXT_PUBLIC_*` variables.


## Kenya payments implementation update
- Primary provider selected: Pesapal Limited, which appears in the CBK authorized PSP directory reviewed for this project.
- Flutterwave is a conditional alternative only after written confirmation of its applicable Kenyan authorization/acquiring arrangement.
- Added Pesapal API 3.0 authentication, hosted checkout, order tracking, IPN registration utility and server-side transaction-status verification.
- Added `kfi_payment_orders` migration and a Next.js subscription checkout and payment-return experience.
- Initial payment grants 30 days. Renewals are manual in the first release; recurring card subscriptions require explicit customer opt-in and merchant sandbox testing.
- See `docs/KFI_PAYMENT_INTEGRATION.md` for merchant onboarding, settlement, fees and launch gates.


## Development without payment credentials
- `PAYMENTS_ENABLED=false` is the default. The customer-facing site, authentication, fixture/prediction APIs and membership catalogue can be developed and tested without connecting a merchant account.
- Checkout returns HTTP 503 while the feature flag is false; it does not create payment orders or call Pesapal.
- Enable `PAYMENTS_ENABLED=true` only after sandbox credentials, IPN registration, approved KES pricing and end-to-end verification are complete. Keep secrets in the API host environment, never in GitHub or the browser.
- Pesapal remains an integration boundary; customer account, prediction access and membership UX should not depend on having a live payment provider during development.
