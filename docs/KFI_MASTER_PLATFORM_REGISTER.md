# KFI Master Platform Register

**Working branch:** `development`  
**Register reviewed:** 2026-12-14  
**Purpose:** Single working inventory for platform integration, validation and release readiness.

This register describes repository evidence, not an assertion that every feature is deployed or production-operational. A code file, endpoint, migration or CI workflow is evidence of implementation only. Operational completion requires an end-to-end test against the intended environment.

## 0. Active consolidated delivery milestone

The frontend and administrator work is grouped under **KFI-FE-ADMIN-01** in `docs/KFI_FRONTEND_ADMIN_MILESTONE.md`. It covers public discovery, member workflows, shared UX, route integrity, administrator backend workflows, role security, auditability, operations and end-to-end acceptance. It is one integrated acceptance milestone, not a set of independent page releases. Scope is defined; implementation and release evidence remain pending. This does not authorize production writes, schema migrations, payment activation or model promotion.

## 1. Platform architecture

| Layer | Repository location | Responsibility | Current assessment |
|---|---|---|---|
| Public/member frontend | `web/app/` | Next.js pages for public discovery, fixtures, predictions, account, subscriptions and administration | Core routes exist; integration and UX acceptance remain |
| Shared frontend components | `web/components/`, `web/lib/` | Navigation, advert slot and API/auth helpers | Foundation exists; consistency and workflow review remain |
| API | `api/app/main.py` | FastAPI routes, auth, entitlements, payments, admin and platform services | Broad endpoint surface exists; endpoint-to-screen acceptance remains |
| Model/data engine | `src/kfi/` | Providers, ingestion, identity, models, forecasts, storage, operations | Implemented research and operational foundation; coverage and validation remain |
| Legacy research UI | `app/` | Streamlit research and analysis application | Retained; keep separate from commercial Next.js deployment |
| Database | `database/migrations/` | PostgreSQL/Supabase schema evolution | Migrations 001–028 present in repository; deployed migration state must be verified |
| Tests | `tests/`, `api/tests/` | Model, ingestion, storage, settlement, API and commercial regression tests | Significant coverage exists; full acceptance suite remains |
| Automation | `.github/workflows/`, `api/scripts/`, `src/kfi/operations.py` | CI, fixture refresh, backups and commercial workers | Fixture/AI, coverage, customer-alert, email-outbox and subscription-reminder execution telemetry is persisted through migration 027; schedule, secret, delivery and restore acceptance still require staging evidence |
| Documentation | `docs/` | Methodology, deployment, commercial operations and roadmap | Extensive but some descriptions need reconciliation |

## 2. Frontend route register

| Route | Purpose | API/data dependency | Work remaining |
|---|---|---|---|
| `/` | Public homepage and live overview | `/v1/fixtures`, `/v1/predictions`, `/v1/overview` | Validate live-feed states, links, responsive layout and advert placements |
| `/dashboard` | Member dashboard | Account, overview and prediction feeds | Confirm access rules and complete user journey |
| `/fixtures` | Fixture catalogue and filters | `/v1/fixtures`, `/v1/competitions` | Validate pagination, filters, season and status behaviour |
| `/matches/[fixtureId]` | Match intelligence | `/v1/matches/{fixture_id}` | Current-season form/standings and cross-season prior H2H implemented; validate against live multi-season catalogue and settled results |
| `/predictions` | Public prediction discovery | `/v1/predictions` | Confirm public data minimisation and conversion path |
| `/premium/predictions` | Subscriber Prediction Centre | `/v1/premium/predictions` | Validate entitlements, unavailable markets, settlement and actual results |
| `/performance` | Model and market performance | `/v1/performance`, `/v1/backtest` | Validate samples, labels, time windows and scientific caveats |
| `/coverage` | Data coverage explorer | `/v1/coverage` | Validate season-by-competition completeness and freshness display |
| `/account` | Member account workspace | `/v1/account`, requests, notifications and preferences | Validate account lifecycle and request tracking |
| `/account/preferences` | Saved teams/competitions and alert preferences | `/v1/account/watchlist`, `/v1/account/alert-preferences`, scheduled alert worker | API, page and worker implemented; migrations and scheduled delivery remain unverified |
| `/subscribe` | Membership plans and checkout entry | `/v1/plans`, `/v1/payments/checkout` | Payments remain disabled until production gate is passed |
| `/payment/return` | Checkout return experience | Payment status endpoint | Validate pending, success, failure and delayed callback states |
| `/login`, `/signup` | Authentication | Supabase Auth | Verify email confirmation, redirects, logout and recovery |
| `/admin` | Administrator workspace | Admin summary, users, subscriptions, payments, adverts, operations, marketing, referrals, support and audit endpoints | Administrator role provisioning and status management now has a super-admin UI; verify every panel's read/write workflow and role restrictions |
| `/unsubscribe` | Marketing email unsubscribe | `/v1/marketing/unsubscribe` | Verify token expiry, one-time use and confirmation UX |

## 3. API endpoint inventory

The following route families are present in `api/app/main.py`. Exact methods and request/response contracts remain defined in the code.

### Public and match intelligence
- `GET /health`, `GET /ready`
- `GET /v1/fixtures`
- `GET /v1/competitions`
- `GET /v1/coverage`
- `GET /v1/overview`
- `GET /v1/predictions`
- `GET /v1/matches/{fixture_id}`
- `GET /v1/performance`
- `GET /v1/backtest`

### Subscriber intelligence and account
- `GET /v1/premium/predictions`
- `GET /v1/premium/matches/{fixture_id}`
- `GET /v1/account`
- `GET /v1/account/watchlist`, `POST /v1/account/watchlist`, `DELETE /v1/account/watchlist/{entity_type}/{entity_key}`
- `GET/PATCH /v1/account/alert-preferences`
- Subscriber saved prediction history: `GET/POST/DELETE /v1/account/saved-predictions`.
- Scheduled `api/scripts/match_alert_worker.py` dispatches watchlist-scoped match-status, prediction-refresh and settlement-correction alerts.
- `GET /v1/account/requests`
- `GET/PATCH /v1/account/marketing-preferences`
- `POST /v1/account/cancellation-requests`
- `POST /v1/account/refund-requests`
- `GET /v1/referrals/me`
- `GET /v1/notifications`, `PATCH /v1/notifications/{notification_id}/read`, `POST /v1/notifications/read-all`
- `GET/POST /v1/support/tickets` and ticket message operations

### Payments and commercial
- `GET /v1/plans`
- `POST /v1/payments/checkout`
- `GET /v1/payments/{tx_ref}`
- `GET/POST /v1/webhooks/pesapal`
- Cancellation/refund request processing and admin reconciliation endpoints

### Advertising and marketing
- `GET /v1/ad-campaigns`
- `POST /v1/ad-campaigns/{campaign_id}/impression`
- `POST /v1/ad-campaigns/{campaign_id}/click`
- Admin campaign create/update/publish and analytics endpoints
- `POST /v1/marketing/unsubscribe`

### Administration
- Admin summary, football integrity, read-only fixture identity review (`GET /v1/admin/identity-review`), capabilities, model intelligence and operations
- Customer directory, scoped administrator role provisioning/status, subscription, payment and service catalogue management
- Ad campaigns, advertiser invoices and revenue
- Marketing campaigns and analytics
- Referral codes and redemption fulfilment
- Cancellation/refund requests and payment reconciliation
- Announcements, audit log, users, settings and support ticket management

**Administrator overview analytics:** `GET /v1/admin/analytics` now supplies daily and 12-month revenue series grouped by currency, Supabase Auth registration and active/suspended account counts (when the database role can read `auth.users`), 30-day resolved payment success/failure rates, fixture freshness, latest provider ingestion attempts, prediction pipeline telemetry, settled 1X2 accuracy/Brier score and calibration metadata, plus outstanding/high-priority support ticket counts. The overview presents daily/monthly revenue and member-registration charts, provider run status, prediction generation status and rolling model drift indicators. Calibration labels are explicitly metadata; they are not presented as proof of empirical calibration. Currency series are never aggregated across currencies.

**Integration requirement:** every visible frontend control must map to a documented endpoint/action and a defined success, empty, loading and error state. Every privileged API route must enforce the relevant admin role or subscription entitlement server-side.

## 4. Core data and model register

| Capability | Current implementation evidence | Remaining acceptance criteria |
|---|---|---|
| Provider ingestion | OpenFootball, football-data.org and opt-in API-Football adapters; `/v1/coverage` now exposes persisted provider run totals, latest status, last completion and error summary when telemetry exists | Validate telemetry against deployed job runs; add alert thresholds, provider-specific freshness SLAs and quota visibility |
| Seasons and competitions | Season-aware catalogue; `/v1/coverage` now returns distinct season labels and fixture counts per country/competition, displayed in the Coverage page | Validate against live catalogue; add missing-season detection and historical completeness |
| Fixture identity | `kfi-identity-v1` canonical team/competition keys, reviewed alias mapping, competition-scoped fixture keys and legacy-key upgrade during refresh | Curated global competition registry, ambiguous-club review and live duplicate-rate acceptance |
| Prediction generation | Versioned model and prediction pipeline | Reproducible generation, stale-data safeguards and release governance |
| Markets | 1X2, goals, BTTS, double chance, correct score; conditional count markets | Market availability and calibration validated per competition/season |
| Backtesting | Deterministic 1X2/goal/BTTS walk-forward and season holdout, plus experimental HistGradientBoosting expanding-window and per-season holdout modes exposed through `/v1/backtest` and the Performance workbench | Validate against the deployed multi-season catalogue; add calibration gates and confidence intervals; candidate models remain research-only |
| Settlement | Reconciliation of completed fixtures and supported markets | Correction audit trail, duplicate result handling and visible settlement status |
| Performance reporting | API and UI market-level metrics | Sample sizes, date windows, baselines and missing-statistics disclosures |

The active model is documented as an experimental, uncalibrated research baseline. Do not market its probabilities as guaranteed outcomes or claim predictive accuracy without reproducible out-of-sample evidence.

## 5. Commercial and administration register

| Module | Repository evidence | Remaining acceptance criteria |
|---|---|---|
| Authentication | Supabase token verification and frontend auth integration | Signup, confirmation, login, logout, expiry and recovery on deployed domains |
| Entitlements | Service catalogue and subscription checks | Test all plan tiers, expired terms, disabled services and admin-only access |
| Subscriptions | Lifecycle scripts and admin endpoints | Expiry, reminders, cancellation and renewal reconciliation |
| Pesapal | Checkout and IPN verification code | Sandbox evidence, merchant/IPN configuration, reversals, duplicates and production approval |
| Refunds | Customer request and admin approval/fulfilment records | Clear manual provider refund process and reconciliation evidence |
| Notifications/email | Notification records and outbox worker | Provider configuration, retry visibility, consent and delivery monitoring |
| Marketing | Campaigns, preferences, unsubscribe and delivery worker | End-to-end opt-in, audience, scheduling, send, unsubscribe and reporting |
| Referrals | Codes, redemption and reward fulfilment records | Qualifying-payment tests and documented manual reward fulfilment |
| Advertising | Campaigns, placements, impression/click events and invoices | Admin inventory, advertiser workflow, scheduling, reporting and billing acceptance |
| Support | Ticket and message endpoints | Customer and administrator end-to-end workflows |
| Audit | Admin audit log endpoints | Verify sensitive actions are consistently recorded and reviewable |

## 6. Database migration register

Repository migrations currently present:
1. `001_commercial_platform.sql`
2. `002_pesapal_payments.sql`
3. `003_admin_control_centre.sql`
4. `004_commercial_operations.sql`
5. `005_customer_notifications.sql`
6. `006_commercial_lifecycle.sql`
7. `007_marketing_growth.sql`
8. `008_marketing_delivery.sql`
9. `009_marketing_unsubscribe.sql`
10. `010_referral_reward_fulfilment.sql`
11. `011_advertising_placements_and_events.sql`
12. `012_customer_watchlists_and_alert_preferences.sql`
13. `013_match_alert_worker_state.sql`
14. `014_pending_alerts_quiet_hours.sql`
15. `015_user_saved_prediction_history.sql`
16. `016_integrated_intelligence_contracts.sql`
17. `017_payment_subscription_link.sql`
18. `018_historical_recovery_jobs.sql`
19. `019_historical_recovery_outcomes.sql`
20. `020_fixture_result_adjudications.sql`
21. `021_model_registry_governance.sql`
22. `022_model_comparison_evidence.sql`
23. `023_model_artifact_intake.sql`
24. `024_model_serving_pointers.sql`
25. `025_ai_team_alias_registry.sql`
26. `026_coverage_operations_alerts.sql`
27. `027_worker_execution_telemetry.sql`
28. `028_model_serving_traffic_approval.sql`

**Release gate:** compare the deployed database against all 28 migrations (001–028). The API readiness probe checks the core commercial, model, identity and customer workflow schema; the read-only staging release audit additionally requires persistent coverage alert state from migration 026 and worker execution telemetry from migration 027. Do not assume a migration is applied because its SQL file exists. Back up first, test on staging, record applied versions, and verify schema readiness after migration. Preserve existing user, metrics and enquiry tables.

## 7. CI, deployment and operations register

| Area | Present in repository | Must be verified before release |
|---|---|---|
| Quality CI | `quality-checks.yml` | Latest commit checks green |
| Commercial CI | `commercial-platform.yml` | API tests, npm audit, TypeScript and Next.js build green |
| Fixture refresh | `fixture-refresh.yml` | Correct schedule, providers, idempotence and telemetry |
| Commercial workers | `commercial-workers.yml` | Email and subscription jobs configured and monitored |
| PostgreSQL backup | `postgres-backup.yml` | Backup artifact, retention, restore test and alerting |
| Vercel | Next.js root is `web` | Correct project, branch, environment variables and latest deployment |
| Render | API root is `api` | Correct build/start commands, health/readiness and secrets |
| Streamlit | Legacy entrypoint `app/streamlit_app.py` | Keep separate; ensure production data persistence is durable |

Do not repeatedly trigger preview deployments while Vercel deployment quotas are exhausted. Batch frontend changes and use CI for routine validation.

## 8. Branch and pull-request governance

- `development` is the sole active working branch.
- `main` remains the release branch and must not be changed without an explicit release decision.
- PR #3 (development → main) remains an open draft validation PR; its checks must pass and release scope must be reviewed before any merge.
- PR #5 (commercial foundation → main) was closed unmerged on 2026-12-14 as superseded: its feature branch is 226 commits behind development and has no commits ahead. No merge to `main` was performed.
- Feature branches are not to be used for new work.
- Do not delete existing feature branches until their unique commits are proven integrated or intentionally discarded.
- Protect release quality with passing checks and a documented release acceptance decision.

## 9. Prioritized execution backlog

### P0 — Integration and release safety
- [ ] Establish a single source of truth for branch and PR history.
- [ ] Map frontend pages to API contracts and access rules.
- [ ] Verify migrations 001–028 against the connected database; `/ready` checks core commercial tables plus all customer watchlist/alert/saved-prediction tables.
- [ ] Confirm public/premium/admin data boundaries with regression tests.
- [ ] Reconcile README and deployment documentation with the current architecture.
- [ ] Confirm latest CI and deployment status for exact commits.
- [x] Align staging deployment instructions with the sole active `development` branch and document the complete 001–028 migration sequence.
- [x] Extend API readiness to fail closed when migration 012–015 customer workflow tables are missing; add regression coverage.

### P1 — Data and prediction reliability
- [x] Season-by-competition coverage matrix and actual season count display implemented in API and Coverage page; CI and live-catalogue validation pending.
- [x] Extend fixture search API with a season predicate while retaining bounded limit/offset pagination and total counts; expose represented season facets per country/competition; add season filter, page-size selection, result-range display and previous/next controls to the Fixtures Explorer. API regression tests cover filter parameterization, pagination and date validation; live catalogue/browser acceptance remains pending.
- [x] Dataset-level expected-versus-represented audit added to `/v1/coverage` and the Coverage page, using configured OpenFootball dataset URLs and stored fixture provenance.
- [x] Persist per-dataset latest-run outcomes (`loaded`, `missing`, `empty`, `download_failed`, `parse_failed`) in provider-run JSONB telemetry; expose aggregate outcome counts and independent season/outcome/search filters in the Coverage page.
- [x] Add regression coverage for explicit HTTP 404 detection, malformed catalogue configuration, latest-run outcome mapping and outcome-count aggregation. Latest CI checks are running; live catalogue refresh and actual coverage measurements remain pending.
- [x] Provider freshness and ingestion run/failure reporting implemented in `/v1/coverage` and the Coverage page; CI and live telemetry validation pending.
- [x] Configurable provider freshness threshold and fixture metadata completeness diagnostics implemented in `/v1/coverage` and Coverage page; CI and live telemetry validation pending.
- [x] Align catalogue provider status reporting with the full partial-detection logic, including empty datasets; add a regression test so incomplete season imports cannot be labelled fully successful.
- [x] Validate provider fixture records before persistence (fixture ID/date/team identity and paired non-negative integer scores); reject malformed rows, retain valid rows, and report rejection counts/reasons in provider-run telemetry.
- [x] Add conservative cross-provider identity reconciliation: canonical team aliases, competition aliases, competition-scoped fixture keys, source-ID retention, and legacy fixture-key upgrade on refresh; fuzzy merges remain prohibited.
- [x] Add an operations-admin read-only identity review endpoint and Admin Centre panel for exact normalized duplicate candidates, unresolved team/competition identity fields and provider score/status conflicts; no automatic merges or record mutations.
- [x] Add provider-specific freshness SLA evaluation and visible critical/warning/healthy provider alert states; ensure latest error belongs to latest run.
- [ ] Add external alert delivery and provider-specific schedules. Operator-configured quota metadata is exposed in the admin source registry; actual provider limits must be confirmed per account.
- [x] Strict season-holdout evaluation implemented in the model engine, membership-gated API and Performance workbench; CI and live multi-season validation pending.
- [x] Add 1X2 probability-distribution entropy, top-outcome probability and top-two gap diagnostics to each new forecast; expose the diagnostics on Match Centre with explicit non-calibration caveats. These are dispersion measures, not confidence intervals.
- [x] Separate Match Centre current-season form/standings from cross-season head-to-head history; H2H is limited to prior results in the same competition and respects kickoff chronology.
- [ ] Add empirical uncertainty intervals, minimum evidence gates and market-specific calibration acceptance criteria; no calibration transform is enabled. Corner/card evaluation currently reports count MAE, RMSE and distribution log loss only where actual and prior event statistics are present.
- [x] Add a membership-gated `market_walk_forward` research mode for Over 1.5/2.5/3.5 and BTTS Yes, reporting market-specific Brier, log loss, accuracy, sample size and predicted-versus-observed rates.
- [x] Expose experimental HistGradientBoosting expanding-window and per-season holdout evaluation through the membership-gated backtest API and Performance workbench; return fold-level market metrics and explicitly prohibit automatic model promotion.
- [ ] Market-specific calibration and model release gates.
- [x] Append-only settlement event history and subscriber settlement status/result display implemented; CI and storage-backend validation pending.
- [ ] Validate count markets only where underlying match statistics exist.

### P2 — Frontend and administrator integration
- [ ] Complete responsive UX and navigation review.
- [ ] Complete fixtures, match, prediction, performance and coverage workflows.
- [x] Add season filtering and bounded pagination to fixture discovery; expose season facets by country/competition; add a market-specific chronological goals/BTTS evaluation view; retain a strict public-versus-subscriber prediction allowlist and link public users to the advanced member centre. Live data and browser acceptance remain outstanding.
- [x] Customer watchlist API and account preferences page implemented for saved teams/competitions.
- [x] Subscriber saved-prediction history implemented with owner-scoped API endpoints and save/remove controls in the Premium Prediction Centre.
- [x] Persisted alert preferences implemented, including match, prediction, settlement, channel and quiet-hour settings.
- [x] Scheduled worker implemented for watchlist-scoped match status, prediction refresh and initial-settlement and settlement-correction notifications; migration and scheduled-run validation pending.
- [ ] Complete account and subscription workflows.
- [ ] Integrate all administrator panels and server-side permissions.
- [ ] Complete advertiser campaign, placement, impression, invoice and analytics workflows.
- [ ] Validate scheduled match/prediction/settlement alert delivery, quiet-hour enforcement, email delivery and deduplication against staging.
- [ ] Complete support, marketing and referral workflows.

### P3 — Commercial production readiness
- [ ] Pesapal sandbox end-to-end test and production approval.
- [ ] Transactional email provider and worker validation.
- [ ] Subscription expiry, cancellation and refund acceptance.
- [ ] Marketing consent and unsubscribe acceptance.
- [ ] Advertiser billing and revenue reconciliation.

### P4 — Operations and release
- [ ] Verify scheduled ingestion and worker telemetry.
- [ ] Verify database backup and restore.
- [ ] Verify monitoring, incident handling and rollback.
- [ ] Complete security and licensing review.
- [ ] Complete production acceptance and release sign-off.

## 10. Definition of done

A module is complete only when:
1. The frontend workflow exists and is usable on desktop and mobile.
2. The API contract exists and validates inputs and outputs.
3. Database dependencies and migration state are confirmed.
4. Authentication, entitlement and role checks are enforced server-side.
5. Loading, empty, error and success states are handled.
6. Automated regression tests pass.
7. The deployed environment is configured and the workflow is verified there.
8. Documentation and operational ownership are updated.

**Status convention:** Implemented = code exists; Integrated = frontend/API/database path is connected; Validated = automated and workflow tests pass; Production-ready = deployed configuration, monitoring, security and recovery have been accepted.

## AI & machine-learning intelligence (research foundation)
- Added `src/kfi/ai_intelligence.py` for permitted-source metadata, leakage-safe team-form features, chronological training-frame construction, an experimental HistGradientBoosting 1X2 research model, and optional evidence-bounded OpenAI Responses API enrichment.
- Added the operations-admin read-only endpoint `GET /v1/admin/ai-intelligence` and the corresponding Platform Operations Centre registry/configuration panel.
- OpenFootball CC0 remains the default historical dataset source; token/licensed providers and permitted official news sources are optional. The registry never returns secrets.
- GPT requires server-side `OPENAI_API_KEY` and supplied source evidence; it is not a web crawler or a replacement for statistical forecasts.
- The experimental classifier is research-only, uses a chronological holdout and cannot promote itself. The existing Poisson/Elo/Dixon–Coles baseline remains the production fallback.
- Added tests for leakage-aware features, training-frame ordering, secret-safe source registry, optional GPT behaviour and the admin endpoint.
- No historical backfill, scheduled scrape, live model training, calibration, production promotion, deployment or merge to `main` was performed.

### AI pipeline follow-on implementation
- Added `src/kfi/ai_pipeline.py`: opt-in RSS/Atom ingestion from explicit HTTPS hostname allowlists, bounded feed size/item counts, no redirects, public-address validation, source URL/hash provenance, GPT extraction, and idempotent PostgreSQL persistence.
- Extended the AI evidence pipeline with publisher publication timestamps, retrieval/extraction timestamps, prompt/model versioning, token/latency diagnostics, successful-result caching, exact canonical team identity matching an administrator-visible ambiguous/unresolved entity count and an entity review queue with audited canonical alias mapping, source timestamps and safe links. Unknown or unkeyed teams remain excluded from Match Centre evidence.
- Added chronological shared-holdout model research for 1X2, Over 2.5 and BTTS Yes. The daily scheduler runs this stage only when `KFI_ML_RESEARCH_ENABLED=true`; permitted news enrichment requires `KFI_NEWS_ENRICHMENT_ENABLED=true` plus explicit feed URL and hostname configuration.
- Added persistence tables created lazily: `kfi_ai_news_evidence`, `kfi_ai_events`, `kfi_ml_experiment_runs`. The admin endpoint/panel reports their counts and latest experiment metrics.
- The market classifier is research-only and cannot change the production forecast. Specialist walk-forward evaluation now includes pooled same-competition corner/card count distributions when complete event-stat fields and at least 20 prior fixture observations are available; this does not create team-specific calibrated models. Sportmonks is catalogued as a potential licensed provider but its connector is not implemented.
- These stages are opt-in and remain disabled unless server-side environment flags are configured. No feed URLs, paid provider keys, staging database backfill, or production model promotion were configured or run in this implementation.

## Integrated intelligence programme (active)
- [x] Establish one coordinated delivery programme covering data intelligence, advanced ML, GPT football intelligence and production governance.
- [x] Define shared architecture, sequencing, parallel work packages, indicative 5–8 week delivery window, cross-module contracts, acceptance gates and release safeguards in [KFI Integrated Intelligence Programme](KFI_INTEGRATED_INTELLIGENCE_PROGRAMME.md).
- [x] WP0 — Audit existing provider, storage, AI, model and prediction components; freeze `kfi-intelligence-contract-v1` in `src/kfi/intelligence_contracts.py` and document the contracts in `docs/KFI_INTELLIGENCE_CONTRACTS.md`.
- [x] Add staging-first migration 016 for append-oriented source provenance, immutable feature snapshots, chronological experiment records, model registry and registry audit.
- [x] Add regression tests for deterministic hashes, point-in-time feature cutoffs, chronological holdout windows and explicit model approval/calibration gates.
- [ ] Apply migration 016 on staging and verify schema before wiring persistence or admin promotion workflows.
- [ ] WP1 — Complete historical dataset recovery, connector expansion, provenance and data-quality acceptance.
  - [x] Capture source IDs, provider-match payload hashes, hash basis, retrieval time, licence/terms reference and ingestion run ID for OpenFootball and football-data.org fixtures.
  - [x] Preserve source provenance through cross-provider merge and JSONB fixture deduplication.
  - [ ] Apply migration 016 on staging, backfill embedded provenance idempotently and verify source-level coverage.
- [ ] WP2 — Deliver versioned feature store, market-specific model experiments and ensemble evaluation.
  - [x] Generate versioned point-in-time team-form feature snapshots and stable fixture-dataset hashes in memory; persistence is gated on staging migration verification.
- [ ] WP3 — Deliver evidence-grounded GPT news intelligence, prediction explanations and KFI research assistant.
  - [x] Implement opt-in allowlisted RSS/Atom ingestion, strict evidence-bounded GPT extraction, source publication/retrieval lineage, prompt/model versioning, token/latency/source-link observability, successful extraction caching and exact canonical team identity matching.
  - [ ] Complete the GPT evaluation set and KFI research assistant; configure approved feed credentials and verify migration 025 and scheduled runs in staging.
- [ ] WP4 — Deliver model registry, calibration/drift gates, candidate retraining, admin approvals, audit and rollback.
- [ ] WP5 — Complete integrated staging acceptance and operational readiness.
- **Safety:** development branch only; existing production baseline remains active; candidate models cannot self-promote; no paid provider activation, production deployment, main-branch merge or payment changes without explicit approval.


### Advanced market calibration research (December 2026)

- [x] Three-window chronological market evaluation: model training, disjoint calibration and untouched final test.
- [x] Sigmoid/Platt calibration for binary markets and one-vs-rest 1X2 probabilities, with normalization.
- [x] Raw-versus-calibrated Brier score, log loss, ECE and reliability diagnostics in the Performance Workbench.
- [x] Fail-closed sample/class checks and explicit research-only, no-promotion status.
- [ ] Execute Python/API/TypeScript test suites in CI and validate the endpoint against a sufficiently populated staging fixture catalogue.
- [ ] Governance review and independent approval before any production calibration or model promotion.


### Model governance contracts (December 2026)

- [x] Same-cohort champion/challenger comparison with Brier, log-loss, and minimum-sample gates.
- [x] Explicit model lifecycle transition policy and approval actor/timestamp validation.
- [x] Production transition blocked unless calibration is passed or formally waived with audit.
- [x] Add persistent candidate registration, filtered registry listing, super-admin lifecycle transitions, and transactional registry/admin audit writes; migration 021 enables the rejected terminal state.
- [x] Enforce role-specific API permissions: operations admins can register/view; super-admins alone can approve, reject, retire, or move models to production.
- [x] Add administrator model governance tab with candidate registration, lifecycle state, linked experiment metrics, and super-admin approval/rejection/production/retirement controls.
- [x] Include model registry, experiment, provenance and feature snapshot tables in API readiness checks.
- [x] Persist matched-cohort champion/challenger evidence and expose model-version audit history.
- [x] Add rolling competition/model monitoring for settled 1X2 accuracy, Brier score and prediction-confidence shifts; signals remain descriptive.
- [x] Add atomic audited registry rollback from a production version to an approved target using matched-cohort evidence and calibration gates.
- [ ] Integrate model artifact activation and serving-traffic rollback; registry transitions alone do not alter serving traffic.
- [ ] Apply migrations 021–024 in staging and execute governance regression suites before operational use.
- [ ] Run model governance and calibration regression suites in CI before operational use.


## Model artifact and serving integration status

- Migration 023 adds immutable ONNX artifact storage and serving audit records.
- Super-admin API stages an artifact only when its SHA-256 matches the uploaded bytes, ONNX graph validation passes, and the artifact is linked to the completed experiment for the same candidate/approved registry model version and market.
- Artifacts are capped at 20 MiB and are listed as metadata; the binary is never returned by the listing API.
- Forecast generation loads eligible, approved/calibrated per-market pointers and executes ONNX adapters in shadow mode for 1X2, Over/Under 2.5 and BTTS. Migration 028 adds a separate default-off production traffic gate; the super-admin must select a shadow pointer first, then satisfy matched-cohort, shadow sample, p95 latency, parity, fallback and rollback gates before enabling user-facing ONNX predictions. The baseline remains authoritative until that second action.
- Migration 023 must be applied to the target database before artifact endpoints are operational.


## 10. Integrated milestone M6 — Production Intelligence and Platform Readiness

The integrated roadmap now groups the remaining major platform work into one acceptance milestone across seven workstreams: data completeness and source intelligence; feature store and predictive models; GPT and Match Centre intelligence; model artifact serving and governance; automated operations and monitoring; frontend and administrator integration; and integrated verification/release readiness.

M6 is accepted as a whole, not as a series of small user approval batches. Implementation may use multiple code commits on the single `development` branch. Existing production forecasts remain unchanged until explicit artifact activation gates pass. No automatic merge to `main`, production deployment or enabling live payments is included. See `docs/KFI_INTEGRATED_IMPLEMENTATION_ROADMAP.md` for workstream deliverables, hard safety gates and definition of done.


### M6 implementation update — 2026-12-14
- Forecast generation now attaches the versioned `kfi_match_context` point-in-time snapshot hash, values and source references to its existing evidence-quality payload. The validated prediction engine and probability outputs are unchanged.
- The public Match Centre API now projects only approved team-strength fields from that evidence; the Match Centre UI displays Elo, recent form, source count and cutoff while explicitly distinguishing these pre-match inputs from calibrated feature attribution.
- Regression tests were added for snapshot lineage, fail-closed evidence handling and the public allowlist. CI execution is still pending; code commits are not treated as passed tests or operational acceptance.


### Governed serving-pointer foundation (migration 024)
- Migration 024 adds one desired serving-artifact pointer per market, tied by foreign keys to an immutable validated artifact and registered model version.
- Serving audit actions now include activation/deactivation events.
- The forecast worker now reads eligible pointers for shadow inference and records model identity and market outputs with each forecast. This remains non-serving traffic: baseline predictions remain authoritative until independent calibration, matched-cohort, parity, latency, fallback and rollback gates are accepted.
- Apply and verify migration 024 in staging before enabling any serving-control API.


## Finalisation correction — migration sequence

The repository migration sequence is unique and ordered 001–028. The canonical tail is 018 historical recovery jobs, 019 structured recovery outcomes, 020 fixture-result adjudications, 021 model-registry governance, 022 model-comparison evidence, 023 ONNX artifact intake, 024 model serving pointers, 025 operator-approved AI team aliases, 026 coverage alert episodes, 027 worker telemetry and 028 default-off production traffic approval. Staging must apply the complete sequence from a clean baseline and verify `/ready`; do not infer that a database already has these migrations applied.

The model serving pointer is consumed by the forecast worker for governed shadow inference. Shadow outputs are persisted for comparison and admin monitoring. Migration 028 adds a default-off traffic flag and audited super-admin activation endpoint; production traffic remains on the baseline until real artifacts, calibration, matched-cohort comparison, 100+ successful shadow observations, p95 latency, parity, fallback and rollback acceptance pass.


## Release acceptance source of truth

Use [`docs/KFI_RELEASE_ACCEPTANCE_REGISTER.md`](KFI_RELEASE_ACCEPTANCE_REGISTER.md) as the consolidated implementation-versus-operational-acceptance checklist for final staging and release decisions. Use [`docs/KFI_FIVE_PRIORITY_LOCAL_ACCEPTANCE.md`](KFI_FIVE_PRIORITY_LOCAL_ACCEPTANCE.md) for the coordinated local and staging verification pass across all five priorities.


## Coordinated five-priority finalisation programme — 2026-12-15

The remaining work is being delivered as one integrated programme on `development`, across the following five priorities. A completed code item is not marked operationally accepted until its staging and end-to-end evidence exists.

| Priority | Existing foundation reused | Remaining implementation and acceptance |
|---|---|---|
| 1. Data intelligence | Provider adapters, source registry, historical recovery/checkpoints, provenance, coverage matrix, provider health and persistent coverage-alert worker | Finish lineage audit, source-specific quota/coverage regression alerts where provider metadata exists, staging recovery, measured competition-season reconciliation and notification delivery evidence. |
| 2. Prediction intelligence | Feature snapshots, chronological/season holdouts, market backtests, model registry, comparison evidence and serving-pointer diagnostics | Complete separate calibration cohorts, empirical uncertainty, identical-cohort comparisons, minimum sample gates and event-data validation for corners/cards. Keep live inference unchanged until adapter contracts and parity validation pass. |
| 3. Football experience | Fixtures, Match Centre, public/premium predictions, team intelligence, performance, coverage, saved teams and alert preferences | Complete route-to-API journeys, sparse/live/postponed fixture states, multi-season context, market availability explanations, responsive accessibility and account-scoped alert delivery. |
| 4. Commercial and administration | Authentication, plans, payment/IPN code, entitlements, admin panels, adverts, marketing, referrals, support and audit | Complete payment sandbox matrix, subscription lifecycle, advertiser billing reconciliation, admin role/action verification, customer support and marketing/referral workflows. Keep live payments disabled until approved. |
| 5. Production operations | CI, fixture refresh, email/match-alert/subscription workers, backups, staging audit and release runbooks | Reconcile migrations 001–028, validate staging-only worker schedules and secrets, monitor execution/retries, perform backup restore rehearsal, security/licensing review and exact-release acceptance. |

### Changes included in this finalisation pass

- Migration 026 is now included in the staging and deployment migration inventories.
- The read-only staging release audit now requires `kfi_coverage_alert_state` and reports total alert episodes, active critical/warning alerts, latest observation and notification queue timestamps.
- The audit explicitly warns that zero active alerts does not establish provider health without recent provider-run and coverage evidence.
- The master register, README and deployment runbooks now reference the current 001–028 migration sequence.

### Completion policy

- Continue using the existing `development` branch; do not create parallel feature branches.
- Do not apply migrations to production, enable live payments, activate model inference or deploy production as part of this implementation programme.
- Local test execution is reserved for the user's consolidated test pass. Test commands and any known unverified acceptance gates must be documented rather than represented as passed.


### Administrator integration and auditability update — 2026-12-15

The following repository-level work is now implemented on `development`:

- Administrator navigation checks the authenticated administrator summary and exposes the Admin workspace only to recognized administrator roles. API role dependencies remain the authorization boundary.
- Commercial administrator panels load independently with settled-request handling, so one unavailable endpoint does not block unrelated panels.
- Commercial workspace tabs are filtered by the administrator's role; an inaccessible active tab is replaced with the first permitted tab.
- Super-admin account safeguards have regression coverage: an administrator cannot suspend their own account, scoped role-management cannot promote an account to super-admin, and unsupported status values are rejected.
- Scoped-role permission regression tests cover operations/support and finance/content separation, plus super-admin bypass. These tests passed in CI on commit `e5fee29fb16ba1119a82e825b1c6f1bb80c4732c`.
- Additional billing/configuration safeguards reject marking an advertiser invoice paid without a payment reference, unsupported default currencies, and non-boolean advertising settings. The associated API, web and test CI checks passed on commit `5f9de1d9be529c3a290adb4fa2d376e2be661665`.

Code review of the sensitive mutation routes found audit writes paired with commits for the reviewed subscription updates, cancellation/refund decisions, advertiser invoice updates, platform settings, advert campaign updates and support replies/ticket updates. This is a targeted code-level review, not proof that every mutation route is audited or that the audit log has been exercised in a deployed environment.

**Still open:** verify every privileged mutation route and audit payload systematically; complete browser/API acceptance for each administrator role; verify actual deployed migration state and audit-table availability; and run end-to-end workflows against the intended non-production environment. Passing CI does not establish deployment or production acceptance. No production database writes, migrations, payment activation, deployment or merge to `main` were performed in this update.


### Staging ONNX candidate pipeline and production traffic gate (December 2026)
- [x] Add a reproducible staging-only training/export script for 1X2, Over/Under 2.5 and BTTS using the exact `kfi_match_context@1.0.0` 14-feature contract.
- [x] Preserve whole kickoff-date cohorts across chronological train, calibration-assessment and untouched final-test windows.
- [x] Export ONNX candidates, run graph/runtime smoke checks, persist candidate experiment/registry records and optionally stage binaries through the authenticated API.
- [x] Keep calibration pending and production serving unchanged; no automatic promotion.
- [ ] Configure isolated staging secrets, run the candidate workflow and review its real-data manifest/metrics.
- [ ] Apply/verify migrations 023–024 in staging and run shadow inference with actual ONNX artifacts.
- [ ] Complete matched-cohort comparison, calibration review, runtime parity, latency, fallback, rollback and final browser acceptance before any serving cutover.
