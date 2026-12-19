# KFI Integrated Intelligence Programme

**Branch:** `development`  
**Delivery model:** One integrated programme, delivered in coordinated work packages  
**Release policy:** No merge to `main`, production deployment, paid-provider activation, payment changes or production-model promotion without explicit approval.

## Objective

Deliver four connected capabilities as one platform:

1. Data intelligence and trusted historical coverage.
2. Advanced, market-specific machine learning.
3. Evidence-grounded GPT football intelligence.
4. Production model governance, calibration, monitoring and administrator controls.

The capabilities share a canonical fixture identity layer, provenance contract, feature store, evaluation framework, model registry and operations interface. Build shared foundations once; avoid duplicate ingestion, feature engineering, model metrics and admin controls.

## Integrated architecture

```text
Permitted providers, licensed APIs, official feeds, historical datasets
                              |
                              v
              Source registry + connector adapters
                              |
                              v
          Raw evidence, provenance, hashes and run telemetry
                              |
                              v
        Canonical fixture identity + data-quality validation
                              |
                 +------------+-------------+
                 |                          |
                 v                          v
        Historical feature store      GPT evidence extraction
                 |                          |
                 +------------+-------------+
                              |
                              v
       Market-specific training and walk-forward evaluation
                              |
                              v
        Calibration, uncertainty and drift assessment
                              |
                              v
          Versioned model registry and release gates
                              |
                 +------------+-------------+
                 |                          |
                 v                          v
       Production prediction API      Admin intelligence centre
                 |
                 v
        Match explanations and user-facing insights
```

GPT enriches supplied, permitted evidence and explains model outputs. It is not the statistical forecasting engine, an unrestricted crawler or a source of unsupported match facts.

## Delivery schedule

The schedule is an implementation sequence, not a promise of calendar completion. Work packages can overlap after their interfaces are stable. Each package lands on the existing `development` branch and is validated before the next dependent integration.

| Work package | Indicative duration | Scope | Exit criteria |
|---|---:|---|---|
| WP0 — Contract and audit | 2–3 days | Inventory current connectors, tables, migrations, endpoints, model pipeline, admin UI and tests; define shared schemas and interfaces | Architecture baseline, migration plan, acceptance tests and risk register |
| WP1 — Data intelligence | 1–2 weeks | Source registry, adapter contract, connector expansion, historical discovery/recovery, raw payload/provenance ledger, canonical deduplication, coverage and provider health | Reproducible imports, auditable provenance, dataset outcomes, coverage and quality reports |
| WP2 — Feature store and advanced ML | 1–2 weeks (overlaps WP1 after schema freeze) | Versioned pre-match features, market labels, temporal snapshots, specialist 1X2/goals/BTTS models; corners/cards only where labels are sufficiently complete; ensembles and baseline comparisons | Leakage tests, chronological/season holdouts, Brier/log loss, calibration diagnostics and reproducible experiment records |
| WP3 — GPT football intelligence | 1 week (overlaps WP2) | Permitted news feeds/connectors, structured injuries/suspensions/team news, source evidence and confidence, prediction explanations, research assistant grounded in KFI data | Every extracted claim traceable to evidence; unsupported claims blocked; API costs and rate limits controlled |
| WP4 — Production intelligence and admin | 1–2 weeks | Model registry, calibration gates, drift and data-quality monitoring, retraining proposals, approval workflow, role-based controls, audit trail and rollback | Candidate models cannot promote themselves; admin approval and rollback tested; baseline fallback verified |
| WP5 — Integrated acceptance | 3–5 days | End-to-end, security, performance, migration, recovery and UX tests; staging validation and operating runbook | All acceptance gates passed and release evidence reviewed |

**Indicative total:** approximately 5–8 weeks depending on provider access, historical data completeness and staging test results. WP1–WP3 overlap where safe; WP4 consumes their stable contracts. The schedule does not reduce validation requirements.

## Shared implementation contracts

### Data and provenance
Every ingested record must retain, where available:
- Provider and connector version.
- Source URL or provider record identifier.
- Retrieval timestamp and source publication/effective timestamp.
- Competition, season, fixture and canonical team identifiers.
- Licence/terms reference and retention classification.
- Raw payload hash and normalized-record hash.
- Import run ID, validation outcome and rejection reason.

Use deterministic identity reconciliation. Do not fuzzy-merge fixtures or overwrite conflicting scores without a reviewable resolution.

### Feature store
- Point-in-time, pre-kickoff features only.
- Explicit feature schema/version and computation timestamp.
- Training label and source snapshot references.
- Strict prior-result cutoff; same-day date-only matches excluded.
- Missingness and coverage metrics per feature and market.
- Identical feature snapshots for model comparison.

### Model research and release
- Keep the existing Poisson/Elo/Dixon–Coles baseline active.
- Evaluate candidate models against the baseline on identical chronological and season holdouts.
- Report sample size, market coverage, accuracy, log loss, Brier score, reliability/calibration, and performance by competition/season where supported.
- Prevent leakage, overlapping train/test fixtures and post-kickoff inputs.
- Require calibration and minimum evidence gates before any candidate is considered for release.
- Promotion requires explicit authorized administrator approval, a recorded model version, reproducible experiment and rollback path.
- Automated retraining creates candidate experiments only; it never silently replaces production.

### GPT controls
- Use only explicitly permitted and configured sources.
- Retain evidence text/hash, source URL, timestamps and extraction model/version.
- Separate observed facts, source-reported claims, model estimates and generated explanations.
- Ground explanations in stored forecast features and model output; do not let GPT change probabilities.
- Add prompt-injection resistance, output validation, source confidence and human review for sensitive or ambiguous claims.
- Enforce API budgets, request limits and graceful fallback when unavailable.

### Operations and administrator controls
- Unified views for provider health, catalogue completeness, feature freshness, experiment results, model status, calibration, drift and GPT evidence.
- RBAC enforced server-side.
- Append-only audit events for configuration and model approval actions.
- Safe defaults: optional connectors and AI jobs disabled until configured.
- Alert thresholds and delivery channels configurable without exposing secrets.

## Implementation sequencing and parallelism

- Freeze shared contracts first: source/provenance schema, canonical identifiers, feature schema and experiment record.
- Build connector adapters and provenance storage in parallel with feature-store scaffolding.
- Build market models as independent plugins using the same feature and evaluation contracts.
- Build GPT extraction independently of prediction inference; connect explanations after prediction payloads are stable.
- Build admin pages against versioned API contracts while backend services are implemented.
- Integrate once per work package; run the complete regression suite after each shared schema or migration change.

## Acceptance checklist

- [ ] Historical dataset inventory reconciled; missing/failed/empty outcomes explained.
- [ ] Provider connectors are implemented, tested, licensed and explicitly configured.
- [ ] Raw data and normalized records are traceable to source and retrieval run.
- [ ] Duplicate and conflicting fixture review is auditable.
- [ ] Feature store is point-in-time correct and leakage-tested.
- [ ] Each supported market has adequate labelled data and independent evaluation.
- [ ] Candidate models beat or justify differences from baseline using agreed out-of-sample metrics.
- [ ] Calibration and uncertainty are measured; uncalibrated probabilities are labelled.
- [ ] GPT extractions and explanations are evidence-grounded and reproducible.
- [ ] Drift, stale data and provider failure gates prevent unsafe model activation.
- [ ] Retraining produces candidates only; approval, audit and rollback work.
- [ ] Admin controls are role-protected and tested.
- [ ] Staging end-to-end tests, migration/restore tests and operating documentation pass.

## Out of scope until separately approved

- Production model replacement or automatic model promotion.
- Enabling paid data subscriptions or changing provider billing.
- Unrestricted web scraping, bypassing access controls or collecting data without retention rights.
- Activating GPT or automated news ingestion by default.
- Production deployment, merge to `main), or payment configuration changes.

## Current starting point

The repository already has an initial source registry, OpenFootball/football-data.org/optional API-Football connectors, coverage diagnostics, provider-run telemetry, leakage-aware feature builders, research-only 1X2/Over 2.5/BTTS models, allowlisted RSS/GPT evidence extraction, experiment persistence and a read-only AI admin diagnostic. Historical catalogue refresh is now guarded by dual opt-in and staging confirmation.

The next engineering step is WP0: audit and reconcile these existing components against the shared contracts, then implement WP1–WP4 without duplicating working functionality. Current historical catalogue representation is partial; a successful workflow run is not proof of complete global data coverage.

## Progress tracking

Update this document and `docs/KFI_MASTER_PLATFORM_REGISTER.md` at each integrated work-package completion. Mark capabilities separately as **implemented**, **integrated**, **validated**, or **production-ready**. Do not label a module production-ready solely because code or CI exists.
