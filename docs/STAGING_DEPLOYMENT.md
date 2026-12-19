# KFI staging deployment runbook

**Last updated:** 17 December 2026  
**Scope:** isolated staging database and application services. Production infrastructure remains separate and unchanged.

## 1. Environment separation

KFI now has a dedicated PostgreSQL staging project in Neon. It is separate from the existing production Supabase project.

| Component | Staging | Production |
|---|---|---|
| Frontend | Vercel Preview from `development` | Existing Vercel production deployment |
| API | Separate Render Web Service from `development` | Existing Render production service |
| Database | Neon project `kfi-staging`, branch `staging`, database `kfi_staging` | Existing production Supabase PostgreSQL |
| Payments | Disabled; no Pesapal credentials | Existing production configuration |
| Model traffic | Research/staging only; no production routing | Existing baseline remains authoritative |

Neon staging project details:
- Region: AWS Europe Central 1 (Frankfurt), `aws-eu-central-1`.
- PostgreSQL: 17.
- Database: `kfi_staging`.
- Migration/database-owner role: `kfi_staging_owner`.
- Runtime application role: `kfi_staging_app`, scoped to the `public` schema with read/write table privileges and no schema-creation privilege.
- Project was provisioned empty; no production data was copied or replicated.
- The project is on the Neon Free plan with a small compute allocation. The account's default scale-to-zero behavior and six-hour history retention are retained.

The migration-owner credential is for controlled schema migrations only. Use the restricted `kfi_staging_app` credential for the Render staging API. Never put the owner connection string into the Render runtime environment or use it for routine API/model-research operations.

## 2. Neon connection setup

Open the [KFI staging Neon project](https://console.neon.tech/app/projects/shiny-cherry-33503436/branches/br-ancient-surf-bgb5fhz9).

When copying a connection string:
1. Select branch `staging`.
2. Select database `kfi_staging`.
3. Select role `kfi_staging_owner` when creating the GitHub Actions secret `KFI_STAGING_MIGRATION_DATABASE_URL` used only for schema migrations.
4. Select role `kfi_staging_app` when creating `KFI_STAGING_DATABASE_URL` and configuring the Render API runtime.
5. Use the SSL-enabled connection string. Do not paste connection strings or passwords into source code, issues, or chat.

The restricted application role was connectivity-tested and can use the `public` schema. It cannot create objects there. Apply schema changes through the migration-owner role.

## 3. Render staging API

Use a separate Render Web Service connected to this repository.

- Branch: `development`
- Root directory: repository root (`.`)
- Runtime: Python
- Build command: `pip install -r api/requirements.txt`
- Start command: `PYTHONPATH=api:. uvicorn app.main:app --host 0.0.0.0 --port $PORT`
- Health check path: `/health`

Set:
- `APP_VERSION=staging`
- `KFI_ENVIRONMENT=staging`
- `DATABASE_URL`: Neon connection string for role `kfi_staging_app` and database `kfi_staging`.
- `PAYMENTS_ENABLED=false`
- `ALLOWED_ORIGINS`: only the intended Vercel Preview origin(s).

Leave these unset on the staging service:
- `SUPABASE_URL`, `SUPABASE_ANON_KEY` and all Supabase service-role keys.
- Pesapal credentials and IPN settings.
- Production email credentials and production service tokens.

Do not copy production environment variables into this service. In particular, never use the production Supabase connection string as the staging `DATABASE_URL`.

## 4. Vercel Preview

Use the existing Vercel project and Preview deployments for the `development` branch. Configure `NEXT_PUBLIC_KFI_API_URL` to the separate Render staging API URL. Do not add production Supabase credentials to Preview. Use only non-production test accounts and origins.

## 5. GitHub Actions secrets

Add the following repository secrets where required by the corresponding workflow:

- `KFI_STAGING_DATABASE_URL`: Neon connection string for `kfi_staging` using the restricted application role `kfi_staging_app`. Use for staging database audits, research scripts and the Render runtime; it must not point to production.
- `KFI_STAGING_MIGRATION_DATABASE_URL`: Neon connection string for `kfi_staging` using `kfi_staging_owner`. Use only for the manual schema-bootstrap workflow; never use it in the Render runtime.
- `KFI_STAGING_API_URL`: HTTPS hostname of the separate Render staging service.
- `KFI_STAGING_RENDER_DEPLOY_HOOK_URL`: deploy hook belonging only to the staging service.
- `KFI_DEV_E2E_BASE_URL`: HTTPS Vercel Preview URL from `development`, never the production domain.
- `KFI_STAGING_ADMIN_TOKEN`: staging-only super-admin token, only when using staging model artifact intake.
- `KFI_DEV_E2E_ADMIN_EMAIL` and `KFI_DEV_E2E_ADMIN_PASSWORD`: non-production browser acceptance account, only when running the admin browser workflow.
- `KFI_DEV_VERCEL_BYPASS_SECRET`: only when Preview protection is enabled.

Never paste secret values into chat or commit them. The existing production `DATABASE_URL` is reserved for the separately controlled, read-only production audit; it is not a staging credential.

## 6. Apply and verify the staging schema

A manual GitHub Actions workflow, **KFI isolated staging database bootstrap** (`.github/workflows/staging-database-bootstrap.yml`), has been added to the `development` branch.

Run it from **Actions → KFI isolated staging database bootstrap → Run workflow**:
- Branch: `development`.
- Confirm staging: `true`.

The workflow:
1. Validates that both supplied URLs point to the pinned KFI Neon staging host and database `kfi_staging`, with the expected `kfi_staging_owner` and `kfi_staging_app` roles.
2. Refuses Supabase or any other database target.
3. Applies migration files 001–029 in numeric order, with a SHA-256 migration ledger and per-file transaction.
4. Runs the read-only staging release audit.
5. Retains the audit JSON as a GitHub Actions artifact.

The workflow never reads the production `DATABASE_URL`, performs production migrations, enables payments, or changes production model traffic. The audit may report data/operational gaps while the schema is complete; an empty fixture catalogue is not full acceptance.

## 7. Deployment and smoke tests

Run **Deploy KFI staging API to Render** from GitHub Actions on `development` after the Render staging service and its dedicated deploy hook are configured. Verify:
- `GET /health` responds successfully.
- The Vercel Preview responds.
- Staging CORS permits only the intended Preview origin.
- The Render service uses the restricted Neon application role, not the migration-owner role.

The **KFI one-click platform completion** workflow also includes a separate aggregate-only production read-only audit. That job is independent of staging database bootstrap and must not be confused with staging acceptance.

## 8. Remaining acceptance boundaries

A complete schema is only the first staging gate. The new database begins empty. Still required before claiming full staging acceptance:
- Provider refresh and measured competition-season coverage.
- Bounded historical recovery and checkpoint verification.
- Feature snapshot generation and temporal-lineage review.
- Market experiment persistence and candidate ONNX intake validation.
- Authentication, entitlement and administrator browser journeys using non-production test accounts.
- Payment sandbox verification with payments disabled until the complete sandbox matrix passes.
- Scheduled worker execution, email delivery, backup/restore rehearsal and security review.

Keep live payments disabled, the production baseline forecast authoritative, and production model traffic behind a separate explicit approval. Do not merge to `main` or claim production readiness solely from a successful staging migration or audit.

## 9. One-run staging data and research completion

After the staging API is healthy and the isolated schema bootstrap has passed, dispatch **KFI staging data and model research completion** from GitHub Actions on the `development` branch (`.github/workflows/staging-data-research-completion.yml`).

Required repository secret:
- `KFI_STAGING_DATABASE_URL`: Neon `kfi_staging` URL using restricted role `kfi_staging_app`. The workflow validates the PostgreSQL scheme, Neon host suffix, database name and role before connecting. It does not read the generic production `DATABASE_URL`.

Default bounded inputs:
- Seasons: `2023-24,2024-25`.
- Competitions: `en.1,de.1,es.1,it.1,fr.1`.
- Maximum recovery datasets: 40 (workflow allows 1–100).
- Feature snapshots: latest 500 eligible fixtures (workflow allows 1–5000).

The workflow executes, in order:
1. Verifies staging identity and required tables.
2. Runs resumable OpenFootball historical recovery and rejects failed or unfinished dataset runs.
3. Builds leakage-aware feature snapshots using the complete fixture catalogue as historical context and checks temporal-order diagnostics.
4. Persists chronological market research experiment metadata. Research records are non-promotable.
5. Runs the read-only integrated staging release audit.
6. Retains recovery, feature, research and audit JSON reports as a 30-day artifact.

The run is a data/research milestone, not release acceptance. Review dataset-level gaps, expected competition-season coverage, feature completeness and source-time provenance, holdout metrics and calibration before any model decision. ONNX artifact intake, browser/customer journey tests, payment sandbox verification, worker/backup tests and human release approval remain separate gates. Payments stay disabled; no model serving pointer or production traffic is changed.

If a run is interrupted, use the persisted recovery job UUID with the recovery CLI's `--resume-job` option only against the same verified staging database. Do not rerun with production credentials.

