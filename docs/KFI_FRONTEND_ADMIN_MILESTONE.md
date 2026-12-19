# KFI consolidated frontend and administrator milestone

**Branch:** `development`  
**Milestone:** KFI-FE-ADMIN-01  
**Status:** Scope approved for implementation; deployment and acceptance pending  
**Purpose:** Deliver the public, member and administrator experience as one coordinated release rather than fragmented page-by-page changes.

This milestone groups all frontend integration and UX work with the administrator backend workflows. It does not authorize production deployment, production database migrations, payment activation or model promotion.

## 1. Frontend workstream — one coherent product experience

### Global shell and navigation
- Standardise the header, active navigation, account state, responsive menu, footer, page width and spacing across desktop, tablet and mobile.
- Ensure navigation destinations resolve to implemented routes; remove or correct dead links and 404 destinations.
- Provide consistent loading, empty, error, retry and success states.
- Apply accessible labels, keyboard focus, contrast, semantic headings and responsive tables/cards.

### Public discovery
- Homepage: verify live overview metrics, fixture and prediction feeds, advertisement placements, and clear routes into Fixtures and Predictions.
- Fixtures: integrate country, competition, season, date, team and status filters; pagination; reset; result count; empty/error states; match-centre links.
- Match Centre: validate upcoming, live, completed, postponed and sparse-data states; show form, standings, head-to-head and statistics only when supported by data.
- Predictions: search and market filters, reliable pagination, clear probability presentation, transparent model caveats and match-analysis links.
- Coverage: explain country, competition and season coverage; freshness and provider run status; missing metadata; distinguish represented data from provider availability.
- Performance: show settled sample counts, market/date cohorts, metrics and limitations; do not show accuracy claims without settled evaluation evidence.

### Member experience
- Dashboard: account and membership status, fixtures, forecasts, alerts, refresh and clear unavailable-data states.
- Premium Prediction Centre: enforce entitlement server-side; explain unavailable markets and insufficient statistics; saved predictions and analysis links.
- Account: profile, marketing consent, membership, payments, notifications, support, cancellation/refund requests and referrals.
- Preferences: team/competition watchlist, stable identity selection, alert channels, quiet hours, timezone, save/remove feedback.
- Subscription and payment return: plans and server-calculated prices; pending/success/failure/delayed confirmation; never activate membership from browser redirect alone.
- Authentication: signup, confirmation, login, logout, password recovery and redirect handling.
- Alerts: visible unread state, mark-read actions, preferences and transparent delivery status.

### Shared UI and quality
- Reuse consistent page, card, filter, table, form, alert, status and advertisement components.
- Verify all frontend API calls against the actual API contract.
- Never render missing statistical fields as zero.
- Keep the Streamlit research application separate from the commercial Next.js frontend.

## 2. Administrator backend workstream

The existing admin API and UI already contain broad capability areas. This milestone integrates and hardens them; it must not duplicate existing endpoints unnecessarily.

### Admin access and security
- Verify server-side role enforcement for every admin endpoint and action.
- Enforce least-privilege roles, active/inactive administrator status and super-admin-only role provisioning.
- Ensure customer-facing users cannot call admin routes by manipulating the UI.
- Record sensitive changes in the audit log with actor, target, action, timestamp and relevant change details.
- Review pagination, input validation, safe error responses and rate/abuse controls for privileged operations.

### Administrator workspace
- Overview: platform KPIs, data health, commercial activity and operational alerts.
- Data operations: provider freshness, ingestion outcomes, coverage alerts, fixture identity review and adjudication workflows.
- Model governance: model registry, experiment comparison, artifact intake, serving status, diagnostics, promotion/rollback gates and immutable history. Experimental or uncalibrated models remain clearly labelled and cannot be promoted without evidence and approval.
- Customers and administrators: customer search, account/subscription visibility, administrator role provisioning and status changes.
- Subscriptions and payments: transaction lookup, status reconciliation, renewal/expiry visibility and manual review workflows.
- Refunds and cancellations: request queues, approve/reject/fulfil states, reason capture and audit trail.
- Advertising: campaign creation/editing, placements, scheduling, creative validation, publish/pause, impressions, clicks, invoices and revenue reporting.
- Marketing and referrals: opt-in audience controls, campaign lifecycle, unsubscribe safeguards, referral qualification and reward fulfilment.
- Services and entitlements: catalogue configuration and server-side access enforcement.
- Support: ticket queues, replies, status changes and customer notification.
- Operations: worker run history, last success, duration, failure summaries, retries and stale-run alerts.
- Audit and settings: searchable audit history and controlled configuration changes.

### Backend contracts and operational behaviour
- Every admin screen action must map to a documented endpoint and explicit success/error response.
- Mutations must validate state transitions and be idempotent where retries are possible.
- Payment reconciliation must validate provider references, amount and currency; do not treat browser return as payment confirmation.
- Campaign and marketing actions must honour consent, schedule windows and unsubscribe state.
- Model-serving changes must preserve rollback metadata and require explicit governance approval.
- Operational panels must distinguish missing telemetry from healthy operations.

## 3. Integrated acceptance gates

| Gate | Required evidence |
|---|---|
| Route integrity | Every navigation item and primary action opens the intended page; no unexpected 404s |
| Responsive UX | Desktop, tablet and mobile acceptance across public, member and admin routes |
| API integration | Each page's requests match API contracts and handle loading, empty, success and error states |
| Authentication | Signup, confirmation, login, logout, recovery and expired-session tests |
| Entitlements | Free, paid, expired and admin-only access verified at API level |
| Data integrity | Filters, pagination, season counts, identity keys and missing-statistic handling verified |
| Admin security | Role matrix tests for read/create/update/approve/restricted actions; unauthorized requests rejected |
| Auditability | Sensitive admin mutations create complete audit records |
| Commercial safety | Pesapal success/pending/failure/duplicate/delayed IPN tests in sandbox; production payments remain disabled until separately approved |
| Notifications | Watchlist, quiet hours, channel consent, idempotency, retries and worker telemetry verified |
| Model governance | Chronological holdout, calibration evidence, sample thresholds and promotion controls verified |
| Operations | Worker history, stale-run handling, backups and restore rehearsal evidenced |
| Automated quality | API tests, frontend lint/build and relevant end-to-end tests pass on the exact release commit |

## 4. Implementation sequence within this single milestone

1. Establish route/API contract inventory and fix broken navigation and 404 destinations.
2. Consolidate shared frontend components, page states, responsive layout and accessibility.
3. Complete public discovery and Match Centre workflows.
4. Complete member dashboard, account, preferences, notifications and subscription workflows.
5. Integrate every administrator panel with the corresponding backend contract and role matrix.
6. Complete admin operational telemetry, audit and governance workflows.
7. Run full regression, responsive, security and end-to-end acceptance; publish a single milestone report with evidence.

The sequence is an execution order, not separate release milestones. The entire workstream is accepted as one milestone only after all gates pass.

## 5. Environment and release safeguards

- Continue work on `development`; do not merge to `main` without an explicit release decision.
- Production database access for development testing remains read-only unless the user explicitly authorises a specific write operation.
- Do not run migrations, historical backfills, fixture refreshes, prediction generation or worker jobs against production as part of frontend acceptance.
- Keep payments disabled in development and staging.
- Do not expose database credentials, Supabase service-role keys or private API secrets to browser code or `NEXT_PUBLIC_*` variables.
- Apply and verify schema changes on a dedicated staging database first. No schema change is assumed deployed because a migration file exists.
- Do not claim the milestone is complete based only on CI, a successful build or the presence of code. Record deployed commit, test run IDs and browser/API acceptance evidence.
