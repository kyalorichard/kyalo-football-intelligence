# KFI staging deployment runbook

This runbook deploys the commercial web app and API to isolated staging services. It does not authorize a production deployment, a production database migration, or live payments.

## Required staging services

1. A separate Supabase staging project (do not reuse production credentials or database).
2. A Render web service for the FastAPI API.
3. A Vercel project for the Next.js app, connected to this repository and the `development` branch.

Keep the existing Streamlit app independent. This staging deployment is the Next.js commercial frontend plus its API.

## 1. Supabase staging project

Create a new Supabase project dedicated to KFI staging. In its SQL Editor, apply all 28 migrations in this exact order:

- `database/migrations/001_commercial_platform.sql`
- `database/migrations/002_pesapal_payments.sql`
- `database/migrations/003_admin_control_centre.sql`
- `database/migrations/004_commercial_operations.sql`
- `database/migrations/005_customer_notifications.sql`
- `database/migrations/006_commercial_lifecycle.sql`
- `database/migrations/007_marketing_growth.sql`
- `database/migrations/008_marketing_delivery.sql`
- `database/migrations/009_marketing_unsubscribe.sql`
- `database/migrations/010_referral_reward_fulfilment.sql`
- `database/migrations/011_advertising_placements_and_events.sql`
- `database/migrations/012_customer_watchlists_and_alert_preferences.sql`
- `database/migrations/013_match_alert_worker_state.sql`
- `database/migrations/014_pending_alerts_quiet_hours.sql`
- `database/migrations/015_user_saved_prediction_history.sql`
- `database/migrations/016_integrated_intelligence_contracts.sql`
- `database/migrations/017_payment_subscription_link.sql`
- `database/migrations/018_historical_recovery_jobs.sql`
- `database/migrations/019_historical_recovery_outcomes.sql`
- `database/migrations/020_fixture_result_adjudications.sql`
- `database/migrations/021_model_registry_governance.sql`
- `database/migrations/022_model_comparison_evidence.sql`
- `database/migrations/023_model_artifact_intake.sql`
- `database/migrations/024_model_serving_pointers.sql`
- `database/migrations/025_ai_team_alias_registry.sql`
- `database/migrations/026_coverage_operations_alerts.sql`
- `database/migrations/027_worker_execution_telemetry.sql`
- `database/migrations/028_model_serving_traffic_approval.sql`

Verify all 28 migrations are applied in order and confirm `/ready` returns `status: ready`. Migration 028 adds the explicit default-off production traffic gate; it is separate from shadow pointer selection. The canonical tail is 018–020 historical recovery/adjudication, 021–024 model governance and artifact/serving contracts, 025 AI team aliases, 026 coverage alert episodes, 027 worker telemetry and 028 production traffic approval. Do not apply these migrations to production as part of this runbook.

Record the staging Project URL, anon/public key, and database connection string. Use the connection string intended for external server connections and keep its password private. Enable email/password authentication for staging and configure the staging site's allowed redirect URLs after the Vercel preview URL is known.

After applying migration 003, create the first administrator only by inserting the UUID of a trusted staging Supabase Auth user into `kfi_admin_users`. Example SQL (replace the placeholder with the authenticated user's UUID):

```sql
INSERT INTO kfi_admin_users (user_id, role, status)
VALUES ('<AUTH-USER-UUID>', 'super_admin', 'active');
```

Do not expose administrator role assignment through public registration. Sign in with that account and open `/admin`. The console manages subscription records, transaction visibility, advert campaign records and service-catalogue settings. Advert delivery/impression tracking and live provider payments are separate integrations; the admin console does not imply those are active.

The staging project may initially have no fixture or prediction records. An empty state is expected until a staging ingestion process has populated it.

## 2. Render API service

Create a new Render Web Service from this repository.

- Branch: `development`
- Root directory: repository root (`.`) so the API can import the shared `src/kfi` modelling package
- Runtime: Python
- Build command: `pip install -r api/requirements.txt`
- Start command: `PYTHONPATH=api:. uvicorn app.main:app --host 0.0.0.0 --port $PORT`
- Health check path: `/health`

Set these environment variables in Render:

- `DATABASE_URL`: staging Supabase PostgreSQL connection string
- `SUPABASE_URL`: staging Supabase Project URL
- `SUPABASE_ANON_KEY`: staging anon/public key
- `ALLOWED_ORIGINS`: retain the exact production origin(s) already used by the service; the API code separately allows only this KFI project's HTTPS Vercel preview hostname pattern. Do not replace or remove the production domain.
- `WEB_BASE_URL`: exact Vercel staging origin
- `PAYMENTS_ENABLED`: `false`
- `APP_VERSION`: `staging`

Leave all Pesapal credentials and IPN settings unset. Do not add production secrets to the staging service.

After deploy, verify `https://<render-service>.onrender.com/health` returns HTTP 200 and a JSON status of `ok`.

## 3. Vercel web project

Import the same repository into Vercel.

- Framework preset: Next.js
- Root directory: `web`
- Production branch: do not change it; use a Preview deployment from `development`
- Build command: default Next.js build
- Install command: `npm ci`

Set these Preview environment variables:

- `NEXT_PUBLIC_KFI_API_URL`: Render staging API URL, without a trailing slash
- `NEXT_PUBLIC_SUPABASE_URL`: staging Supabase Project URL
- `NEXT_PUBLIC_SUPABASE_ANON_KEY`: staging anon/public key

Do not set production environment variables for this preview. Redeploy the preview after setting variables.

Once the Vercel preview URL is available, add that exact origin to Render's `ALLOWED_ORIGINS`, and add the preview URL plus its authentication callback URLs to Supabase Auth URL Configuration. Redeploy the API after changing CORS.

## 4. Smoke tests

Run these checks against staging only:

1. Open `/health` on the API and confirm HTTP 200.
2. Open the Vercel preview and check the landing page at desktop and mobile widths.
3. Register a new staging test account and sign in/out.
4. Open Fixtures, Predictions, Performance and Coverage. Empty-data states are acceptable if staging has not been seeded; API errors are not.
5. Open a fixture's Match Centre when fixture data is present.
6. Confirm a non-subscriber cannot access `/premium/predictions` data.
7. Confirm no checkout is enabled and no payment provider is contacted.
8. Inspect Render and Vercel logs for CORS, authentication, database, or runtime errors.

## 5. Staging data

Only after the staging API, database and authentication checks pass, configure a staging-only fixture refresh process. Use a separate staging database URL and provider credentials. Never point staging ingestion at the production database.

## Security and release gates

- Keep `PAYMENTS_ENABLED=false`.
- Do not commit secrets or paste credentials into GitHub issues, chat, or source files.
- Do not run SQL migrations against production as part of staging setup.
- Do not merge the draft pull request or change the production domain during staging.
- Do not describe the app as production-ready until browser testing, authorization checks, data ingestion, monitoring and payment sandbox testing have passed.


### Migration 020 — fixture result adjudications

Apply `database/migrations/020_fixture_result_adjudications.sql` before using the operations-admin score adjudication controls. Verify that `kfi_fixture_adjudications` exists and is included in the API readiness probe. Decisions are stored separately from provider fixture payloads and prediction history; each decision and withdrawal also creates an administrator audit-log entry. Do not backfill decisions automatically.


### Model governance migrations 021–024

Apply migrations 021–024 after migration 020, in order. They add model-registry lifecycle constraints, immutable champion/challenger comparison evidence, integrity-checked ONNX artifact intake and per-market serving pointers. The forecast worker now reads only eligible, approved/calibrated pointers and runs the matching ONNX model in shadow mode. Shadow outputs are recorded for evaluation; the existing baseline remains authoritative and no user-facing traffic is switched. Do not describe a staged artifact, candidate registry record or shadow result as a production model deployment.


### Staging intelligence validation

After applying migrations 001–028 and confirming `/ready`:

1. Preview historical recovery and verify the configured catalogue scope before any backfill.
2. Generate feature snapshots only after setting `KFI_ENVIRONMENT=staging`, `KFI_ALLOW_FEATURE_SNAPSHOT_WRITES=true`, and explicitly confirming the staging database target. Use the full loaded fixture catalogue as history; keep the target limit bounded.
3. Run the read-only feature audit with `PYTHONPATH=api:. python api/scripts/build_feature_snapshots.py --report-only --limit 500`. Review missing features, temporal order and source availability unknowns.
4. Persist research-only market experiments only after setting `KFI_ENVIRONMENT=staging`, `KFI_ALLOW_MODEL_EXPERIMENT_WRITES=true`, and passing `--confirm-staging`. Verify deterministic experiment IDs and holdout windows in `kfi_model_experiments`.
5. Configure only permitted HTTPS RSS/Atom feeds with an explicit hostname allowlist. Run the opt-in AI cycle in staging, then verify source-linked event records and the Match Centre `/intelligence` endpoint. Do not treat extracted reports as verified facts.
6. Run the manual GitHub Actions workflow **KFI staging ONNX candidate training** only after configuring the dedicated staging secrets listed below. It builds leakage-aware 1X2, Over/Under 2.5 and BTTS candidates, evaluates disjoint chronological train/calibration/test cohorts, registers candidate experiments and stages ONNX binaries. Calibration remains pending manual review; no model is approved or activated.


### Consolidated release audit

After applying migrations, importing the staging fixture catalogue and running the required staging workflows, run:

```bash
KFI_ENVIRONMENT=staging DATABASE_URL="$KFI_STAGING_DATABASE_URL" PYTHONPATH=api:. \
  python api/scripts/audit_staging_release.py
```

This is read-only. It reports schema completeness, data volumes, recovery campaigns/checkpoints, feature missingness and temporal source-lineage status, experiment manifests, model artifact/serving-pointer state, stored AI events, payment configuration and persistent coverage-alert episodes. Review active critical/warning alerts and notification timestamps in the report; zero active alerts alone is not proof of provider health. It does not mutate staging data.

Alternatively, run the manual GitHub Actions workflow **KFI staging release acceptance audit** from `development`. It requires the GitHub secret `KFI_STAGING_DATABASE_URL` and stores the JSON report as a workflow artifact. Never point this workflow at production.


### Migration 026 — persistent coverage operations alerts

Apply `database/migrations/026_coverage_operations_alerts.sql` after migration 025. It creates the durable alert-episode state used by `api/scripts/coverage_alert_worker.py` and the Administrator Operations Centre. Run the worker only against a local or staging database after the migration is applied. The GitHub Actions workflow `KFI coverage operations alerts` requires the dedicated `KFI_STAGING_DATABASE_URL` secret and never falls back to the generic production database secret. It can be run manually; its 15-minute schedule remains disabled unless the repository variable `KFI_ENABLE_STAGING_COVERAGE_ALERTS=true` is explicitly set after staging migration, recipient and notification checks. The worker queues in-app notices and opted-in email; the email outbox worker handles delivery. Do not schedule it against production without a separate release decision.


### Staging ONNX candidate training and artifact intake

The repository includes `api/scripts/train_export_onnx_candidates.py` and the manual workflow `.github/workflows/staging-onnx-candidates.yml`. It uses only `KFI_STAGING_DATABASE_URL`, requires `KFI_ENVIRONMENT=staging`, `KFI_ALLOW_MODEL_EXPERIMENT_WRITES=true` and `--confirm-staging`, and refuses to use the generic production database setting.

Configure these GitHub Actions secrets before running the workflow:

- `KFI_STAGING_DATABASE_URL`: external PostgreSQL connection string for the isolated staging Supabase project.
- `KFI_STAGING_API_URL`: HTTPS base URL for the Render staging API.
- `KFI_STAGING_ADMIN_TOKEN`: short-lived access token for a staging super-admin account.

The workflow creates three market-specific LogisticRegression pipelines using the versioned 14-feature `kfi_match_context@1.0.0` contract, median imputation and standardisation. It preserves whole kickoff-date cohorts across chronological train, calibration-assessment and final-test windows, with at least 100 final-test rows. For each market it also evaluates the existing Poisson baseline on the identical test fixtures using strictly pre-kickoff history, then persists both experiments so the admin can create a matched-cohort champion/challenger comparison. Binary class order is explicitly aligned to the serving adapter (Over then Under; Yes then No). It validates exported ONNX graphs with ONNX Runtime, persists candidate experiments and candidate registry entries, then stages the artifact through the authenticated API.

For a guarded Render staging API deployment, configure `KFI_STAGING_RENDER_DEPLOY_HOOK_URL` (Render's deploy hook URL) and `KFI_STAGING_API_URL` (the staging service HTTPS hostname) as GitHub Actions secrets. Run **Deploy KFI staging API to Render** manually from `development`. The workflow rejects the known production API hostname, triggers only the staging deploy hook, and polls `/health` before succeeding. It does not deploy the Vercel frontend or change production.
The script does not fit a post-hoc calibration transform and always leaves registry calibration status as `pending`. Review calibration/test metrics, sample sizes, data lineage and matched-cohort comparison evidence before changing that state. Candidate registration and artifact staging do not create a serving pointer, approve the model, or change production forecasts. The workflow retains the manifest and ONNX files as a 30-day artifact.

For administrator browser acceptance, set `KFI_DEV_E2E_BASE_URL` to the HTTPS Vercel **preview** URL for the `development` deployment, never `https://football.richardkyalo.com` or another production hostname. Keep `KFI_DEV_E2E_ADMIN_EMAIL`, `KFI_DEV_E2E_ADMIN_PASSWORD` and `KFI_DEV_VERCEL_BYPASS_SECRET` as GitHub Actions secrets. The workflow intentionally refuses a production URL; correct the secret before rerunning browser acceptance.

Before running, verify migrations 016, 021, 022, 023 and 024 are applied in staging and that the fixture catalogue contains sufficient completed matches and class diversity. The workflow fails closed if any market lacks the configured minimum train, calibration or test sample size.


### Model serving approval and rollback

After a candidate has been registered, independently reviewed and moved to the approved registry state, a super-admin may call `POST /v1/admin/model-serving/{market}/activate` to select its validated artifact for shadow inference. This endpoint performs artifact integrity, feature/output contract, runtime readiness and CPU smoke-inference checks. It always sets `traffic_enabled=false`.

Only after shadow inference has at least 100 successful observations in the preceding 30 days, zero unavailable attempts, p95 latency below `KFI_ONNX_MAX_P95_LATENCY_MS` (default 250 ms), a passing matched-cohort comparison with at least 100 test rows, and explicit runtime-parity, fallback and rollback test attestations may a super-admin call `POST /v1/admin/model-serving/{market}/production-traffic` with `enabled=true`. The staging release ID and SHA-256 of the acceptance report are recorded in the serving audit. Disabling traffic immediately restores baseline forecasts on the next generation cycle. Registry retirement/rejection and rollback also disable traffic; rollback selects the target artifact for shadow revalidation only.
