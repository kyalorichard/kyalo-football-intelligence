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
- Database: PostgreSQL/Supabase migrations `001–028` are present in the repository; deployed migration state must be verified. Migration 016 creates shared intelligence contracts; 017 links subscription terms to payment orders; 026 adds coverage alert episodes; 027 adds worker execution telemetry. 
- Existing API surfaces include fixtures, competitions, coverage, overview, predictions, match intelligence, performance/backtests, premium predictions, accounts, watchlists, alerts, saved predictions, subscriptions, payments, administration, advertising, marketing, referrals and support.
- Existing automated checks cover API compilation/tests, frontend type checking, production build and dependency audit.

### Contract and audit work

- Maintain a route-to-screen register with request/response schema, authentication, entitlement, role, pagination and loading/empty/error behaviour.
- Maintain provider contracts: provider identity, authentication mode, rate-limit/quota metadata, supported competitions/seasons, freshness expectations, provenance and failure classification.
- Maintain model contracts: feature cutoff, training window, competition/season scope, model version, market, probabilities, calibration state, evidence sample and data cutoff.
- Maintain database contracts: migration order, foreign keys, unique/idempotency keys, status transitions and retention expectations.
- Maintain one canonical prediction response contract for public, premium and match-centre consumers. Do not let each page recompute probabilities independently.
- Verify current database migration state against files 001–028; repository presence is not proof of deployment.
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

- [x] Season-level expected-versus-represented dataset matrix exposed through Coverage API and workspace; latest provider outcomes remain distinct from stored-record representation.
- [x] Cross-provider merge retains source observations and flags contradictory completed scores without silently discarding either observation; historical pre-feature records remain unaudited.
- [x] Resumable recovery checkpoints classify each dataset from structured provider outcomes (`loaded`, `missing`, `empty`, `download_failed`, `parse_failed`); transient download/parse failures remain retryable and completed datasets are skipped on resume. Migration 019 extends the checkpoint status contract.
- [x] Operations-admin identity review exposes a bounded queue of retained completed-score conflicts with redacted provider evidence.
- [x] Operations administrators can record a separate, append-only result adjudication with a required rationale and source-evidence snapshot, or withdraw it with a reason. Every decision is written to the admin audit log; raw fixture payloads and historical prediction records remain unchanged. Migration 020 adds the adjudication ledger.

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
- Specialist models by market family: 1X2, totals, BTTS, double chance and correct score. Pooled corner/card count-distribution diagnostics now run in the specialist walk-forward evaluator when complete prior same-competition event statistics meet the 20-fixture minimum; team-specific models remain gated on broader event coverage.
- Candidate model families and ensembles evaluated on identical chronological folds and competition/season cohorts.
- Market-specific metrics: Brier score, log loss, binary reliability ECE, Wilson accuracy intervals, coverage, sample size and uncertainty intervals. A research-only chronological evaluator now covers 1X2, goal totals, BTTS, Double Chance and exact Correct Score per competition; it does not fit calibrators or change serving.
- Baseline comparisons and ablation studies; report per-competition and per-season results, not only pooled headline accuracy.
- Leakage checks, minimum sample gates, missing-data handling and fallback behaviour.
- Prediction records carry model version, feature/data cutoff, market availability, calibration state and explanation metadata.

### WP2 acceptance

- [x] Initial feature snapshot builder excludes same-time/future matches according to kickoff precision; full availability-time auditing remains open.
- [x] Forecast ledger evidence now carries the deterministic `kfi_match_context` snapshot hash, version, point-in-time cutoff, source references and team-strength feature values; this is additive evidence and does not change the active prediction engine.
- [x] Public Match Centre exposes a strict allowlist of team-strength evidence (Elo, recent form, sample counts, source count and cutoff); private feature payloads remain excluded.
- [x] Evaluation windows and calibration splits keep simultaneous kickoff timestamps together; requested test-window sizes expand to retain the complete boundary cohort.
- [ ] All candidate models are compared on the same holdout observations.
- [x] Each core market has its own chronological evaluation and configurable minimum evidence gate by competition; results below the threshold are explicitly marked insufficient_sample. Calibration and promotion gates remain open.
- [x] Specialist evaluation is exposed through the research backtest API and Performance workspace for 1X2, totals, BTTS, Double Chance and Correct Score; output remains research-only.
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
- [ ] Database migrations 001–028 are applied and verified on staging.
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

- 2026-12-14: Initial integrated WP0–WP5 plan recorded against the current `development` branch baseline. Repository audit confirms the existing foundations and separates code implementation from operational acceptance. Added a research-only specialist market evaluator for 1X2, totals, BTTS, Double Chance and exact Correct Score, with competition-level evidence gates and chronology checks.


## Major integrated milestone — M6: Production Intelligence and Platform Readiness

**Delivery mode:** one coordinated milestone on `development`, with the workstreams integrated against shared contracts. The milestone is accepted as a whole; individual code commits may be made as needed, but implementation is not handed back as a sequence of small user approvals.

**Objective:** connect reliable multi-season data, reproducible market-specific models, evidence-linked GPT intelligence, governed model artifacts, automated prediction operations and the customer/admin experience into one testable platform release candidate.

### Workstream A — Data completeness and source intelligence
- Reconcile historical fixture/result coverage by provider, country, competition, season and expected dataset.
- Implement completeness states that distinguish missing, empty, unavailable, failed, stale and not-yet-expected data.
- Complete canonical team/competition identity review and cross-provider fixture reconciliation with provenance.
- Add data-quality rules, duplicate/conflict detection, freshness and provider-health dashboards, plus actionable operational alerts.
- Preserve nulls for unavailable statistics; corners/cards stay unavailable unless source coverage and minimum samples justify them.

### Workstream B — Feature store and predictive models
- Complete deterministic, versioned feature snapshots with strict kickoff-time cutoffs and source/data lineage.
- Integrate team-strength, Elo, recency-weighted attack/defence and form features into the common prediction pipeline.
- Evaluate specialist 1X2, totals, BTTS, Double Chance and Correct Score candidates on identical chronological holdouts.
- Add competition/season-level Brier, log loss, calibration, uncertainty, reliability and minimum-sample reporting.
- Keep corners/cards conditional on validated source data; never fabricate or silently impute market probabilities.

### Workstream C — GPT and match intelligence
- Add approved-source ingestion with publisher, URL, publication/retrieval times and evidence retention.
- Extract structured team/player/event information and resolve it against canonical KFI identities.
- Surface conflicts and ambiguous entities for review.
- Integrate evidence-linked match context and grounded explanations into Match Centre and research tools.
- Add prompt/version controls, rate/cost limits, caching, injection protection and graceful failure. GPT must not override statistical probabilities or invent match facts.

**Repository implementation status (14 Dec 2026):** Opt-in allowlisted HTTPS RSS/Atom ingestion, source evidence persistence, source publication/retrieval timestamps, strict structured GPT extraction, prompt-injection instructions, prompt/model versioning, token/latency telemetry, source-link coverage, successful-extraction caching, exact canonical team-name/identity-key matching and Match Centre source-linked evidence are implemented. Unknown/ambiguous/unkeyed entities are held out of the Match Centre and counted in admin diagnostics. Remaining work: operator-approved feed configuration and credentials, a measured GPT evaluation set, validation of alias conflict cases, and staging evidence for migration 025, scheduled ingestion and browser journeys.

### Workstream D — Model artifact serving and governance
- Complete ONNX artifact validation and immutable artifact storage introduced in migration 023.
- Add market-specific inference adapters and feature-schema compatibility checks.
- Add explicit super-admin activation, serving-pointer history and audited serving rollback.
- Require matched-cohort challenger evidence, independent calibration gates, artifact integrity and smoke tests before activation.
- Keep the existing production forecast engine as fallback until a candidate is explicitly activated and verified. Registry state alone must never silently change serving traffic.

### Workstream E — Automated operations and monitoring
- Connect fixture refresh, result settlement, feature generation, prediction generation and alert delivery into idempotent, observable scheduled workflows.
- Add run IDs, checkpoints, retry limits, stale-data safeguards, last-success timestamps and failure alerts.
- Extend model and data monitoring across supported markets; monitor prediction quality only where settled labels and adequate samples exist.
- Retraining remains approval-controlled; drift signals must not silently retrain or promote a model.

### Workstream F — Frontend and administrator integration
- Complete the public fixtures, competition coverage, Match Centre, predictions, performance and subscriber journeys against canonical API contracts.
- Expose data freshness, market availability, sample size, confidence/calibration state and evidence-linked explanations.
- Integrate model artifact review, activation/rollback, monitoring, data-quality operations and audit history into the administrator workspace.
- Verify subscriptions, saved teams, alerts, adverts, support, referrals and admin role boundaries as connected end-to-end workflows.
- Preserve responsive, accessible UI states for loading, empty, unavailable, stale and failed data.

### Workstream G — Integrated verification and release candidate
- Run API, shared Python, frontend type/build, database migration and security checks against the exact candidate commit.
- Add end-to-end tests from provider ingestion through fixture identity, feature snapshot, forecast generation, settlement and performance reporting.
- Test artifact hash mismatch, invalid ONNX, wrong market/version, unauthorized activation, successful activation, failed inference fallback and serving rollback.
- Test GPT attribution, ambiguity, contradiction, prompt injection and unavailable-evidence handling.
- Verify staging migrations, scheduled jobs, secrets, provider credentials, backup/restore and readiness against the target environment.
- Produce one acceptance report listing passed gates, unresolved defects, external dependencies and release recommendation.

### Non-negotiable acceptance gates
1. No leakage: all features and evaluation splits respect information availability and simultaneous kickoff cohorts.
2. No invented data: missing source statistics remain unavailable; unsupported markets do not produce forecasts.
3. No unapproved model switch: candidate artifacts cannot affect production until explicit activation gates pass.
4. Reproducibility: every forecast can be traced to model version, feature snapshot, source cutoff and generation run.
5. Safe fallback: invalid, missing or incompatible model artifacts fall back to the existing validated prediction engine.
6. Security: customer entitlements and administrator roles are enforced server-side; sensitive actions are audited.
7. Operational evidence: migrations, scheduled jobs, provider health and staging checks are verified, not inferred from repository files.
8. Release control: work stays on `development`; no automatic merge to `main`, production deployment or enabling live payments.

### Definition of done
M6 is complete only when all seven workstreams are integrated, critical end-to-end journeys pass, required migrations are verified in staging, no critical/high security defects remain, and the acceptance report supports a deliberate release decision. A feature implemented in code but not verified in the target environment is recorded as implemented, not operationally accepted.

### Current starting point and explicit carry-forward
- Model comparison evidence, registry history, drift monitoring and controlled registry rollback exist.
- Migration 023 and ONNX artifact staging/validation are in the repository; serving activation and actual inference integration remain outstanding.
- Historical completeness, provider reconciliation, full feature availability auditing, market-wide evaluation and GPT operational acceptance remain acceptance work. The GPT code path exists, but feeds/credentials, human entity review, evaluation evidence and scheduled execution must still be verified.
- Existing production forecast generation remains unchanged until the M6 activation gates are met.


## Finalisation correction — migration sequence

The repository migration sequence has been normalised to unique, ordered versions 001–028. Migrations 026–027 add coverage operations alerts and durable worker execution telemetry. The canonical tail is 018 historical recovery jobs, 019 structured recovery outcomes, 020 fixture-result adjudications, 021 model-registry governance, 022 model-comparison evidence, 023 ONNX artifact intake, 024 model serving pointers and 025 operator-approved AI team aliases. The former duplicate-numbered model migration files have been replaced by their canonical 021–024 names. Staging must apply the complete sequence from a clean baseline and verify `/ready`; do not infer that a database already has these migrations applied.

The model serving pointer is consumed by the forecast worker for governed shadow inference. Shadow outputs are persisted for comparison and admin monitoring, but they do not replace baseline probabilities or route to users. Production traffic remains unchanged pending real artifact, runtime, calibration, parity, latency, fallback and rollback acceptance.


## Release acceptance source of truth

Use [`docs/KFI_RELEASE_ACCEPTANCE_REGISTER.md`](KFI_RELEASE_ACCEPTANCE_REGISTER.md) as the consolidated implementation-versus-operational-acceptance checklist for final staging and release decisions.


## M6 delivery update — 2026-12-14: season-aware fixture discovery

The fixture discovery path now supports the following code-side capabilities on the shared API contract:

- The fixtures API accepts a parameterized season filter in addition to date range, country, competition, status and team search. Pagination remains bounded by limit and offset, and the response reports the total matching count.
- The competitions API returns the distinct seasons actually represented for each country/competition pair; it does not invent expected seasons or claim worldwide coverage.
- The commercial Fixtures Explorer exposes country, competition, season, status, team and date filters, selectable page sizes, next/previous navigation, result ranges, validation for reversed date ranges and clear loading/error/empty states.
- API regression tests cover the season predicate, parameter ordering, pagination metadata, sorted season facets and invalid date ranges.

This closes the repository implementation portion of the fixture discovery/filtering milestone. Live data coverage, deployed API compatibility and browser acceptance still require verification against the target environment; the feature is not evidence that additional seasons have been imported.


## M6 delivery update — 2026-12-14: prediction market and frontend contract alignment

- The Performance Workbench now exposes the API's market-specific chronological goals/BTTS evaluation mode alongside specialist-market, expanding-window, season-holdout and calibrated research modes. The UI renders market sample counts, accuracy, Brier score, log loss, mean predicted probability and observed rate; outputs remain research-only.
- The public prediction feed remains intentionally limited to its public 1X2, Over 2.5 and BTTS Yes contract. Advanced market probabilities, scoreline candidates, corners/cards and model-training details remain behind the subscriber prediction endpoint; the public API does not leak premium ledger fields.
- The public prediction page links to the separate Advanced Prediction Centre. The subscriber centre retains market grouping for 1X2, goals, BTTS, double chance, correct score, corners and cards, while unsupported event markets remain absent when the underlying event data is insufficient.
- Regression coverage was added for the public prediction allowlist and privacy boundary. The season-aware fixture API and UI changes are separately covered by fixture-search and competition-facet tests.

Repository code and CI acceptance are distinct from live catalogue volume, entitlement verification and browser journeys. No additional historical data is claimed to have been imported and no new market is represented as production-calibrated.


## M6 consolidated workstream status — 2026-12-14

| Workstream | Repository implementation status | What still prevents operational sign-off |
|---|---|---|
| A. Data intelligence | Provider registry, coverage/completeness, reconciliation, bounded historical recovery planning, checkpoints and fixture season facets are implemented. | Approved provider credentials/quotas, real provider refreshes, historical recovery execution and measured competition-season coverage on staging. |
| B. Prediction and advanced ML | Deterministic feature snapshots, temporal-lineage audits, chronological market evaluation, specialist market diagnostics, experiment manifests and calibration gates are implemented. | Generate and review staging snapshots/experiments; obtain a validated artifact and common holdout evidence before any promotion. Corners/cards remain dependent on validated event data. |
| C. GPT and Match Centre intelligence | Opt-in feed ingestion, evidence-bounded extraction, source timestamps, prompt/model versioning, caching, per-run request cap, token/latency/source-link telemetry, exact identity matching and audited alias review are implemented. | Apply migration 025, configure approved feeds and credentials, complete the extraction evaluation set, review conflict cases and verify scheduled runs. |
| D. Model governance and serving | Registry lifecycle, comparison evidence, ONNX intake/validation and per-market serving-pointer schema are implemented. | Governed shadow inference is connected for 1X2, Over/Under 2.5 and BTTS. Supply accepted artifacts and validate runtime/parity/latency/fallback in staging before any production cutover. Do not route shadow outputs to users. |
| E. Automation and operations | Refresh, alert, backup and research workflow definitions plus bounded execution guards are present. | Configure secrets, provider access, object storage/OIDC, scheduled-run evidence and a successful restore rehearsal. |
| F. Commercial frontend and admin | Workspace refresh, season-aware fixture explorer, market-specific performance view, public/premium prediction separation, advanced member markets, AI review/alias controls and admin observability are implemented. | Verify authentication, entitlements, admin role boundaries, mobile/desktop journeys and deployed API compatibility in staging. |
| G. Integrated release acceptance | Python quality and commercial API/web CI have passed on the latest code candidate. | Run the full staging migration, database/API audits, browser journeys, security checks, payment sandbox matrix and backup/restore acceptance before production sign-off. |

**Interpretation:** code-side implementation is substantially complete across the seven workstreams, but the programme is not operationally complete or production-accepted until the external gates above have evidence for one exact staging release candidate. No staging migration, historical import, provider refresh, GPT feed execution, model promotion, payment activation or production deployment is claimed by this status table.


## M7 coordinated five-priority finalisation — 2026-12-15

This update consolidates the next delivery pass across all five user priorities. Work remains on the existing `development` branch; this is not a production release authorization.

### Cross-priority implementation added

- **Data intelligence:** durable coverage-alert episodes now feed the existing administrator notification and email-outbox infrastructure. Migration 026 stores alert state, fingerprints, recovery timestamps and notification timestamps. A staging-only workflow supports manual execution and an opt-in 15-minute schedule using only `KFI_STAGING_DATABASE_URL`.
- **Prediction intelligence:** the read-only staging audit continues to report feature-store temporal evidence, experiment cohorts, model artifact and serving-pointer state. It explicitly keeps inference traffic outside the audit and does not promote models.
- **Football experience:** the existing route and API foundation remains the target for integrated browser acceptance; no new parallel Match Centre, fixture, prediction or watchlist implementation is introduced by this update.
- **Commercial and administration:** the staging audit now reports aggregate subscription states, payment-order states, email-outbox states, administrator role/status counts, advertising campaign states and deferred-alert queue totals. It does not expose customer PII.
- **Production operations:** the staging audit now requires customer alert state tables from migrations 013–014 and persistent coverage alert state from migration 026 and worker execution telemetry from migration 027. Staging documentation, API README, repository README and deployment runbook now reference migrations 001–028.

### Five-priority acceptance still required

1. **Data intelligence:** run the provider refresh and bounded historical recovery against staging; reconcile expected versus represented competition-season datasets and source provenance; review alert episodes and notification delivery.
2. **Prediction intelligence:** create/review separate calibration and holdout evidence per market/cohort, confirm minimum sample gates and event-statistics availability, and keep model serving unchanged.
3. **Football experience:** run the completed/upcoming/live/postponed/sparse-fixture journeys, combined fixture filters, public-versus-premium access, watchlist CRUD, notification preferences and responsive accessibility checks.
4. **Commercial and administration:** verify sandbox payment initiation/callback/idempotency, subscription entitlements and lifecycle, admin role boundaries, campaign billing/reconciliation, support and referral workflows. Keep live payments disabled.
5. **Production operations:** verify scheduled staging workers, secrets, retries, email delivery, backup restoration, security/licensing and rollback evidence for one exact staging candidate.

### Current execution safeguards

- Migration 026 has been added to repository documentation; no database has been migrated by this update.
- The coverage-alert schedule is opt-in through repository variable `KFI_ENABLE_STAGING_COVERAGE_ALERTS=true`; it always uses the dedicated staging secret and `KFI_ENVIRONMENT=staging`.
- The read-only staging audit reports persistent coverage alerts and aggregate commercial/notification queue evidence. A zero-alert count is not a health assertion.
- No local tests were run in this implementation pass; the consolidated local test pass remains reserved for the user.
- No production deployment, production database change, live payment activation or model inference activation was performed.
