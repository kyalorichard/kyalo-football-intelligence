# KFI production deployment and release runbook

This repository contains separate Next.js and FastAPI applications. The root `Procfile` still starts the legacy Streamlit application; it is not the start command for the commercial Next.js/FastAPI platform.

## Render services

Create or verify two independent Render web services from this repository.

### 1. KFI API

- Root directory: `api`
- Runtime: Python
- Build command: `pip install -r requirements.txt`
- Start command: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
- Health check path: `/health`

Configure these server-side environment variables:

| Variable | Required purpose |
|---|---|
| `DATABASE_URL` | PostgreSQL connection string |
| `SUPABASE_URL` | Supabase project URL |
| `SUPABASE_ANON_KEY` | Supabase public API key used by server-side token verification |
| `ALLOWED_ORIGINS` | Exact HTTPS origin(s) of the deployed web application, comma-separated |
| `WEB_BASE_URL` | Canonical HTTPS web application URL |
| `APP_VERSION` | Release identifier |
| `PAYMENTS_ENABLED` | Keep `false` until Pesapal sandbox verification is complete |
| `PESAPAL_CONSUMER_KEY` | Pesapal merchant key; secret |
| `PESAPAL_CONSUMER_SECRET` | Pesapal merchant secret; secret |
| `PESAPAL_BASE_URL` | Sandbox or production Pesapal API base URL |
| `PESAPAL_IPN_ID` | Registered Pesapal IPN identifier |
| `KFI_PLAN_PRICES_KES_JSON` | Server-controlled plan prices, for example JSON with starter, professional and vip integer amounts |
| `KFI_PROVIDER_STALE_AFTER_HOURS` | Provider telemetry freshness threshold in hours; defaults to 36 and controls the Coverage page stale/fresh label |
| `KFI_SOURCE_FRESHNESS_SLA_HOURS_JSON` | Optional JSON object mapping source keys to freshness SLA hours, e.g. `{"openfootball":24,"football_data_org":12}` |
| `KFI_SOURCE_QUOTAS_JSON` | Optional JSON object mapping source keys to operator-confirmed quota metadata; do not enter guessed provider limits |

Never commit real credentials or place server secrets in `NEXT_PUBLIC_*` variables.

### 2. KFI Web

- Root directory: `web`
- Runtime: Node
- Node version: 20.9 or later (use Node 20 LTS or a newer supported LTS)
- Build command: `npm ci && npm run build`
- Start command: `npm run start`
- Health check path: `/`

Configure:

| Variable | Purpose |
|---|---|
| `NEXT_PUBLIC_KFI_API_URL` | HTTPS base URL of the KFI API |
| `NEXT_PUBLIC_SUPABASE_URL` | Supabase project URL |
| `NEXT_PUBLIC_SUPABASE_ANON_KEY` | Supabase anon/publishable key only |

Set the API's `ALLOWED_ORIGINS` to the exact web origin, with no trailing slash. For the current production frontend use `https://football.richardkyalo.com` (not the API hostname). Configure Supabase Auth Site URL, redirect URLs and password-recovery redirect URLs to the deployed web domain.

For a direct preflight check after redeploying the API:

```bash
curl -i -X OPTIONS "https://kyalo-football-intelligence-1.onrender.com/v1/account/requests" \
  -H "Origin: https://football.richardkyalo.com" \
  -H "Access-Control-Request-Method: GET" \
  -H "Access-Control-Request-Headers: authorization,content-type"
```

The response should include `access-control-allow-origin: https://football.richardkyalo.com` and an allowed-methods header. If it does not, correct `ALLOWED_ORIGINS` in the Render API service and redeploy; do not add a wildcard when credentialed requests are enabled.

## Database migration order

Apply all 28 SQL migrations in `database/migrations/` in the exact ascending order listed in `docs/STAGING_DEPLOYMENT.md`. The sequence is now unique: 018–020 cover recovery and adjudication; 021–024 cover model registry governance, comparison evidence, ONNX artifact intake and serving-pointer metadata; 025 adds the approved AI team alias registry; 026 adds persistent coverage operations alert episodes; 027 adds indexed background-worker execution history. Never apply files by alphabetical guesswork or use the former duplicate-numbered filenames. Back up the database before applying migrations. Review migration output and verify the API `/ready` endpoint after migration. Confirm the persistent coverage operations alert table from migration 026 is present before enabling the staging coverage alert worker. Do not run a migration against production until it has been reviewed and applied successfully in staging.

## Payments release gate

1. Keep `PAYMENTS_ENABLED=false` until merchant onboarding and sandbox credentials are confirmed.
2. Register the IPN endpoint using the deployed API HTTPS URL and the notification type supported by Pesapal.
3. Configure plan prices on the API only; never accept a price from the browser as authoritative.
4. Test successful, pending, failed and duplicate notifications in sandbox.
5. Verify amount, currency, merchant reference and provider transaction ID reconciliation.
6. Confirm subscription activation, expiry, cancellation and refund workflows.
7. Enable live payments only after the sandbox evidence and production merchant configuration are approved.

## Release checks

The commercial-platform workflow runs API compilation and tests, frontend TypeScript checks, Next.js production build and production dependency audit. Confirm all jobs pass for the exact commit being released.

Before release, verify:

- `GET /health` returns API health.
- `GET /ready` confirms database schema readiness.
- Supabase registration, email verification, login, logout and password recovery work on the deployed domain.
- Public fixture, competition, coverage and prediction feeds return current data.
- Premium routes enforce the configured service catalogue entitlement.
- Payment webhooks are verified against Pesapal before any subscription is activated.
- Advert impressions are recorded only after at least half of an advert is visible; duplicate event keys do not increment counters.
- Advert clicks, invoices and campaign scheduling are reviewed in the administrator centre.
- Scheduled fixture, result, prediction and email workers have recent successful run records.
- Database backups and a recovery procedure are available.

## Operational safety

- Keep secrets in Render environment settings or the relevant secret manager.
- Restrict administrator provisioning to the super-admin process.
- Do not enable paid checkout before live credentials, IPN registration, prices and terms are verified.
- Treat stale fixture/prediction feeds as an operational incident; do not substitute invented data.
- Preserve provider source identifiers and timestamps when reconciling fixtures and results.
