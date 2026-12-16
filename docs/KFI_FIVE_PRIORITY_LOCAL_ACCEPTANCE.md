# KFI five-priority local and staging acceptance plan

**Branch:** `development`  
**Prepared:** 2026-12-15  
**Purpose:** One consolidated verification pass across data intelligence, prediction intelligence, football experience, commercial administration and production operations.

This plan does not authorize a production deployment, production database migration, live payment activation or model inference activation. Do not put production credentials in local shells, test fixtures or chat.

## 1. Safe local setup

1. Use a disposable local PostgreSQL database and local Supabase/test-auth configuration where needed.
2. Apply database migrations `001` through `028` in ascending numeric order. Migration 026 creates `kfi_coverage_alert_state`; migration 027 creates indexed `kfi_operation_runs` telemetry; migration 028 adds the default-off production model-serving traffic gate.
3. Keep `PAYMENTS_ENABLED=false`; do not configure live Pesapal credentials.
4. Keep `KFI_ENVIRONMENT=local` for local worker tests. The staging audit script intentionally refuses to run unless `KFI_ENVIRONMENT=staging`.
5. Do not point local or staging ingestion, recovery or audit commands at production.

## 2. Administrator overview analytics acceptance

Using a staging database with synthetic/test data only, verify the administrator overview:

- Daily and monthly revenue are grouped by currency; confirm KES, USD and ETB are never summed together and months with zero receipts appear as zero.
- Supabase Auth registration totals and daily/monthly registration counts match the Auth user records; active/suspended counts reflect `banned_until`. If the API database role cannot read `auth.users`, the UI must show unavailable rather than zero.
- Payment success/failure percentages use resolved paid/failed orders only; pending, cancelled, expired, refunded and reversed orders remain separately visible or excluded from the denominator as documented.
- Fixture freshness shows age, threshold and unknown/stale states; provider status reflects the latest recorded attempt and never assumes an unobserved provider is healthy.
- Prediction generation status distinguishes missing worker telemetry from a successful run; compare its latest ledger timestamp with the scheduler run history.
- Model accuracy and multiclass Brier score use settled, scoreable 1X2 records; calibration metadata and rolling drift are labelled descriptive/review signals, not proof of calibration or automatic promotion.
- Outstanding support counts include open, in-progress and waiting-customer tickets, with high/urgent tickets counted separately.
- Test empty datasets, restricted Auth schema permissions, mixed currencies, failed provider runs, missing worker history and mobile layout.

## 3. Automated checks

### API and worker regression suite

From the repository root:

```bash
python -m pip install -r api/requirements-dev.txt
python -m compileall -q api/app api/scripts
PYTHONPATH=api pytest -q api/tests
```

Targeted coverage operations checks:

```bash
PYTHONPATH=api pytest -q api/tests/test_coverage.py api/tests/test_coverage_alert_worker.py
```

### Shared model and data-engine suite

```bash
python -m pip install -r requirements.txt
python -m compileall -q app src tests
python -m unittest discover -s tests -v
```

### Next.js frontend

From `web/`:

```bash
npm ci
npm run lint
npm run build
```

These commands are provided for the final local pass; no tests are represented as having been run by this implementation update.

## 4. Priority 1 — Data intelligence

- [ ] Provider adapters return valid, normalized records and retain provider/source identifiers.
- [ ] Failed, partial, empty, missing and successful dataset outcomes remain distinguishable.
- [ ] Historical recovery preview shows the intended season/competition scope before execution.
- [ ] Resume/retry does not duplicate fixtures or skip failed datasets.
- [ ] Expected versus represented competition-season datasets are reconciled.
- [ ] Provider freshness is based on recorded runs and configured source SLAs, not assumed uptime.
- [ ] Migration 026 is applied locally; the coverage alert worker creates, deduplicates, changes and resolves alert episodes.
- [ ] In-app notices are queued for active operations administrators; email is queued only with explicit email opt-in.
- [ ] Recovery after resolution creates a new episode; repeat unchanged alerts do not spam administrators.
- [ ] Prediction generation, fixture refresh, coverage-alert, customer match-alert, email-outbox and subscription-reminder runs create records in `kfi_operation_runs` and appear in the Administrator Operations Centre after execution.

Suggested worker command after migrations and a local test administrator are configured:

```bash
KFI_ENVIRONMENT=local DATABASE_URL="$KFI_LOCAL_DATABASE_URL" \
  PYTHONPATH=api python api/scripts/coverage_alert_worker.py
```

## 5. Priority 2 — Prediction intelligence

- [ ] Feature snapshots use only information available before kickoff; simultaneous kickoff times remain in the same evaluation split.
- [ ] Each experiment records market, cohort, feature version, training window, calibration window and holdout window.
- [ ] Calibration observations are separate from final holdout observations.
- [ ] Champion and challenger are evaluated on identical chronological observations.
- [ ] Brier score, log loss, ECE, sample count, reliability bins and uncertainty are reviewed per market/cohort.
- [ ] Markets without adequate labelled event statistics remain unavailable. Where complete event-stat fields exist, specialist walk-forward tests report corner/card count MAE, RMSE and count-distribution log loss using strictly prior same-competition observations.
- [ ] ONNX artifact hashes, input/output names, shapes, feature ordering, preprocessing and runtime parity are validated before any serving change.
- [ ] Model promotion and live inference remain disabled unless separately approved.

## 6. Priority 3 — Football experience

Test at desktop, tablet and narrow mobile widths.

- [ ] Homepage links and fixture/prediction summaries resolve to the correct detail pages.
- [ ] Fixture filters combine correctly across country, competition, season, date and status.
- [ ] Pagination, page-size changes, clear filters, zero-result and API-error states work.
- [ ] Match Centre works for upcoming, completed, live, postponed and sparse-data fixtures.
- [ ] Form, standings and head-to-head context respect competition/season scope and kickoff chronology.
- [ ] Missing lineups, xG, shots, corners or cards are shown as unavailable, never silently as zero.
- [ ] Public prediction fields remain restricted to the public contract.
- [ ] Premium prediction markets respect server-side entitlements and show unavailable markets clearly.
- [ ] Saved teams, competitions and predictions persist to the signed-in owner.
- [ ] Alert preferences, channel opt-ins and quiet hours are respected by the worker.
- [ ] Keyboard navigation, visible focus, labels, contrast and responsive tables/cards are reviewed.

## 7. Priority 4 — Commercial and administrator operations

- [ ] Signup, email confirmation, login, logout, expiry and password recovery work on the intended domain.
- [ ] Free and paid service entitlements are enforced by the API, not only hidden in the UI.
- [ ] Pesapal sandbox initiation, success, pending, failure, duplicate IPN, delayed IPN and status lookup are reconciled.
- [ ] Payment amount, currency, merchant reference and provider transaction ID are checked server-side.
- [ ] Subscription activation, expiry, cancellation, renewal and refund review produce correct entitlements and audit events.
- [ ] Administrator role matrix is verified for read, create, update, approve and restricted actions.
- [ ] Advert campaigns respect placement, start/end times, impression/click idempotency and invoice reconciliation.
- [ ] Marketing requires consent; unsubscribe tokens are one-time/expiry checked.
- [ ] Referral qualification and reward fulfilment are audited.
- [ ] Customer support ticket and reply workflows work for both customer and authorised administrator.
- [ ] No live payment activation occurs during local acceptance.

## 8. Priority 5 — Production operations and release readiness

- [ ] All migrations 001–028 are applied in order to the dedicated staging database.
- [ ] API `/health` and `/ready` pass against staging.
- [ ] Fixture ingestion, prediction generation, match alerts, coverage alerts, email outbox and subscription lifecycle workers have recorded successful runs.
- [ ] Read-only staging audit reports grouped worker run history, latest run times, durations and error summaries; missing history is treated as awaiting evidence, not healthy.
- [ ] Retry, deduplication, failure and stale-data behaviours are reviewed.
- [ ] The coverage alert schedule is enabled only after staging is configured, using repository variable `KFI_ENABLE_STAGING_COVERAGE_ALERTS=true` and secret `KFI_STAGING_DATABASE_URL`.
- [ ] Email delivery uses a verified staging sender and respects channel preferences.
- [ ] Database backup artifacts, retention and a restore rehearsal are evidenced.
- [ ] Security, access control, secrets, CORS, dependency and provider licensing reviews are completed.
- [ ] Rollback steps and an incident owner are documented.
- [ ] The exact release candidate has passing CI and a signed staging acceptance decision.

Read-only staging database audit:

```bash
KFI_ENVIRONMENT=staging DATABASE_URL="$KFI_STAGING_DATABASE_URL" \
  PYTHONPATH=api:. python api/scripts/audit_staging_release.py
```

The audit reports schema, data depth, feature snapshots, experiments, model serving metadata, AI event records, payment configuration, coverage alert episodes and aggregate commercial/notification states. It does not verify browser journeys, real provider availability, payment sandbox success, email delivery, security or backup restoration. A green database audit is not production acceptance.

## 9. Final release decision

A priority is complete only when its code, database, API, frontend, automated tests and operational evidence agree. Mark each checklist item with the exact staging commit/run evidence. Do not mark the platform production-ready solely because the repository builds or CI passes.


## Administrator panel failure handling

- Secondary administrator workspace requests fail independently; a failed panel must not block the shell or successful panels.
- The admin page retains a structured list of failed panel keys and HTTP/API error details, separate from action-level errors.
- Administrators can retry the active workspace from the failure notice. The retry re-runs only the requests associated with the selected tab and preserves the existing role-based API gates.
- During local acceptance, deliberately deny or break one secondary endpoint and confirm the other panels remain visible, the failed endpoint is identified, and retry clears the failure after the endpoint recovers.


## System health diagnostics acceptance

- [ ] The Platform Operations Centre reports database, fixture freshness, prediction freshness, provider telemetry, worker telemetry, coverage-alert schema, authentication configuration and payment-processing state.
- [ ] Healthy, warning, critical, unknown and intentionally disabled states remain distinct; missing telemetry must never be presented as healthy.
- [ ] The overall status is derived from component checks and is explicitly not a production release acceptance decision.
- [ ] Deliberately remove or withhold optional telemetry evidence and confirm the UI reports unknown rather than zero failures or healthy status.
- [ ] Confirm payments disabled is informational and does not trigger a critical operational failure.


## Environment architecture update — 2026-12-16

KFI's accepted architecture uses the existing production Supabase project only; no persistent staging Supabase project or staging database is provisioned. Staging is a stateless Render API health/CORS endpoint plus Vercel Preview UI/build checks. Database migrations, ingestion, feature-store writes, ML candidate registration, authenticated customer journeys, subscriptions and payment callbacks must be validated against disposable local/CI PostgreSQL and test-auth infrastructure. Do not point staging services or test jobs at production. The database-dependent staging GitHub Actions workflows have been retired; the supported orchestration entry point is **KFI one-click platform completion**.
