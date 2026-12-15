# KFI Benchmark Gap Audit

**Working branch:** `development`  
**Audited commit:** `b119a764ad0f45de3986e50075f57dd11eddd702`  
**Audit date:** 2026-12-15  
**Scope:** Repository evidence mapped against the Sofascore, Forebet, LigaToday, AiTipster, FotMob and FootyStats product benchmarks.

> This is a repository-level implementation audit, not a claim that every capability is deployed or operational. A route, endpoint, migration or passing CI job proves code-level presence only. Staging database, provider, browser, payment and scheduled-worker acceptance must be recorded separately.

## 1. Executive assessment

KFI already has a broad commercial and intelligence foundation. The next phase should close integration and evidence gaps rather than create duplicate modules.

| Benchmark capability | Existing KFI evidence | Audit status | Next acceptance gate |
|---|---|---|---|
| Match Centre (Sofascore) | `/matches/[fixtureId]`, match API, team form/Elo evidence, historical context, match statistics and AI evidence panel | Implemented; live-data acceptance pending | Verify real fixtures, lineups/statistics availability, historical context, empty/error states and desktop/mobile layouts |
| Multi-market forecasts (Forebet) | Public 1X2/goals/BTTS; premium 1X2, totals, BTTS, double chance, scoreline, corners and cards | UI/API contracts present; market availability varies | Validate each market against settled labels, expose unavailable status and evidence sample; never manufacture missing event statistics |
| Model transparency (LigaToday) | Performance workspace, chronological and season holdout evaluation, Brier/log loss/ECE, calibration metadata and model registry governance | Research and governance code present; independent calibration and promotion evidence remain open | Persist comparable holdout results and separate chronological calibration sample per market/competition |
| Match finder (AiTipster) | Fixture explorer with country, competition, season, date, status, search and pagination | Implemented; usability acceptance pending | Test combined filters, pagination boundaries, zero-result and stale/error states |
| Mobile-first experience (FotMob) | Responsive Next.js commercial frontend, workspace navigation, match/fixture/prediction pages and alert preferences | UI foundation present; device acceptance pending | Run browser journeys at mobile/tablet/desktop breakpoints, keyboard/accessibility and navigation checks |
| Historical statistics (FootyStats) | Multi-season catalogue configuration, coverage explorer, season-aware fixtures, team form and competition data | Catalogue depth exists; real coverage remains unverified | Reconcile expected versus represented competition-season datasets using actual provider runs and settled records |
| Saved teams and alerts | Watchlist API/UI, persisted alert preferences and match alert worker | Implemented; scheduled delivery acceptance pending | Verify worker schedule, channel configuration, retries, deduplication, quiet hours and delivery evidence |
| Commercial subscriptions and advertising | Plans, checkout, Pesapal webhook, entitlements, admin campaigns, AdSlot and analytics contracts | Code present; payment activation and end-to-end acceptance pending | Sandbox callback, idempotency, entitlement lifecycle, admin role checks and staging reconciliation |

## 2. Detailed repository evidence and gaps

### A. Data intelligence and historical coverage

**Present**
- Provider adapters include OpenFootball, football-data.org and opt-in API-Football.
- Fixture explorer exposes country, competition, season, date and status filters with pagination.
- Coverage workspace exposes season/competition representation, expected catalogue datasets, provider run telemetry, freshness and missing-field diagnostics.
- Historical recovery has bounded dry-run/staging safeguards, per-dataset checkpoints and retryable failure classifications.
- Cross-provider result conflicts are retained for review; result adjudication is append-only and audited.
- README explicitly states that OpenFootball covers selected competitions and that this does not establish complete worldwide coverage.

**Gaps / risks**
- Provider credentials, quotas, licence constraints and actual supported competition-season coverage must be verified operationally.
- Quota-exhaustion and coverage-regression notifications to an external operations channel remain outstanding.
- Raw/source provenance completeness through normalization and reconciliation is not yet accepted.
- Historical catalogue representation is not the same as successful retrieval, complete fixtures, or a fully settled results archive.
- Coverage API telemetry is historical operational evidence, not a live provider availability check.

**Acceptance**
1. Run a read-only staging audit and compare migration state with repository migrations.
2. Generate a provider × country × competition × season coverage matrix.
3. For every expected dataset, report expected, represented, loaded, empty, missing, failed-download and failed-parse states separately.
4. Verify source references and provenance through normalized fixtures and results.
5. Report last successful run, age against source SLA, quota state where configured, and coverage regression.
6. Publish only measured coverage; do not use “worldwide coverage” as a claim until evidence supports it.

### B. Prediction intelligence and model governance

**Present**
- Research evaluation includes 1X2, totals, BTTS, double chance and correct score.
- Chronological walk-forward, expanding-window and season-holdout evaluation paths exist.
- Evaluation keeps simultaneous kickoff timestamps together.
- Performance workspace exposes Brier score, log loss, ECE, accuracy, sample sizes and competition/model breakdowns.
- Premium prediction UI has market groups for 1X2, goals, BTTS, double chance, correct score, corners and cards, and can explain when some markets are unavailable.
- Model registry and comparison governance require evidence and calibration eligibility.
- The ONNX adapters now consume eligible serving pointers in shadow mode. Shadow predictions are recorded for diagnostics; production traffic remains on the baseline.

**Gaps / risks**
- The research evaluator and new staging candidate pipeline use disjoint chronological train, calibration-assessment and final-test cohorts. Real-data evaluation and independent calibration approval remain outstanding.
- Candidate models are not yet accepted as compared on identical holdout observations across all supported cohorts.
- Corners and cards require validated event labels and sufficient samples; their UI presence does not establish valid model coverage.
- The ONNX market-specific feature/input/output contract and shadow inference adapters are implemented. Real-data candidate artifacts, staging runtime parity and production activation remain unverified.
- A passing registry or pointer diagnostic is not proof of a working production inference pipeline.

**Acceptance**
1. Freeze versioned feature schemas and market-specific target definitions.
2. Evaluate champion and challenger on identical chronological holdout cohorts.
3. Fit calibration only on a separate earlier calibration window; reserve final test data from both training and calibration.
4. Publish market × competition × season sample sizes, Brier, log loss, ECE, calibration bins and uncertainty intervals.
5. Mark insufficient-sample or unsupported markets unavailable.
6. Validate artifact hash, ONNX input/output names, tensor shapes, feature ordering, preprocessing, output semantics and runtime parity before any serving change.
7. Keep promotion manual and audited; never promote from headline accuracy alone.

### C. Match Centre and football context

**Present**
- Dynamic Match Centre page and fixture-specific API integration.
- Historical team form and Elo evidence, source counts and feature cutoff metadata.
- Probability dispersion indicators are labelled as dispersion, not calibrated confidence intervals.
- Advanced market groups include scorelines, goals, double chance, corners and cards.
- Optional AI evidence is designed not to block the base Match Centre.

**Gaps / risks**
- The route-level implementation does not prove every match has complete lineups, player statistics, event timelines, xG, shot maps or head-to-head history.
- Match statistics and event-derived markets depend on provider-level availability and verified data.
- Historical context must distinguish competition/season scope and avoid using post-kickoff information.

**Acceptance**
1. Test a completed, upcoming, live, postponed and data-sparse fixture.
2. Verify score, status, kickoff timezone, competition, form, standings and H2H against source records.
3. Verify no future or same-time results enter pre-match features.
4. Verify missing statistics render as unavailable, not zero.
5. Verify all Match Centre sections work on narrow mobile screens and desktop.

### D. Match discovery and prediction browsing

**Present**
- Fixture explorer with country, competition, season, date range, status, text search and pagination.
- Public predictions page with team/competition search and 1X2, over-2.5 and BTTS filters.
- Premium Prediction Centre with market filtering and explicit unavailable-market messaging.

**Gaps / risks**
- Public prediction filter options are narrower than the advanced market set; this is intentional tier separation but must be clear.
- Route-level code does not prove combined filters, pagination, API limits or entitlement boundaries work against the deployed API.
- Prediction snapshots and settlement correctness require database-level validation.

**Acceptance**
1. Exercise combined country/competition/season/date/status filters and pagination.
2. Confirm public users receive only the public allowlist.
3. Confirm subscribers receive only markets their entitlement permits.
4. Confirm search, clear-filter, empty, loading and error states.
5. Reconcile prediction snapshots to fixture IDs and final result settlement.

### E. Personalisation, alerts and mobile experience

**Present**
- Account preferences and saved teams/competitions.
- Saved prediction history.
- Persisted alert preferences including match, prediction, settlement, channel and quiet-hour settings.
- Alert worker for watchlist-scoped match-status, prediction-refresh and settlement-correction events.

**Gaps / risks**
- Actual scheduled execution and delivery-channel credentials are not proven by code presence.
- Delivery retries, deduplication, quiet-hour behaviour and user opt-out require operational tests.
- Responsive design requires real browser acceptance, not only TypeScript/build checks.

**Acceptance**
1. Verify watchlist CRUD is owner-scoped.
2. Verify alert preferences persist and are respected by the worker.
3. Test duplicate events, retries, delayed settlement corrections and quiet hours.
4. Verify notifications are delivered only to the intended account/channel.
5. Run mobile/tablet/desktop browser checks, keyboard navigation and accessible form labels.

### F. Commercial platform and administration

**Present**
- Plans, checkout, payment status, Pesapal webhook, subscriptions and entitlement contracts.
- Admin workflows for users, roles, subscriptions, payments, advertising, marketing, referrals, support and audit.
- Frontend advert slots and campaign analytics surfaces.

**Gaps / risks**
- Payments are not to be activated until sandbox and staging acceptance is complete.
- Admin route visibility is not a substitute for server-side role enforcement.
- Webhook signature validation, replay/idempotency, delayed callbacks, refunds and subscription lifecycle require end-to-end tests.
- Ad impressions/clicks and invoices require reconciliation and fraud/duplicate controls.

**Acceptance**
1. Keep `PAYMENTS_ENABLED=false` outside an explicitly approved sandbox test.
2. Test Pesapal sandbox initiation, callback, verification, duplicate callback, pending, failure and delayed confirmation.
3. Verify payment-to-subscription linkage and entitlement grant/revocation.
4. Test each admin role against permitted and forbidden actions.
5. Reconcile campaign impressions, clicks and invoices; verify no privileged actions bypass audit logging.

## 3. Prioritised implementation backlog

| Priority | Work package | Deliverable | Exit criterion |
|---|---|---|---|
| P0 | Staging and operational evidence | Read-only environment audit, migration reconciliation, provider/run inventory | Actual environment state documented; no production writes |
| P0 | Coverage evidence | Competition-season coverage and provider freshness report | Expected/represented/loaded/failed states reconciled |
| P0 | Prediction validity | Separate calibration cohorts and common holdout comparison | Market-specific evaluation evidence passes minimum gates |
| P0 | Serving safety | ONNX adapter contract and parity tests | Adapter validated but traffic remains unchanged until separate approval |
| P1 | Match Centre acceptance | Fixture-type test matrix and responsive browser checks | All required states pass against staging data |
| P1 | Discovery UX | Combined filters, pagination and public/premium journey tests | No filter or entitlement regressions |
| P1 | Alerts operations | Worker schedule, delivery, retry and quiet-hour evidence | End-to-end alert delivery verified |
| P1 | Commercial acceptance | Payment sandbox, entitlement and admin role tests | Reconciled test transactions; production payments remain disabled |
| P2 | Product differentiation | Explainable forecast evidence, model performance ledger and personalised match radar | User-facing evidence is traceable and statistically qualified |

## 4. Benchmark-to-KFI product decisions

1. **Sofascore pattern:** make the Match Centre the canonical destination from fixtures, predictions and team pages.
2. **Forebet pattern:** make probability forecasts easy to scan across markets, but display only validated markets.
3. **LigaToday pattern:** expose model methodology, historical evaluation and calibration limitations.
4. **AiTipster pattern:** provide a powerful, predictable match finder with combinable filters.
5. **FotMob pattern:** prioritise fast mobile navigation, saved teams and relevant alerts.
6. **FootyStats pattern:** make season-aware team and competition statistics discoverable.

KFI's differentiator should be a traceable forecast: probability + source/feature evidence + data cutoff + model version + uncertainty + independently measured historical performance. Do not reproduce competitor branding, proprietary text or distinctive UI assets.

## 5. Current CI evidence

At audit time, the two GitHub Actions workflows associated with audited commit `b119a764ad0f45de3986e50075f57dd11eddd702` completed successfully:
- KFI commercial platform checks: success.
- KFI quality checks: success.

This verifies the configured CI checks for that commit only. It does not prove staging database migrations, provider ingestion, scheduled jobs, deployed API compatibility, browser journeys, payment processing or production model inference.

## 6. Change-control constraints

- Work only on the existing `development` branch.
- Preserve current working functionality; avoid duplicate modules and unrelated refactors.
- Do not merge to `main`, deploy production, alter production data, enable payments or route model inference traffic without separate explicit approval.
- Staging historical recovery must remain explicitly authorized and guarded.
- Keep all experimental forecasts clearly labelled until their market/competition calibration and evidence gates pass.
- Update this register with commit references and test evidence as each acceptance gate is completed.
