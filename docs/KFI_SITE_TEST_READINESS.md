# KFI site test-readiness handoff

**Updated:** 17 December 2026  
**Working branch:** `development`  
**Purpose:** establish a single, evidence-based sequence for testing the KFI website against the isolated staging API and database.

## 1. Verified staging baseline

The following evidence is from GitHub Actions run [50048226657](https://github.com/kyalorichard/kyalo-football-intelligence/actions/runs/50048226657), commit `8b66de9497327b23a874ddf43843569ffeb64d43`. Its single staging job and all eleven steps completed successfully.

| Area | Verified result |
|---|---:|
| Neon staging schema | 34 of 34 required tables present |
| Historical recovery | 10 of 10 selected datasets completed; 3,504 fixtures imported |
| Feature snapshots | 500 inserted; 100% completeness; zero temporal-order violations |
| Source availability | 500 snapshots timestamped; zero unknown availability timestamps |
| Chronological market research | Three research-only experiments persisted: 1X2, Over 2.5, BTTS |
| Training/holdout boundary | Training ended 8 Feb 2025; holdout began 9 Feb 2025 |
| Production routing | Not enabled; no candidate promotion |
| Payments | Disabled |

Evidence artifact: `kfi-staging-data-research-evidence` from run 50048226657.

The audit reports 10 represented competition-season pairs across five countries and ten competitions. This is a bounded source sample, not global coverage. Expected-versus-observed fixture reconciliation remains an acceptance task. The audit also reports zero prediction-ledger rows, no staged ONNX artifacts or serving pointers, no worker execution history, and no payment orders.

## 2. Repository updates included for test readiness

- Staging audit now reports represented country/competition/season cohorts, fixture counts, completed fixture counts and date ranges.
- Staging audit now includes per-market experiment windows, sample sizes, metrics, snapshot hashes and promotion flags.
- Fixed experiment aggregation so repeated statuses across markets are counted cumulatively rather than overwritten.
- Added unit tests for the experiment aggregation helper.
- Staging audit remains read-only and does not change serving pointers, production traffic or payment configuration.

## 3. Run automated checks on the current development head

1. Confirm the latest `KFI quality checks` run passes. It covers shared model/data tests, including the new audit-helper tests.
2. Confirm the latest `KFI commercial platform checks` run passes. It covers API regression tests, frontend dependency audit, TypeScript checks and the Next.js build.
3. Confirm the latest `KFI staging data and model research completion` run passes if the audit or data pipeline changes.
4. Run `KFI public site browser acceptance` for homepage, fixtures, predictions and narrow-mobile smoke tests.
5. Run `KFI admin browser acceptance` for authenticated administrator workspaces.

Do not use a green run from an earlier commit as evidence for the current head.

## 4. Configure the non-production site test target

Required GitHub Actions secrets (configure in repository Settings → Secrets and variables → Actions):

- `KFI_DEV_E2E_BASE_URL`: current HTTPS Vercel Preview URL for the `development` branch. It must not be `https://football.richardkyalo.com` or any production origin.
- `KFI_DEV_E2E_ADMIN_EMAIL` and `KFI_DEV_E2E_ADMIN_PASSWORD`: dedicated non-production administrator account.
- `KFI_DEV_VERCEL_BYPASS_SECRET`: only if the Preview deployment is protected.
- `KFI_STAGING_API_URL`: separate Render staging API hostname. The Vercel Preview variable `NEXT_PUBLIC_KFI_API_URL` must point to this exact origin; browser tests now block any other Render API origin and fail if no staging API traffic is observed.
- `KFI_STAGING_DATABASE_URL`: Neon `kfi_staging` database using restricted role `kfi_staging_app`, only for staging workflows.

Never paste secret values into chat, source files or workflow logs. Do not reuse production accounts or credentials.

## 5. Website acceptance sequence

### Public site and API
- Run `.github/workflows/public-site-browser-acceptance.yml` against the configured development Vercel Preview. It checks homepage navigation, fixture filters, prediction filters, application-error states and horizontal overflow at a narrow mobile viewport.
- Open the Vercel Preview and confirm the landing page, navigation, fixture listings and prediction pages render.
- Confirm the frontend calls the staging API, not the production API.
- Verify API `/health` and `/ready`, CORS from the Preview origin, and clear error/empty states.
- Test desktop, tablet and narrow mobile widths.

### Football journeys
- Filter fixtures by country, competition, season, date and status; verify filters compose and clear correctly.
- Test pagination, page-size changes, zero results and API failure handling.
- Open Match Centre pages for upcoming and completed fixtures; confirm form, standings and head-to-head context respect competition and chronology.
- Ensure missing lineups, xG, shots, corners and cards are displayed as unavailable rather than zero.
- Verify prediction markets are shown only when supported by the public response and entitlement; no model candidate should be promoted during testing.

### Authentication and customer workspace
- Test registration, email confirmation, login, logout, expired sessions and password recovery with non-production accounts.
- Verify watchlists, saved predictions, alert preferences, quiet hours and notification opt-ins persist to the signed-in user.
- Confirm premium access is enforced by the API, not merely hidden in the frontend.

### Administrator journeys
- Run `.github/workflows/admin-browser-acceptance.yml` after the Preview URL and dedicated test-admin secrets are corrected.
- Verify Overview, Platform operations, Model governance, Advertiser invoices, Revenue reports and Support desk.
- Test role boundaries with separate least-privilege test accounts; verify restricted actions are denied and audited.
- The current browser workflow intentionally rejects the production domain. Do not weaken this guard to make a test pass.

### Commercial and operations
- Keep `PAYMENTS_ENABLED=false`. Do not use live Pesapal credentials or real-money transactions.
- If sandbox credentials are separately configured, test success, pending, failure, duplicate IPN, delayed callback and reversal in the sandbox only.
- Verify provider refresh, coverage alerts, match-alert and email-outbox workers, subscription reminders and operation telemetry.
- Verify backup retention and perform a restore rehearsal in an isolated target.
- Review security boundaries, CORS, rate limits, webhook signature validation and secret handling.

## 6. Browser isolation finding — 17 December 2026

The first Playwright run confirmed that the Vercel Preview was issuing requests to `https://kyalo-football-intelligence-1.onrender.com`, the production API. The browser run was read-only and did not activate payments or modify model routing, but it is not a valid staging test.

Both public and administrator browser suites now require `KFI_STAGING_API_URL`, block requests to any other Render API origin, and fail when no staging API traffic is observed. The workflows also reject the production website hostname.

Before rerunning:
1. In Vercel Project Settings → Environment Variables, set `NEXT_PUBLIC_KFI_API_URL` for the **Preview** environment to the exact staging Render API URL stored as GitHub secret `KFI_STAGING_API_URL`.
2. Redeploy the current `development` Preview so the public client bundle receives the new value.
3. Ensure the staging API has a non-production authentication configuration and a dedicated staging administrator account. Do not reuse production Supabase/Auth credentials or a production administrator account.
4. Rerun `KFI public site browser acceptance`, then `KFI admin browser acceptance`.

The public browser suite previously reported three passing checks and a fixture filter mismatch on the old Preview build; the subsequent isolation run blocked the production API origin as designed. Do not weaken the guard or accept a browser result while the Preview targets production.

## 7. Acceptance status and release controls

**Current status: staging data pipeline passed; website acceptance is pending.**

The staging audit's `schema_ready_needs_acceptance` result is not a website test pass and is not production approval. The next site-test run must use one exact `development` commit, one Vercel Preview origin, one Render staging API and the Neon staging database.

Production remains unchanged. Keep payments disabled, baseline forecasts authoritative, model traffic off, and do not merge to `main` until the full staging acceptance evidence has been reviewed and an explicit release decision is recorded.
