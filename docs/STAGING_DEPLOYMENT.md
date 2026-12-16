# KFI staging deployment runbook

## Architecture without a persistent staging database

KFI retains its existing production Supabase project. No second Supabase project or persistent staging database is required.

- Staging API: separate stateless Render Web Service, connected to `development`.
- Staging frontend: Vercel Preview deployment from `development`.
- Production: existing Supabase project, Render production services and Vercel production deployment.
- Automated database integration: disposable local/CI PostgreSQL only, destroyed after tests.

## 1. Render staging API

Create a separate Render Web Service from this repository.

- Branch: `development`
- Root directory: repository root (`.`)
- Runtime: Python
- Build command: `pip install -r api/requirements.txt`
- Start command: `PYTHONPATH=api:. uvicorn app.main:app --host 0.0.0.0 --port $PORT`
- Health check path: `/health`

Set:
- `APP_VERSION=staging`
- `PAYMENTS_ENABLED=false`
- `ALLOWED_ORIGINS`: only the intended preview origin(s).

Leave all of the following unset:
- `DATABASE_URL`
- `SUPABASE_URL`
- `SUPABASE_ANON_KEY`
- Supabase service-role keys
- Pesapal credentials and IPN settings
- Production email credentials

Do not copy production environment variables into this service. The API's `/health` endpoint is database-independent. Database-backed routes intentionally remain unavailable in this stateless staging configuration.

## 2. Vercel Preview

Use the existing Vercel project and its Preview deployments for the `development` branch. Configure `NEXT_PUBLIC_KFI_API_URL` to the stateless Render staging API URL. Do not add production Supabase credentials to Preview. Public UI/build smoke tests are supported; authentication and database-backed journeys are not accepted as tested.

## 3. GitHub Actions secrets

Configure:
- `KFI_STAGING_API_URL`: HTTPS hostname of the separate Render staging service.
- `KFI_STAGING_RENDER_DEPLOY_HOOK_URL`: deploy hook belonging only to the staging service.
- `KFI_DEV_E2E_BASE_URL`: HTTPS Vercel Preview URL from `development`.

Production audit:
- `DATABASE_URL`: production PostgreSQL connection, used only by the enforced read-only audit.

The master workflow also inventories production worker configuration without printing secret values or executing workers.

## 4. Smoke tests

Run **KFI one-click platform completion** from GitHub Actions on `development`. It:
1. Compiles Python and runs API regression tests.
2. Lints and builds the frontend.
3. Performs the aggregate-only production database audit.
4. Deploys the stateless staging API and verifies `/health`.
5. Checks that the Vercel Preview responds and that staging CORS permits the Preview origin.
6. Inventories worker configuration without executing production workers.
7. Retains a consolidated JSON evidence package.

## 5. Limitations and safe future expansion

Without an isolated database, do not test database migrations, fixture ingestion, feature-store writes, model experiment registration, admin writes, subscriptions, payment callbacks or authenticated customer journeys against production. Use disposable local/CI PostgreSQL for automated database tests. If full staging database-backed acceptance becomes necessary, provision a temporary isolated database or reconsider a separate Supabase project; never point staging at production.

Keep live payments, production model traffic and production deployment behind separate human approval.
