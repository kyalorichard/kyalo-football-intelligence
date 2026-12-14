# KFI consolidated release acceptance register

**Branch:** `development`  
**Assessment date:** 2026-12-14  
**Purpose:** one release-control view separating repository implementation from staging/production evidence.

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
| Market evaluation | Research-only chronological specialist evaluation for 1X2, totals, BTTS, Double Chance and Correct Score implemented | Calibration, common holdout comparison across all candidate families and production promotion evidence remain separate gates. Corners/cards require validated event data. |
| Model governance | Registry lifecycle, comparison evidence, audit trail, ONNX validation/intake and serving-pointer schema implemented | Live ONNX inference remains intentionally disconnected: no validated model artifact with an agreed feature/output contract has been accepted, and the serving pointer is not consumed by forecast generation. Existing baseline serving remains unchanged. |
| GPT match intelligence | Stored-evidence API and Match Centre panel implemented; not accepted as complete | Approved-source ingestion, publication/retrieval lineage, evidence-linked extraction, entity resolution, grounded Match Centre explanations and injection/cost controls remain to be implemented and tested. Current panel is read-only and only renders matching stored events. |
| Monitoring and backup | Workflow definitions exist for refresh, commercial workers and PostgreSQL backup | Secrets, AWS OIDC role, bucket, provider credentials and successful run/restore evidence must be verified in the target account. |

## 2. Canonical database migration order

The repository now has one unique migration sequence, 001–024:

- 001–017: commercial platform, payment, admin, marketing, support, customer alert and intelligence contracts.
- 018: historical recovery campaigns and dataset checkpoints.
- 019: structured historical recovery outcomes.
- 020: fixture-result adjudication ledger.
- 021: model-registry governance.
- 022: champion/challenger comparison evidence.
- 023: immutable ONNX artifact intake.
- 024: per-market model serving-pointer control plane.

The former duplicate-numbered model migrations have been replaced by 021–024. Apply the complete sequence from a clean staging baseline in the order documented in `docs/STAGING_DEPLOYMENT.md`. Do not assume an existing database has been migrated merely because the files exist.

## 3. Automated checks

For a release candidate, record the GitHub Actions result for the exact commit:

- `KFI commercial platform checks`: API compile/tests, web dependency audit, type check and Next.js build.
- `KFI quality checks`: shared Python compilation and unit tests.

A green run on a prior commit does not validate a later commit. The commit SHA and run URLs must be recorded with the release evidence.

## 4. Mandatory staging acceptance

All items below must be verified against the same staging release candidate:

- [ ] Apply migrations 001–024 in order to a dedicated staging database.
- [ ] Confirm `GET /health` and `GET /ready` return success; retain the readiness response.
- [ ] Configure staging Supabase auth, Render API environment and Vercel preview environment; verify registration, login, logout and password recovery.
- [ ] Run provider refresh and inspect per-provider health, coverage and reconciliation; document actual season/competition counts and gaps.
- [ ] Preview bounded historical recovery, then execute a staging-only import and verify job checkpoints, retries and imported fixture counts.
- [ ] Generate bounded feature snapshots on staging and verify idempotency, feature coverage and point-in-time restrictions.
- [ ] Exercise public fixtures, Match Centre, predictions, performance, coverage, premium entitlements, saved teams and alerts on desktop and mobile.
- [ ] Verify admin roles, audit events, fixture adjudication and model governance actions with separate test accounts.
- [ ] Verify ONNX intake rejects bad hashes and invalid models. Do not claim live model serving until an inference adapter consumes the serving pointer and fallback tests pass.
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

The repository now includes `api/scripts/audit_staging_release.py` and a manual GitHub Actions workflow named **KFI staging release acceptance audit**. The workflow reads only from the dedicated staging database secret `KFI_STAGING_DATABASE_URL`, emits a JSON acceptance report and retains it as an artifact. It is not an automated production approval. The report must be reviewed alongside browser, auth, payment, worker, provider and restore evidence.


## 8. Read-only staging API smoke checks

A manual GitHub Actions workflow, **KFI staging API smoke checks**, now runs read-only HTTP contract checks against a dedicated staging API origin. Configure the GitHub Actions secret `KFI_STAGING_API_URL` with the HTTPS origin of the staging API (not the production Render host), then run the workflow from `development`.

The script checks health, readiness, fixture search, competition facets, coverage, public predictions and performance. It validates both HTTP status and basic response contracts. It does not write to the database or create customer/payment records. A passing report is a public API smoke-test result only; authenticated browser journeys, model inference, provider refresh, worker delivery, payments and restore rehearsal remain separate acceptance gates.

Run locally only with an explicitly designated staging target:

```bash
KFI_ENVIRONMENT=staging KFI_STAGING_API_URL=https://your-staging-api.example.com python api/scripts/staging_api_smoke.py
```


## 9. Final code-side release gate added

A read-only HTTP smoke runner is available at `api/scripts/staging_api_smoke.py`. Its unit tests are in the shared root `tests/` suite so the quality workflow executes them. It verifies the health, readiness, fixture, competition, coverage, prediction and performance API response contracts without writes. The manual workflow `.github/workflows/staging-api-smoke.yml` requires the `KFI_STAGING_API_URL` secret and explicitly rejects the known production hosts.

This smoke runner does not replace the database audit or browser-level tests. Its workflow has been added but has not yet been run against a configured staging API.
