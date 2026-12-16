# KFI One-Click Platform Completion Runbook

## Purpose

This is the single manual orchestration entry point for the seven KFI completion phases. It runs code quality, the production read-only audit, isolated staging completion, and worker configuration checks in parallel where dependencies permit. The staging workflow retains the required order: schema migration, staging API deployment, data refresh, feature snapshots, ML candidate evaluation, commercial regression tests, browser acceptance, and final staging audit.

## Launch

1. Open **GitHub → Actions → KFI one-click platform completion**.
2. Select **Run workflow** and choose the `development` branch.
3. Leave historical recovery disabled for the first run unless the staging provider quota and the bounded recovery plan have been reviewed.
4. Download the `kfi-one-click-completion-package` artifact after the run. It contains the consolidated JSON summary and phase diagnostics.
5. Also review `kfi-production-readiness-audit`, `kfi-staging-completion-audit`, `kfi-staging-feature-audit`, `kfi-staging-onnx-candidates`, and `kfi-worker-readiness` when produced.

## Required GitHub Actions secrets

### Production read-only audit

- `DATABASE_URL` — production PostgreSQL connection. The audit enforces a PostgreSQL read-only transaction and uses aggregate-only queries.

### Isolated staging

- `KFI_STAGING_DATABASE_URL`
- `KFI_STAGING_API_URL`
- `KFI_STAGING_ADMIN_TOKEN`
- `KFI_STAGING_RENDER_DEPLOY_HOOK_URL`
- `KFI_DEV_E2E_BASE_URL` — this project's HTTPS Vercel preview URL, never the production domain.
- `KFI_DEV_E2E_ADMIN_EMAIL`
- `KFI_DEV_E2E_ADMIN_PASSWORD`
- `KFI_DEV_VERCEL_BYPASS_SECRET` — required only when the preview is protected.
- `KFI_STAGING_FOOTBALL_DATA_TOKEN` — required if the selected staging provider requires it.

### Production worker configuration inventory

- `KFI_SUPABASE_URL`
- `KFI_SUPABASE_SERVICE_ROLE_KEY`
- `KFI_RESEND_API_KEY`
- `KFI_EMAIL_FROM`

### Repository variables

- `KFI_STAGING_DATA_PROVIDERS` — defaults to `openfootball`.
- `KFI_WEB_BASE_URL` — public customer web origin for worker links.

Never put secret values in repository files, workflow inputs, logs, or issue comments.

## Safety boundaries

- The production audit is read-only. It does not run migrations, deploy services, initiate payments, send email, or alter customer records.
- Migration 028 is applied only to the isolated staging database. The workflow compares host, database and detectable Supabase project identity with the production connection before executing it.
- The production read-only audit checks whether migration 028's four traffic-approval columns are already present; it reports a gap but never applies the migration to production.
- Data refresh, feature snapshot writes, historical recovery, and ML candidate staging target staging only.
- Historical recovery is an explicit opt-in because it can make many provider requests.
- Production workers are not executed by this completion workflow. Their configuration is inventoried without exposing secret values or sending customer communications.
- Pesapal live activation, production model traffic activation, and production deployment remain explicit human-approved release actions.

## Phase exit criteria

1. Infrastructure and schema: staging database identity verified; migration 028 applied; API health, readiness and CORS checks pass; production audit report retained.
2. Data intelligence: fixture refresh and historical recovery evidence retained; provider and competition-season coverage reviewed.
3. ML: leakage-aware feature snapshots audited; 1X2, totals and BTTS candidates trained, evaluated and staged; no automatic production activation.
4. Frontend and administration: lint, build, API tests and staging Playwright acceptance pass.
5. Commercial: API regression tests pass; Pesapal sandbox transaction matrix is separately evidenced before any live activation.
6. Operations: worker configuration inventory, backup/restore evidence, monitoring and alert checks reviewed.
7. Release: all artifacts reviewed and a separate production release approval recorded.

A green workflow is necessary but not sufficient for production release. The final decision must also review coverage completeness, model calibration, payment sandbox evidence, backup restoration, security and operational monitoring.
