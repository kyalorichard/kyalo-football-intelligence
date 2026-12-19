# KFI consolidated release acceptance register

**Branch:** `development`  
**Assessment date:** 2026-12-17  
**Purpose:** one release-control view separating repository implementation from production evidence.

This register is intentionally conservative. A route, migration, workflow or UI in GitHub is evidence of implementation only; it is not proof that a database migration has been applied, a worker has run, a provider has returned data, or a deployment is healthy.

## 1. Repository implementation status

| Workstream | Repository status | Acceptance boundary |
|---|---|---|
| Commercial frontend and API | Implemented foundation | Exact deployed origin, auth callbacks, API health and browser journeys still require environment verification. |
| Subscriptions and Pesapal integration | Implemented with guarded webhook verification and payment-order linkage | Keep `PAYMENTS_ENABLED=false` until merchant configuration and sandbox success, pending, failure, duplicate notification and reversal tests pass. |
| Admin operations | Implemented foundation for customers, users, subscriptions, payments, adverts, marketing, services, audit and operations | Verify role boundaries and every admin journey against staging. |
| Customer watchlists and alerts | API, preferences, durable state and scheduled worker code present | Confirm GitHub secrets, successful scheduled runs, email provider delivery and user-facing alert journeys. |
| Provider registry and coverage | Provider metadata, freshness/health status, historical completeness and reconciliation reporting implemented | Current completeness is bounded by configured source inventories; it is not a claim of worldwide coverage. |
| Historical recovery | Bounded preview, explicit staging-only execution, persistent campaigns, dataset checkpoints and structured outcomes implemented | Apply migrations 018–019 to staging, preview the plan, then execute only against a verified staging database. No historical recovery is claimed complete. |
| Fixture identity and result governance | Conflict evidence and append-only, auditable result adjudications implemented | Apply migration 020 before using the adjudication controls. Adjudications do not rewrite provider payloads or historical predictions. |
| Feature snapshots | Deterministic, kickoff-aware generation, idempotent persistence, feature missingness diagnostics, source timestamp availability reporting and reproducible experiment persistence implemented | Source publication/retrieval times are available only when providers supply them. Staging snapshots and experiment manifests have not yet been generated. |
| Market evaluation | Research-only chronological specialist evaluation for 1X2, totals, BTTS, Double Chance and Correct Score implemented; scheduled ML cycle now also records a disjoint train/calibration/final-test evaluation for 1X2, Over 2.5 and BTTS Yes, with raw versus calibrated Brier/log-loss/ECE diagnostics and fail-closed handling | Development quality checks passed on earlier integration commits; final CI validation of the current head is still pending. Actual fixture-catalogue evaluation, common holdout comparison across all candidate families and production promotion evidence remain separate gates. Corners/cards require validated event data. |
| Model governance | Registry lifecycle, comparison evidence, audit trail, ONNX validation/intake and serving-pointer schema implemented; scheduled research reports persist both chronological experiment and three-window calibration records | Governed ONNX shadow inference is integrated for 1X2, Over/Under 2.5 and BTTS; only eligible serving pointers are loaded, and artifact identity/results are recorded alongside baseline forecasts. The baseline remains authoritative. A staging-only training/export workflow now creates and stages candidates using the exact feature/output contract, but it has not yet been run against the isolated staging fixture catalogue. No real-data artifact has been accepted, no calibration status has passed independent review, and no production traffic has been switched. |
| GPT match intelligence | Opt-in allowlisted RSS/Atom ingestion, publication/retrieval/extraction lineage, strict structured extraction, prompt-injection guard, prompt/model versioning, successful-result cache, token/latency/source-link diagnostics, exact canonical team identity matching, administrator entity review queue with audited canonical alias mapping, and read-only Match Centre panel implemented | Configure only approved feeds and credentials; complete the measured extraction evaluation set and review conflict cases; verify migration 025, scheduled execution and browser journeys in staging. No feed is enabled by default, no LLM runs on Match Centre page load, and extracted events never change statistical forecasts. |
| Monitoring and backup | Workflow definitions exist for refresh, commercial workers and PostgreSQL backup | Secrets, AWS OIDC role, bucket, provider credentials and successful run/restore evidence must be verified in the target account. |

## 2. Canonical database migration order

The repository contains one unique, ordered migration sequence, 001–029. The isolated Neon staging database has successfully applied and verified all 34 required tables. Apply every migration in ascending order on any newly provisioned environment. Migration 028 adds the explicit default-off production serving traffic gate; migration 029 adds fixture and prediction-ledger storage. The complete filename list is maintained in `docs/STAGING_DEPLOYMENT.md`.

| Range | Purpose |
|---|---|
| 001–017 | Commercial platform, payments, administration, marketing, support, customer alerts and shared intelligence contracts |
| 018–020 | Historical recovery campaigns/checkpoints, structured recovery outcomes and fixture-result adjudications |
| 021–024 | Model registry governance, champion/challenger evidence, ONNX artifact intake and per-market serving pointers |
| 025 | Operator-approved AI team alias registry |
| 026 | Persistent coverage operations alert episodes |
| 027 | Durable background-worker execution telemetry |
| 028 | Default-off production model-serving traffic approval |
| 029 | Fixture catalogue and prediction ledger storage contracts |

The former duplicate-numbered model migrations have been replaced by canonical versions 021–024. Migration 028 separates shadow pointer activation from production traffic approval and defaults traffic to off. Migration 029 provides the fixture catalogue and prediction ledger contracts. The staging bootstrap workflow completed migrations 001–029 and verified 34/34 required tables; retain the workflow artifact as evidence. Do not assume another environment has been migrated merely because the SQL files exist.

## 3.1 ML integration update — 2026-12-16

- Scheduled research now invokes `evaluate_market_three_way_calibration` whenever `KFI_ML_RESEARCH_ENABLED=true`.
- The evaluator uses non-overlapping chronological training, calibration and untouched final-test windows, preserving complete date cohorts.
- Platt calibration is fitted only on the middle window; final-test diagnostics compare raw and calibrated Brier score, log loss and ECE.
- Both research reports are persisted as separate idempotent records in `kfi_ml_experiment_runs`.
- Empty/insufficient data and evaluation exceptions are recorded as non-promotable outcomes. The production forecast engine and model-serving pointer are not changed.
- Verification on commit `f80711f825ca3f2ef2370142b819361a2e63d80e`: Python compilation and model unit tests passed. Commercial checks (API tests, web dependency audit, type check and Next.js build) passed on the preceding commit `b6dcd6bc25abf30272025bd2a3b95973799c8243`; the final documentation-only commit was covered by the latest quality run.
- No staging database migration, real-data ONNX candidate training, candidate artifact registration, calibration approval, successful final browser acceptance or production inference activation is claimed until the corresponding staging workflow and service checks complete.

## 3. Automated checks

For a release candidate, record the GitHub Actions result for the exact commit:

- `KFI commercial platform checks`: API compile/tests, web dependency audit, type check and Next.js build.
- `KFI quality checks`: shared Python compilation and unit tests.

A green run on a prior commit does not validate a later commit. The commit SHA and run URLs must be recorded with the release evidence.

## 4. Mandatory staging acceptance

All items below must be verified against the same staging release candidate:

- [x] Apply migrations 001–029 in order to the dedicated Neon staging database; 34/34 required tables verified. Re-verify the migration ledger for any other environment.
- [ ] Confirm `GET /health` and `GET /ready` return success; retain the readiness response.
- [ ] Configure staging Supabase auth, Render API environment and Vercel preview environment; verify registration, login, logout and password recovery.
- [ ] Run provider refresh and inspect per-provider health, coverage and reconciliation; document actual season/competition counts and gaps.
- [ ] Preview bounded historical recovery, then execute a staging-only import and verify job checkpoints, retries and imported fixture counts.
- [ ] Generate bounded feature snapshots on staging and verify idempotency, feature coverage and point-in-time restrictions.
- [ ] Exercise public fixtures, Match Centre, predictions, performance, coverage, premium entitlements, saved teams and alerts on desktop and mobile.
- [ ] Verify admin roles, audit events, fixture adjudication and model governance actions with separate test accounts.
- [ ] Verify migrations 023–024 in staging and verify the serving-pointer diagnostics and immutable artifact tables.
- [ ] Run the staging ONNX candidate training workflow with the dedicated staging database/API/admin secrets; review the generated manifest and all three market metrics.
- [ ] Verify artifact intake rejects bad hashes, invalid ONNX graphs, wrong feature order, wrong tensor names and market output-label mismatches.
- [ ] Register and compare candidates on matched holdout cohorts; complete independent calibration review, runtime parity, latency, fallback and rollback tests. Keep user traffic on the baseline until super-admin approval and release acceptance.
- [ ] Verify transactional email and match alert delivery using non-production recipients.
- [ ] Verify subscription lifecycle, cancellation/refund records, advert operations and revenue reconciliation.
- [ ] Keep payments disabled until the complete Pesapal sandbox matrix passes.
- [ ] Verify scheduled workflow runs, logs, backup object retention and a restore rehearsal.
- [ ] Complete security checks for auth boundaries, entitlement enforcement, admin authorization, webhook verification, CORS, rate limits and secret exposure.
- [ ] Record unresolved defects and obtain an explicit release decision.

## 5. Release decision

**Current decision: NOT YET ACCEPTED FOR PRODUCTION.**

The repository contains substantial implemented functionality, but the following external and integration gates are not established by source code alone: staging migrations, staging/production deployments, real provider credentials and coverage, scheduled worker execution, backup/restore evidence, full GPT integration, live model inference integration, browser end-to-end tests and Pesapal sandbox verification.

Keep work on `development`. Do not merge to `main`, enable live payments, switch model serving, or describe the platform as production-ready until the staging acceptance checklist is evidenced for one exact candidate commit.


## 6. Consolidated finalisation additions

The current development branch additionally includes:

- Feature-level completeness and temporal-lineage diagnostics. Source publication/retrieval times are reported only when supplied by source provenance; unknown values remain unknown.
- A read-only feature audit mode and a corrected feature snapshot builder that uses the full loaded catalogue as history while bounding only the target fixture batch.
- A staging-only reproducible market-research persistence script that writes deterministic experiment manifests to `kfi_model_experiments`, with idempotent insert and no promotion side effects.
- A read-only Match Centre AI evidence endpoint and frontend panel. It only displays stored extracted events matching the fixture's exact home/away team names; it does not invoke an LLM on page load or alter forecasts.

These code paths require the staging acceptance tests in section 4. In particular, the new scripts have not been executed against the user's staging database, and the news panel remains empty until feed configuration, an enabled enrichment cycle and matching source events exist.


## 7. Read-only staging audit automation

The repository retains a read-only database acceptance audit utility for controlled operator use. No new staging environment or staging deployment is being introduced; any production database operation requires explicit review and protection against writes.


## Deployment blockers and current operational status

- The API code contains a narrow HTTPS Vercel preview-origin allowlist while preserving explicit `ALLOWED_ORIGINS` entries. Render must deploy the updated `development` revision before this policy is active.
- The administrator browser workflow now reads `KFI_DEV_E2E_BASE_URL` from the repository secret and scopes the Vercel protection-bypass header to that preview origin only. The latest browser run correctly stopped at its safety check because the configured URL resolves to the production domain `football.richardkyalo.com`. Update the secret to the current non-production Vercel preview URL, retain the production-domain rejection, and rerun browser acceptance. Do not point this workflow at production.
- The standalone staging ONNX candidate-training workflow is not present in the current `development` workflow directory; the candidate CLI exists but is not yet wired to a dedicated training workflow. A separate Neon staging database was provisioned on 2026-12-16. The manual workflow `.github/workflows/staging-database-bootstrap.yml` has been added to apply migrations 001–028 after `KFI_STAGING_MIGRATION_DATABASE_URL` (owner role) and `KFI_STAGING_DATABASE_URL` (restricted application role) are configured. Neither migration acceptance nor candidate artifact registration is complete yet.
- The ONNX candidate training test fixture was corrected to provide sufficient observations in each chronological window. The latest quality run on commit `89b4896ba10a284d8e779bdd2b48a06efc5c7e48` passed compilation and all model unit tests. The commercial platform checks passed on commit `553bf4f5569443348fe8668ba35f8ab9c7175281`; the API test job also passed on the preceding integration candidate.
- Vercel previously returned a build-rate-limit failure. This is an account/build-quota condition, not a code fix; retry the development deployment when Vercel permits another build. The updated API also requires a development Render deployment before browser/API integration can be accepted.
- Staging migrations, provider refresh, historical recovery, feature snapshot generation, full administrator/member browser journeys, scheduled workers, backup/restore, GPT feed evaluation, live model inference parity and Pesapal sandbox verification remain unaccepted. Payments remain disabled, baseline forecasts remain authoritative, and production release is not approved.


## 8. Production read-only readiness audit — 2026-12-16

A separate production-safe audit is available at `api/scripts/audit_production_readonly.py`, with a manual GitHub Actions entry point at `.github/workflows/production-readonly-audit.yml`.

- It uses the existing repository Actions secret `DATABASE_URL`; it does not require or create staging credentials.
- It requires `KFI_ENVIRONMENT=production` and an explicit read-only acknowledgement.
- The first database command sets the PostgreSQL transaction to READ ONLY; a read-only state check must pass before audit queries proceed.
- It applies short statement and lock timeouts and reports aggregate counts/statuses only. It does not select customer identities, email addresses or payment details.
- It performs no migrations, provider refresh, worker execution, model training/registration, payment actions or model traffic changes.
- The workflow is manual and retains a JSON artifact for 14 days.

The audit has been committed to `development`, but has **not yet been executed against the production database**. A workflow run and its artifact are required before reporting production database findings. A successful database audit is not full production acceptance; API health, browser journeys, provider freshness, security and backup restoration remain separate gates.

## 7. Consolidated staging completion workflow — 2026-12-16

The manual GitHub Actions workflow **KFI consolidated staging completion** (`.github/workflows/staging-completion.yml`) now runs the staging release sequence as one controlled pipeline:

1. Verify isolated staging database/API/admin configuration and `/health` plus `/ready`.
2. Refresh the staging fixture catalogue and produce a bounded OpenFootball historical-recovery plan. Historical recovery execution is an explicit workflow input and defaults to off.
3. Generate up to 5,000 leakage-aware feature snapshots and retain feature-lineage diagnostics.
4. Train, compare and stage ONNX candidates for 1X2, Over/Under 2.5 and BTTS, retaining model artifacts and evaluation evidence. Candidate calibration remains pending; no serving pointer or production traffic is activated.
5. Run API, payment and subscription regression tests with `PAYMENTS_ENABLED=false`.
6. Run administrator browser acceptance only against the configured Vercel preview origin, never the production domain.
7. Produce a final read-only staging acceptance report containing stage outcomes.

Required GitHub Actions secrets: `KFI_STAGING_MIGRATION_DATABASE_URL`, `KFI_STAGING_DATABASE_URL`, `KFI_STAGING_API_URL`, `KFI_STAGING_ADMIN_TOKEN`, `KFI_STAGING_RENDER_DEPLOY_HOOK_URL`, `KFI_DEV_E2E_BASE_URL`, `KFI_DEV_E2E_ADMIN_EMAIL`, and `KFI_DEV_E2E_ADMIN_PASSWORD`; set `KFI_DEV_VERCEL_BYPASS_SECRET` when preview protection is enabled. `KFI_STAGING_FOOTBALL_DATA_TOKEN` is optional when the selected staging provider requires it; configure the provider list separately as repository variable `KFI_STAGING_DATA_PROVIDERS` (defaults to OpenFootball). The staging API URL must be the separate Render staging service; the browser URL must be this project's Vercel preview. Do not paste secrets into chat or commit them.

The workflow does not apply SQL migrations, deploy or modify production services, enable production payments, activate model traffic, or run real-money transactions. Staging migrations 001–028 must already be applied to the isolated staging database. Payment regression tests are simulated/unit tests; Pesapal sandbox checkout and callback verification remain a separate explicit staging acceptance gate. A successful workflow is necessary evidence, not by itself a production release approval.


## Environment architecture update — 2026-12-16

KFI retains the existing production Supabase project and now also has a separate Neon staging PostgreSQL project (`kfi-staging`, database `kfi_staging`) provisioned on 2026-12-16. The staging database is empty and its migrations have not yet been applied. The new manual bootstrap workflow validates the pinned Neon host/database/owner role and applies migrations 001–028 with a SHA-256 ledger. GitHub secret configuration and the workflow run remain outstanding. The existing **KFI one-click platform completion** workflow continues to provide stateless Render health/CORS and Vercel Preview smoke checks plus a separate production read-only audit; it does not perform staging database migrations or database-backed acceptance. Never point staging services or tests at production.


## 9. Staging evidence update — 2026-12-17

The staging data/research workflow completed successfully on commit `8b66de9497327b23a874ddf43843569ffeb64d43` (run [50048226657](https://github.com/kyalorichard/kyalo-football-intelligence/actions/runs/50048226657)).

- 34/34 required tables present.
- 10/10 selected OpenFootball datasets completed; 3,504 fixtures imported across five countries, ten competitions and two seasons.
- 500 feature snapshots inserted with 100% feature completeness, zero temporal-order violations and source availability timestamps on all 500.
- Three research-only experiments persisted for 1X2, Over 2.5 and BTTS. Training ended 2025-02-08 and holdout began 2025-02-09.
- No prediction ledger records, ONNX artifacts, serving pointers, worker execution history or payment orders were present. Production traffic was not routed and payments remained disabled.
- The read-only audit status was `schema_ready_needs_acceptance`; it explicitly requires competition-season source inventory reconciliation, browser journeys, worker delivery evidence, payment sandbox tests, security checks and backup restoration.

The staging audit has since been improved to expose represented competition-season cohorts and per-market experiment evidence, and its experiment-count aggregation bug has a regression test. See `docs/KFI_SITE_TEST_READINESS.md` for the site testing handoff and exact non-production configuration requirements.

This evidence establishes that the bounded staging data/research pipeline ran successfully. It does not establish full website acceptance or production readiness.
