# KFI One-Click Platform Completion Runbook

## Architecture

KFI uses one existing Supabase production project. No second or persistent staging database is provisioned.

- Production: existing Supabase project, existing Render production API/workers, Vercel Production domain.
- Staging: separate Render API service in stateless mode and Vercel Preview deployments from `development`.
- Development: GitHub `development` branch, automated Python/API tests, frontend lint/build.
- Database integration tests: use disposable local/CI PostgreSQL instances only. They are destroyed after each run and are never shared with production.
- Production database audit: aggregate-only PostgreSQL read-only transaction.

## Required GitHub Actions configuration

### Production read-only audit and worker inventory

- `DATABASE_URL` — existing production PostgreSQL connection.
- `KFI_SUPABASE_URL` — production Supabase URL, used only for configuration inventory.
- `KFI_SUPABASE_SERVICE_ROLE_KEY` — production worker configuration inventory only; never exposed in logs and never used to execute workers.
- `KFI_RESEND_API_KEY` — production email configuration inventory only.
- `KFI_EMAIL_FROM` — verified production sender.
- Repository variable `KFI_WEB_BASE_URL` — production web origin.

### Stateless staging smoke tests

- `KFI_STAGING_API_URL` — separate Render staging service HTTPS URL.
- `KFI_STAGING_RENDER_DEPLOY_HOOK_URL` — deploy hook for that staging service only.
- `KFI_DEV_E2E_BASE_URL` — this project's HTTPS Vercel Preview URL from `development`, never the production domain.

No `KFI_STAGING_DATABASE_URL`, staging Supabase credentials, staging admin account, production Supabase credentials or payment credentials are required by the staging smoke job.

## Render staging service configuration

Create a separate Render Web Service connected to this repository's `development` branch.

- Root directory: repository root.
- Build command: `pip install -r api/requirements.txt`.
- Start command: `PYTHONPATH=api:. uvicorn app.main:app --host 0.0.0.0 --port $PORT`.
- Health check: `/health`.
- Set `APP_VERSION=staging`, `PAYMENTS_ENABLED=false`, and `ALLOWED_ORIGINS` to the minimum required origins.
- Leave `DATABASE_URL`, `SUPABASE_URL`, `SUPABASE_ANON_KEY`, Pesapal credentials, service-role keys and email credentials unset.
- Do not copy production environment variables into the staging service.

The staging API is intentionally stateless. Its `/health` endpoint and CORS are checked. Database-backed API routes will return unavailable until a separately isolated database is intentionally provisioned. Never point this service at production to make those routes work.

## Vercel Preview configuration

Use the existing Vercel project and Preview deployments for `development`. Set `NEXT_PUBLIC_KFI_API_URL` to the stateless staging Render API URL. Do not configure production Supabase credentials in Preview. Authenticated flows and database-backed screens are not accepted as staging-tested under this architecture.

## Launch

1. Open GitHub Actions → **KFI one-click platform completion**.
2. Select `development` and run the workflow.
3. Download `kfi-one-click-completion-package` and inspect its JSON summary.
4. Review `kfi-production-readiness-audit`, `kfi-staging-smoke-evidence`, and `kfi-worker-readiness`.

## Safety boundaries

- The production audit enforces a PostgreSQL read-only transaction and aggregate-only queries.
- No production migrations, writes, fixture ingestion, feature snapshot writes, model registration, payment attempts, email delivery or production deployment are performed.
- The staging service must have no production database URL, Supabase service-role key, live payment credentials or production email credentials.
- Production workers are inventoried but not executed.
- Database-backed staging acceptance, authenticated customer journeys, subscription/payment callback tests and ML candidate registration are explicitly not covered without an isolated database.
- Use a disposable local/CI PostgreSQL database for automated migration and integration tests. Do not use production as a test database.
- Live payment activation, production model traffic and production deployment require separate human approval.

## Release gates

A successful workflow is not full production acceptance. Review provider freshness, fixture coverage, model calibration, payment sandbox evidence, backup restoration, monitoring, security and authenticated browser journeys before a production release.
