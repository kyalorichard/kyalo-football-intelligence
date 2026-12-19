# KFI API

## Render deployment

Configure the Render API service using the repository root as Root Directory, build command `pip install -r api/requirements.txt`, and start command `PYTHONPATH=api uvicorn app.main:app --host 0.0.0.0 --port $PORT`. If Root Directory is `api`, use `pip install -r requirements.txt` and `uvicorn app.main:app --host 0.0.0.0 --port $PORT` instead. See [the Render API deployment guide](../docs/RENDER_API_DEPLOYMENT.md). An explicit Start Command in the Render dashboard overrides the repository Procfile.

## Local development
1. Create a virtual environment.
2. Install: `pip install -r api/requirements-dev.txt`.
3. Configure values from `api/.env.example` in the backend environment.
4. Run from the repository root: `PYTHONPATH=api uvicorn app.main:app --reload --port 8000`.
5. Health check: `http://localhost:8000/health`.

## Kenya payments
Apply all numbered migrations `001` through `029` in numeric order before accepting the full commercial platform. Migration 025 adds the operator-approved AI team alias registry; migration 026 adds persistent provider and historical coverage alert episodes; migration 027 adds durable worker execution telemetry. Migration 017 links subscription terms to their originating payment orders; 018 and 019 define resumable historical recovery and structured dataset outcomes; 020 stores append-only fixture-result adjudications; 021–024 add model-registry governance, matched-cohort comparison evidence, immutable ONNX artifact intake and the desired serving-pointer control plane. The forecast worker consumes eligible serving pointers for shadow inference only; the existing baseline remains authoritative and no production traffic is routed to ONNX. Apply migrations 001–029 to the dedicated Neon staging database through the manual `KFI isolated staging database bootstrap` workflow (`.github/workflows/staging-database-bootstrap.yml`). It validates the exact staging host, `kfi_staging` database and separate credentials: `KFI_STAGING_MIGRATION_DATABASE_URL` uses `kfi_staging_owner` for schema changes, while `KFI_STAGING_DATABASE_URL` uses restricted role `kfi_staging_app` for audits and staging research writes. The workflow applies each migration transactionally and records checksums. Use only the restricted role for Render runtime. Production Supabase remains separate and must never be used as a migration test target. The integration-test workflows may continue using disposable local/CI PostgreSQL. Configure Pesapal sandbox credentials, register the public IPN endpoint using `python api/scripts/register_pesapal_ipn.py`, then set the returned `PESAPAL_IPN_ID`. Configure approved KES plan prices on the backend. See `docs/KFI_PAYMENT_INTEGRATION.md`.

Checkout amounts are selected from backend configuration; the browser never supplies the amount. Payment completion is confirmed by querying Pesapal's transaction-status endpoint from the IPN handler. The webhook accepts both GET query-string and JSON POST notifications; register the matching method with Pesapal. The first release grants a 30-day term; renewals are customer-initiated until recurring-card enrollment is explicitly enabled and tested with the merchant account.

## Commercial lifecycle workers
- Run `PYTHONPATH=api python api/scripts/subscription_reminders.py` once daily in UTC to deactivate expired terms, create 7/3/1-day reminders and queue expiry emails.
- Run `PYTHONPATH=api python api/scripts/email_outbox_worker.py` every 1-5 minutes to deliver queued messages through Resend. Configure `SUPABASE_SERVICE_ROLE_KEY`, `RESEND_API_KEY`, and `EMAIL_FROM` as server-side secrets only.
- See `docs/PHASE_2_COMMERCIAL_OPERATIONS.md` for customer cancellation/refund requests, admin approvals, settlement reconciliation and commercial analytics.
- Refunds are manually executed in the provider portal; the API records approval and completion references but does not claim to issue provider refunds automatically.


## Marketing and growth
- Apply `database/migrations/007_marketing_growth.sql` after migration 006.
- See `docs/KFI_MARKETING_GROWTH_STRATEGY.md` for the growth funnel, campaign objectives, channel strategy, KPI definitions, consent safeguards and implementation roadmap.
- Apply migrations 007-009 in order to create marketing campaign/event preferences, email outbox campaign linkage and secure unsubscribe-token storage. Apply migration 010 last for referral reward fulfilment controls.
- Users manage email, push and in-app marketing preferences through `/v1/account/marketing-preferences`. Email is opt-in only; absence of a preference row means no marketing email consent.
- Operations administrators publish an email campaign explicitly through `/v1/admin/marketing/campaigns/{campaign_id}/publish`. Only opted-in users in supported segments are queued. Delivery re-checks consent and campaign status at send time.
- Marketing emails include a single-use unsubscribe URL. The public confirmation page `/unsubscribe` posts the token to `/v1/marketing/unsubscribe`; the token is stored hashed and email consent is switched off.
- The current delivery implementation supports email only. Push, social, search and in-app campaigns remain planning/tracking channels. Scheduled future dispatch, A/B testing and automatic referral rewards are not enabled.

## Referral programme
- Members obtain a personal share code from `GET /v1/referrals/me`; the account workspace displays a shareable subscribe link.
- The subscribe page accepts an optional referral code and sends it with the checkout request. Self-referrals, inactive/expired codes, duplicate referrals and redemption-limit violations are rejected.
- Referral records remain pending until the Pesapal IPN handler confirms the qualifying payment. Failed checkouts are rejected; payment reversals reverse the qualified count.
- `GET /v1/admin/referrals` provides the administrator referral register. Rewards default to `none`; discounts, credits or membership days are not automatically granted by this implementation.


## Referral reward operations (migration 010)

Apply `database/migrations/010_referral_reward_fulfilment.sql` after migration 009. Operations administrators can configure a referral code's reward type/value, redemption cap, expiry and active/paused/expired status through `PATCH /v1/admin/referrals/{referral_code_id}`. Finance or operations administrators can mark an eligible qualified redemption as rewarded or rejected through `PATCH /v1/admin/referral-redemptions/{redemption_id}`.

Rewarded decisions require a fulfilment reference and are written to the administrator audit log. KFI does **not** automatically apply discounts, credits or membership extensions: staff must complete the approved reward using the appropriate billing/subscription process, then record its reference. Only qualified referrals with a non-`none` reward configuration can be processed. The operation is deliberately guarded against duplicate fulfilment by allowing transitions only from `qualified`.


## Customer watchlists and alerts
- Apply migrations 012 and 013 after migrations 001-011.
- Signed-in customers manage saved teams and competitions through `GET/POST/DELETE /v1/account/watchlist` and alert settings through `GET/PATCH /v1/account/alert-preferences`.
- The Next.js page is `/account/preferences`; the workspace navigation and dashboard link to it. Subscribers can save and remove forecast records in `/premium/predictions`; `GET /v1/account/saved-predictions` returns the user's saved forecast history, including older saved records.
- Run `PYTHONPATH=api python api/scripts/match_alert_worker.py` every five minutes. It dispatches saved-entity match-status, new-prediction and initial-settlement and settlement-correction notifications, using idempotent event keys. Email delivery is handed to the existing outbox worker.
- Quiet-hour settings are enforced by the scheduled worker using the saved IANA timezone and a durable pending-alert queue. Do not advertise quiet-hour suppression until that control is implemented and tested.

## Prediction evaluation and calibration gates
- `GET /v1/performance` reports market-specific accuracy, Brier score, log loss, reliability bins, expected calibration error and 95% Wilson intervals for accuracy where applicable.
- Calibration gate defaults: `KFI_CALIBRATION_MIN_SAMPLE=100`, `KFI_CALIBRATION_MAX_ECE=0.10`, `KFI_CALIBRATION_MAX_BRIER=0.25`. Override only through reviewed backend environment configuration.
- Gate statuses are `insufficient_evidence`, `review_required` or `candidate_for_review`. A candidate status is not model approval, calibration, or automatic deployment.
- Match Centre exposes persisted provider team statistics when `kfi_team_match_stats` exists; missing metrics are not inferred.


## Resumable historical recovery
Apply migration `018_historical_recovery_jobs.sql` to the isolated staging database before running the historical recovery CLI. Preview remains read-only. For a bounded staging import, use `python api/scripts/plan_historical_recovery.py --execute --seasons 2023-24,2024-25 --competitions en.1,de.1 --max-datasets 40 --confirm-staging`. Save the returned job UUID. Resume interrupted or failed datasets with `python api/scripts/plan_historical_recovery.py --resume-job <JOB-UUID> --confirm-staging`. Execution requires the staging environment marker, both explicit backfill flags, and a verified staging database URL. Completed datasets are skipped on resume; failed and unfinished datasets are retried through the standard idempotent ingestion path.


## Finalisation tools — feature and model evidence

- Read-only feature snapshot audit: `PYTHONPATH=api:. python api/scripts/build_feature_snapshots.py --report-only --limit 500`.
- Staging feature snapshot generation: set `KFI_ENVIRONMENT=staging`, `KFI_ALLOW_FEATURE_SNAPSHOT_WRITES=true`, verify the database target, then run `PYTHONPATH=api:. python api/scripts/build_feature_snapshots.py --limit 500 --confirm-staging`.
- Staging research experiment persistence: set `KFI_ENVIRONMENT=staging`, `KFI_ALLOW_MODEL_EXPERIMENT_WRITES=true`, verify the database target, then run `PYTHONPATH=api:. python api/scripts/run_market_research.py --minimum-rows 120 --confirm-staging`.

The feature build uses the complete loaded fixture catalogue as historical context while bounding only the target fixtures. The research script persists deterministic chronological experiment metadata into `kfi_model_experiments`; it does not create artifacts, promote models or change the live prediction engine. The Match Centre's optional source-linked news endpoint is `GET /v1/matches/{fixture_id}/intelligence`; it reads previously extracted evidence and does not make an LLM request at page-load time.


## Integrated staging release audit

Run a read-only acceptance audit after migrations and staging data setup:

```bash
KFI_ENVIRONMENT=staging DATABASE_URL="$KFI_STAGING_DATABASE_URL" \
  PYTHONPATH=api:. python api/scripts/audit_staging_release.py
```

The audit reports required schema, fixture/prediction volumes, historical recovery checkpoints, feature completeness and temporal provenance, persisted market experiments, model artifacts/serving pointers, stored AI events and payment release status. It does not modify the database and does not replace browser, authorization, payment sandbox, scheduled-worker or backup-restore testing.

The manual workflow **KFI isolated staging database bootstrap** runs this audit after applying migrations. It connects with `KFI_STAGING_DATABASE_URL` using the restricted `kfi_staging_app` role, and retains the JSON report as a workflow artifact.


## Staging ONNX candidate training

Use `python api/scripts/train_export_onnx_candidates.py --confirm-staging --stage-artifacts` only in the isolated staging environment. The command requires `KFI_ENVIRONMENT=staging`, `KFI_ALLOW_MODEL_EXPERIMENT_WRITES=true`, `KFI_STAGING_DATABASE_URL`, `KFI_STAGING_API_URL` and `KFI_STAGING_ADMIN_TOKEN`. Install `training/requirements.txt` first. The script trains and evaluates 1X2, Over/Under 2.5 and BTTS using the versioned `kfi_match_context@1.0.0` features, stores candidate experiments, and stages ONNX binaries through the super-admin artifact endpoint. It never sets calibration to passed, approves a model or activates production serving. A standalone GitHub Actions workflow for this ONNX candidate-export command is not currently present in `development`; do not assume the database-bootstrap workflow trains or registers models. Run candidate export only after the staging database migrations, staging API and staging admin token have been independently verified.

The artifact API validates the declared feature-set version, exact ordered feature list, market-specific output labels, tensor names, ONNX graph, and SHA-256 before immutable storage. Shadow inference requires an approved/production registry state and passed or audited calibration; candidate artifacts remain inactive.


The super-admin endpoint `POST /v1/admin/model-serving/{market}/activate` selects a validated, approved artifact for shadow inference only. The separate `POST /v1/admin/model-serving/{market}/production-traffic` endpoint enables or disables user-facing ONNX traffic. Enabling requires a production registry state, passed/audited calibration, a passing matched-cohort comparison, at least 100 successful shadow inferences in 30 days, zero unavailable results, p95 latency within `KFI_ONNX_MAX_P95_LATENCY_MS`, and explicit runtime-parity, fallback and rollback acceptance attestations. Migration 028 adds the default-off traffic gate. Registry rollback and retirement disable traffic and fall back to the baseline.


## Production read-only readiness audit

A manual GitHub Actions workflow, **KFI production read-only readiness audit**, runs `api/scripts/audit_production_readonly.py` using the existing `DATABASE_URL` repository secret. It requires `KFI_ENVIRONMENT=production` and `KFI_AUDIT_ACKNOWLEDGE_READ_ONLY=true`. The script starts a PostgreSQL READ ONLY transaction, verifies that the database confirms read-only mode, applies statement/lock timeouts and emits aggregate-only results. It does not write data, apply migrations, run workers, initiate payments or change model serving. The report is retained as a GitHub Actions artifact for 14 days.

Run it manually from GitHub Actions on the `development` branch after reviewing the workflow. Do not replace `DATABASE_URL` with an unverified value. A green database audit does not establish full production readiness.


The manual workflow **KFI isolated staging database bootstrap** (`.github/workflows/staging-database-bootstrap.yml`) applies migrations 001–029 transactionally and verifies the schema. Use the dedicated staging workflow for all staging writes.

For the complete staging data and research sequence, run **KFI staging data and model research completion** (`.github/workflows/staging-data-research-completion.yml`) on `development`. It uses only `KFI_STAGING_DATABASE_URL` (restricted `kfi_staging_app` role), performs a bounded resumable OpenFootball recovery, builds leakage-aware feature snapshots, persists chronological market research metadata and finishes with the read-only staging release audit. Inputs bound the selected seasons, competitions, dataset count and snapshot count. It retains JSON evidence as a workflow artifact. The workflow never reads the production `DATABASE_URL`, never enables payments, never registers/promotes ONNX artifacts and never changes production serving traffic. Configure the dedicated secret before dispatch; do not reuse the production database secret.