# Platform roadmap

> Current integration and release checklist: [KFI Master Platform Register](KFI_MASTER_PLATFORM_REGISTER.md). The register supersedes older phase labels where they conflict with the current Next.js/FastAPI commercial architecture.

## Current delivery sequence — 2026-12-14

1. **Platform integration and governance:** frontend/API/database map, public/premium/admin access checks, migration-state verification, branch and pull-request reconciliation, documentation alignment.
2. **Data and model reliability:** season-by-competition coverage, provider freshness, chronological season holdouts, market-specific evaluation/calibration, settlement corrections.
3. **Frontend completion:** responsive UX, fixture and match workflows, prediction centre, performance and coverage views, account and subscription journey.
4. **Administrator integration:** users, subscriptions, payments, refunds, advertising, marketing, referrals, support, data operations and audit.
5. **Commercial readiness:** Pesapal sandbox acceptance, production merchant configuration, email delivery, subscription lifecycle, advertiser billing and revenue reconciliation.
6. **Production operations:** deployment verification, scheduled worker monitoring, backup restoration, security, licensing and incident recovery.
7. **Release acceptance:** full customer/admin journey, documented limitations, rollback plan and explicit release approval.

## Release gates

- Do not enable live payments until sandbox evidence, merchant configuration, IPN verification, prices and terms are approved.
- Do not describe prediction outputs as calibrated or production-validated without reproducible out-of-sample evidence.
- Do not claim complete global or league coverage from configured provider lists; report actual stored competition/season coverage.
- Do not mark a module complete until frontend, API, database, access control, automated tests, deployed workflow and documentation meet the definition of done in the master register.

---


## Release 0.2 — Scientific dashboard foundation
- Professional multi-workspace Streamlit interface.
- Global fixture-store overview, match analysis, scientific descriptive laboratory, walk-forward evaluation and data-quality centre.
- Competition-specific pre-match history cutoff.
- Baseline Poisson score model.
- Pooled corners/cards count distribution withheld below minimum sample size.

## Release 0.3 — Data platform
- Advanced team performance analytics: competition-relative attack and defence indices, points per match, win-rate Wilson intervals, goal-difference volatility, home/away splits and team comparisons.
- Enforce minimum-sample eligibility for rankings; retain low-sample teams with an explicit insufficient-sample status.
- Competition and Team Intelligence workspace: results-derived tables, team profiles, last 5/10/20 form, home/away scoring profiles and competition-local Elo ratings.
- Clearly label reconstructed standings as provisional when source coverage may be incomplete.
- Team identity registry with normalized keys, verified CSV alias mappings, provider provenance and collision review; fuzzy matching remains human-reviewed.
- Curated official competition identity mapping and persistent multi-user alias administration remain follow-on data-governance tasks.
- PostgreSQL/Supabase persistence.
- Raw API payload archive and provenance.
- Competition/season coverage registry.
- Incremental scheduled ingestion outside Streamlit.
- Provider quota and request audit.
- Fixtures, teams, leagues, standings, events, lineups, injuries, odds and match-statistics tables where licensed and available.

## Release 0.4 — Statistical model suite
- Time-decayed attack/defence ratings.
- Dixon–Coles correction.
- Elo ratings.
- Negative Binomial count models.
- Team-specific corners/cards models.
- Rolling-origin and season holdout validation.

## Release 0.5 — ML and calibration
- Feature store and leakage checks.
- Gradient boosting and random forest benchmarks.
- Nested time-series model selection.
- Probability calibration and reliability diagrams.
- Explainability and model registry.

## Release 1.0 — Commercial-grade platform
- Authentication and role-based access.
- Subscription entitlements.
- Reproducible PDF/Excel reports.
- Alerting and prediction history.
- API layer and optional React client.
- Operational monitoring, backups, data governance and licensing review.
