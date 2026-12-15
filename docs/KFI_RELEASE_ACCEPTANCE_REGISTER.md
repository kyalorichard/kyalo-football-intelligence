# KFI consolidated release acceptance register

**Branch:** `development`  
**Assessment date:** 2026-12-14  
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
| Market evaluation | Research-only chronological specialist evaluation for 1X2, totals, BTTS, Double Chance and Correct Score implemented | Calibration, common holdout comparison across all candidate families and production promotion evidence remain separate gates. Corners/cards require validated event data. |
| Model governance | Registry lifecycle, comparison evidence, audit trail, ONNX validation/intake and serving-pointer schema implemented | Live ONNX inference remains intentionally disconnected: no validated model artifact with an agreed feature/output contract has been accepted, and the serving pointer is not consumed by forecast generation. Existing baseline serving remains unchanged. |
| GPT match intelligence | Opt-in allowlisted RSS/Atom ingestion, publication/retrieval/extraction lineage, strict structured extraction, prompt-injection guard, prompt/model versioning, successful-result cache, token/latency/source-link diagnostics, exact canonical team identity matching, administrator entity review queue with audited canonical alias mapping, and read-only Match Centre panel implemented | Configure only approved feeds and credentials; complete the measured extraction evaluation set and review conflict cases; verify migration 025, scheduled execution and browser journeys in staging. No feed is enabled by default, no LLM runs on Match Centre page load, and extracted events never change statistical forecasts. |
| Monitoring and backup | Workflow definitions exist for refresh, commercial workers and PostgreSQL backup | Secrets, AWS OIDC role, bucket, provider credentials and successful run/restore evidence must be verified in the target account. |

## 2. Canonical database migration order

The repository now has one unique migration sequence, 001–027: Migration 026 adds persistent coverage alert episodes; migration 027 adds durable worker execution telemetry.

- 001–017: commercial platform, payment, admin, marketing, support, customer alert and intelligence contracts.
- 018–020: historical recovery jobs/outcomes and fixture-result adjudications.
- 021–024: model registry governance, comparison evidence, ONNX artifact intake and serving pointers.
- 025: operator-approved AI team alias registry.
- 026: persistent coverage operations alert episodes.
- 027: durable worker execution telemetry.
- 018: historical recovery campaigns and dataset checkpoints.
- 019: structured historical recovery outcomes.
- 020: fixture-result adjudication ledger.
- 021: model-registry governance.
- 022: champion/challenger comparison evidence.
- 023: immutable ONNX artifact intake.
- 024: per-market model serving-pointer control plane.
- 025: operator-approved AI team alias registry.
- 026: persistent coverage operations alert episodes.
- 027: durable worker execution telemetry.

The former duplicate-numbered model migrations have been replaced by 021–024. Apply the complete sequence from a clean staging baseline in the order documented in `docs/STAGING_DEPLOYMENT.md`. Do not assume an existing database has been migrated merely because the files exist.

## 3. Automated checks

For a release candidate, record the GitHub Actions result for the exact commit:

- `KFI commercial platform checks`: API compile/tests, web dependency audit, type check and Next.js build.
- `KFI quality checks`: shared Python compilation and unit tests.

A green run on a prior commit does not validate a later commit. The commit SHA and run URLs must be recorded with the release evidence.

## 4. Mandatory staging acceptance

All items below must be verified against the same staging release candidate:

- [ ] Apply migrations 001–027 in order to a dedicated staging database.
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

The repository retains a read-only database acceptance audit utility for controlled operator use. No new staging environment or staging deployment is being introduced; any production database operation requires explicit review and protection against writes.
