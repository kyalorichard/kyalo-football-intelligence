# KFI Integrated Implementation Roadmap

**Working branch:** `development`  
**Baseline commit:** `0df2f1ff8be8ec2a2e0cf239e6778612b956e9f9`  
**Reviewed:** 2026-12-14  
**Scope:** WP0–WP5, delivered as one integrated programme on the existing branch.

## Delivery principles

1. Keep `development` as the sole active working branch. Do not create feature branches or merge to `main` without a separate release decision.
2. Extend existing provider, model, API, frontend and administrator modules. Avoid parallel implementations of capabilities already present.
3. Preserve provider provenance and missing-value semantics. Missing statistics are null, not zero; ambiguous identities are reviewed, not fuzzy-merged.
4. Enforce chronology in every training, feature-generation and evaluation path. A fixture may only use information available before its kickoff; simultaneous kickoff timestamps stay in the same split.
5. Treat model probabilities as experimental until market- and competition-specific out-of-sample calibration gates pass.
6. Keep GPT outputs evidence-linked and structured. GPT may extract, classify and explain source material; it must not fabricate fixture facts, scores, statistics or model probabilities.
7. Keep paid features and payments disabled until security, sandbox and staging acceptance gates pass.
8. A committed implementation is not operational acceptance. Database migration state, scheduled jobs, provider credentials, external integrations and deployed environment behaviour must be verified separately.

## WP0 — Architecture and audit (Days 1–3)

### Existing baseline

- Commercial web: Next.js in `web/`; deployed web origin is documented as `https://football.richardkyalo.com`.
- API: FastAPI in `api/`; production API URL documented as `https://kyalo-football-intelligence-1.onrender.com`.
- Shared intelligence: `src/kfi/` contains provider, ingestion, identity, storage, model and operational code.
- Research workspace: Streamlit in `app/`; retain separately from the commercial deployment.
- Database: PostgreSQL/Supabase migrations `001–017` are present in the current working history. Migration 016 creates the shared intelligence contracts; migration 017 links each subscription to its originating payment order.
- Existing API surfaces include fixtures, competitions, coverage, overview, predictions, match intelligence, performance/backtests, premium predictions, accounts, watchlists, alerts, saved predictions, subscriptions, payments, administration, advertising, marketing, referrals and support.
- Existing automated checks cover API compilation/tests, frontend type checking, production build and dependency audit.

### Contract and audit work

- Maintain a route-to-screen register with request/response schema, authentication, entitlement, role, pagination and loading/empty/error behaviour.
- Maintain provider contracts: provider identity, authentication mode, rate-limit/quota metadata, supported competitions/seasons, freshness expectations, provenance and failure classification.
- Maintain model contracts: feature cutoff, training window, competition/season scope, model version, market, probabilities, calibration state, evidence sample and data cutoff.
- Maintain database contracts: migration order, foreign keys, unique/idempotency keys, status transitions and retention expectations.
- Maintain one canonical prediction response contract for public, premium and match-centre consumers. Do not let each page recompute probabilities independently.
- Verify current database migration state against files 001–017; repository presence is not proof of deployment.
- Inventory every scheduled workflow, required secret, schedule, target environment, last successful run and alert destination.

### WP0 acceptance

- [ ] Architecture and dependency map reviewed.
- [ ] Frontend/API route contract inventory complete for priority journeys.
- [ ] Database migration inventory reconciled with staging.
- [ ] Provider and model interfaces documented and versioned.
- [ ] Operational jobs, secrets and schedules inventoried.
- [ ] Risks and owners recorded before feature expansion.

## WP1 — Data intelligence (Week 1–2)

### Reuse

The existing OpenFootball, football-data.org and opt-in API-Football adapters, season/competition coverage matrix, dataset-level expected-versus-represented audit, provenance fields, provider-run telemetry, fixture validation and conservative identity review are the baseline.

### Deliverables

- Versioned source registry: provider, adapter, credentials required, licence/redistribution constraints, operator-confirmed rate limits/quota, coverage, configurable freshness SLA, supported data types and operational owner. Admin registry now exposes optional `KFI_SOURCE_QUOTAS_JSON` and `KFI_SOURCE_FRESHNESS_SLA_HOURS_JSON` settings; these do not imply provider quotas are automatically discovered.
- Standard provider adapter interface with consistent discovery, fetch, normalization, validation, retry/backoff and telemetry semantics.
- Bounded OpenFootball historical recovery CLI with season/competition filters, dry-run preview, 250-dataset cap, explicit staging-only execution safeguards and idempotent upserts; persistent per-dataset resume checkpoints are implemented in migration 018 and the staging-gated recovery CLI.
- Provenance lineage from raw provider response through normalized fixture/result, canonical identity, feature row and prediction.
- Coverage monitoring for expected versus observed fixtures, missing seasons/datasets, empty datasets, failed imports, stale sources and conflicting provider records.
- Visible actionable health states for provider failure, partial runs and stale data, with machine-readable alert reasons; external alert delivery and quota-exhaustion notifications remain follow-on work.
- Explicit licence and source attribution metadata before data is exposed commercially.

### WP1 acceptance

- [x] Repeat imports use the existing idempotent fixture merge/upsert path; bounded recovery preview and staging-only execution are implemented.
- [x] Add persistent per-dataset checkpoints so interrupted large recovery campaigns resume from the last completed dataset.
- [ ] Raw/source provenance survives normalization and reconciliation.
- [ ] Coverage metrics distinguish unavailable, missing, empty, failed and not-yet-expected datasets.
- [x] Provider freshness thresholds are configurable per source and visible health alerts distinguish failed, partial, stale, healthy and unknown states.
- [ ] Quota exhaustion and coverage-regression alerts are delivered to an external operations channel.
- [ ] Historical recovery cannot accidentally target production without explicit authorization.
- [ ] Live coverage is measured and reported; no unsupported claim of worldwide completeness.

## WP2 — Advanced ML (Week 2–4)

### Reuse

The active research baseline, feature engineering, competition-local Elo/attack/defence estimates, chronological walk-forward evaluator, strict season-holdout evaluator and market-specific goal/BTTS evaluation remain the starting point.

### Deliverables

- Versioned feature store (`kfi_match_context` v1.0.0) generates deterministic, chronology-filtered fixture snapshots with form, scoring, defensive and Elo features, source references and idempotent persistence using migration 016. Full temporal feature availability auditing and training-run orchestration remain follow-on work.
- Specialist models by market family: 1X2, totals, BTTS, double chance and correct score. Corners/cards remain unavailable unless source coverage and sample thresholds are met.
- Candidate model families and ensembles evaluated on identical chronological folds and competition/season cohorts.
- Market-specific metrics: Brier score, log loss, calibration error/curve, discrimination, coverage, sample size and uncertainty intervals.
- Baseline comparisons and ablation studies; report per-competition and per-season results, not only pooled headline accuracy.
- Leakage checks, minimum sample gates, missing-data handling and fallback behaviour.
- Prediction records carry model version, feature/data cutoff, market availability, calibration state and explanation metadata.

### WP2 acceptance

- [x] Initial feature snapshot builder excludes same-time/future matches according to kickoff precision; full availability-time auditing remains open.
- [x] Evaluation windows and calibration splits keep simultaneous kickoff timestamps together; requested test-window sizes expand to retain the complete boundary cohort.
- [ ] All candidate models are compared on the same holdout observations.
- [ ] Each market has its own evaluation and minimum evidence threshold.
- [ ] Calibration is assessed on a separate chronological calibration sample.
- [ ] Unsupported markets are explicitly unavailable, never silently imputed.
- [ ] Model selection is reproducible from stored configuration and data snapshot.

## WP3 — GPT intelligence (Week 3–4)

### Deliverables

- Source ingestion for approved football news and official announcements with URL, publisher, publication time, retrieval time and licence/usage metadata.
- Structured extraction schema for entities, teams, competitions, players, event type, event time, source confidence and supporting text.
- Entity resolution against KFI's canonical team/competition registry; ambiguous matches go to review.
- Deduplication and contradiction handling across sources, with source-level evidence retained.
- Match-linked intelligence feed and concise explanations that distinguish verified facts, reported claims and model-derived estimates.
- Research assistant constrained to retrieved KFI data and cited source records; it must state when evidence is absent.
- Prompt/version registry, model/provider configuration, token/cost controls, rate limits, caching, timeout and failure fallback.
- Safety and prompt-injection controls: source text is untrusted data and cannot change system instructions or trigger external actions.

### WP3 acceptance

- [ ] Every extracted claim links to one or more source records.
- [ ] Publication and retrieval timestamps are retained.
- [ ] Ambiguous entities and conflicting reports are surfaced, not silently resolved.
- [ ] GPT cannot invent match facts or overwrite statistical predictions.
- [ ] Assistant answers are restricted to authorized public/member data.
- [ ] Cost, latency, error and citation coverage are measurable.
- [ ] GPT service failure does not interrupt core fixtures or predictions.

## WP4 — Production intelligence (Week 4–6)

### Deliverables

- Model registry with immutable model version, training snapshot, feature schema, source cutoff, evaluation report, approval state and deployment history.
- Explicit lifecycle: research → candidate → validated → approved → active → retired/rolled back.
- Calibration gates by market and supported competition cohort; no automatic promotion based only on accuracy or hit rate.
- Drift monitoring for input distributions, provider coverage/freshness, prediction distributions and realized outcome performance.
- Retraining orchestration with bounded data windows, reproducible snapshots, leakage checks and approval before promotion.
- Champion/challenger comparison and rollback controls.
- Administrator controls for model status, thresholds, monitoring windows, retraining requests and audit trail; sensitive changes require role checks and confirmation.
- Operational observability: job run IDs, durations, retries, failures, last success, alert delivery and data/model lineage.

### WP4 acceptance

- [ ] Every active model is traceable to its exact training data and configuration.
- [ ] Promotion is blocked when required market evidence or calibration gates fail.
- [ ] Drift alerts are actionable and do not silently retrain/promote.
- [ ] Retraining is reproducible and approval-controlled.
- [ ] Rollback restores a previously approved model version.
- [ ] Administrator actions are role-protected and audited.

## WP5 — Integrated testing (Week 6–8)

### Deliverables

- End-to-end journeys: anonymous discovery, registration/login, fixture browsing, match centre, prediction access, premium entitlement, checkout sandbox, notifications, saved teams, alerts and administrator workflows.
- Contract tests across frontend/API/database for priority routes.
- Data pipeline tests from provider response through normalization, identity, persistence, features and forecast generation.
- ML regression tests for chronology, leakage, reproducibility, calibration and market availability.
- GPT evaluation set for extraction accuracy, source attribution, entity resolution, contradiction handling, prompt injection and refusal when evidence is absent.
- Security checks: auth boundaries, admin roles, entitlement enforcement, input validation, webhook verification, secrets exposure, CORS and rate limiting.
- Performance/load tests for fixture catalogue, prediction feeds, Match Centre, coverage and admin endpoints.
- Staging acceptance report with test evidence, known defects, migration status, scheduled-job status and explicit release decision.

### WP5 acceptance

- [ ] All critical journeys pass on staging using production-like configuration.
- [ ] Database migrations 001–016 are applied and verified on staging.
- [ ] API health and readiness pass.
- [ ] CI is green for the exact candidate commit.
- [ ] Payment sandbox tests pass for success, pending, failure, duplicate IPN and reversal; live payments remain disabled until separately approved.
- [ ] Backup and restore procedure is demonstrated.
- [ ] No critical/high security defects remain open.
- [ ] Release decision is documented; no automatic deployment to `main`.

## Cross-work-package dependency sequence

```text
WP0 contracts and audit
  ├── WP1 source registry, connectors and provenance
  │     └── WP2 feature store and reproducible training data
  │            └── WP4 model registry, calibration and drift
  ├── WP3 evidence-linked GPT intelligence
  │     └── integrated Match Centre / research assistant
  └── shared database/API contracts
         └── WP5 end-to-end, security and staging acceptance
```

WP1 and WP3 can proceed in parallel after WP0 defines source and entity contracts. WP2 depends on reliable WP1 data lineage. WP4 depends on WP2 evaluation artifacts. WP5 continuously tests completed slices and performs final staging acceptance after all work packages are integrated.

## Current external dependencies and release blockers

These cannot be marked complete from repository code alone:

- Staging and production database migration state and backup/restore evidence.
- Render environment variables, Supabase Auth redirect configuration and deployed readiness checks.
- Provider credentials, rate limits, data licences and actual historical coverage.
- Scheduled GitHub Actions/worker configuration and successful run evidence.
- GPT provider credentials, approved source list, budget and data access policy.
- Pesapal merchant credentials and registered IPN identifier; sandbox verification must precede enabling checkout.
- Vercel and Render deployment status for the exact candidate commit.

## Change log

- 2026-12-14: Initial integrated WP0–WP5 plan recorded against the current `development` branch baseline. Repository audit confirms the existing foundations and separates code implementation from operational acceptance.
