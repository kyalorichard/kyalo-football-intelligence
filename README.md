# Kyalo Football Intelligence

> **Platform status and architecture:** KFI now has two connected application surfaces: the commercial Next.js + FastAPI platform and the retained Streamlit research workspace. The current architecture, route/API inventory, database migrations, release gates and prioritized work backlog are maintained in [the KFI Master Platform Register](docs/KFI_MASTER_PLATFORM_REGISTER.md). The integrated WP0–WP5 execution sequence and acceptance criteria are maintained in [the KFI Integrated Implementation Roadmap](docs/KFI_INTEGRATED_IMPLEMENTATION_ROADMAP.md). Treat that register as the source of truth for integration and release readiness. The consolidated [five-priority local and staging acceptance plan](docs/KFI_FIVE_PRIORITY_LOCAL_ACCEPTANCE.md) provides the final verification sequence.

## Current commercial platform architecture

- **Web:** Next.js application in `web/` (Vercel root directory: `web`).
- **API:** FastAPI application in `api/` (Render root directory: `api`).
- **Shared intelligence:** provider ingestion, model and prediction services in `src/kfi/`.
- **Database:** PostgreSQL/Supabase migrations in `database/migrations/`; migrations 001–027 are present in the repository, but their application state must be verified in each environment.
- **Background operations:** GitHub Actions workflows and API worker scripts.
- **Research UI:** Streamlit application in `app/streamlit_app.py`, retained separately from the commercial web deployment.

The commercial platform includes public and premium prediction feeds, match and performance views, account and subscription workflows, payment integration, administrator operations, marketing, referrals, support and advertising foundations. Code presence does not imply production activation. Payments remain disabled by default until the production release gates in [the deployment runbook](docs/PRODUCTION_DEPLOYMENT_RUNBOOK.md) are satisfied.

## Working and release branches

- `development` is the sole active development branch and the branch used by the staging instructions.
- `main` is the release branch.
- Existing feature branches and pull requests must be reconciled before they are closed or deleted. Do not merge into `main` without a release decision.
- Apply and verify all database migrations `001–027` in order. The API `/ready` probe checks the core application schema and authentication configuration. The read-only staging audit additionally requires persistent coverage operations alerts (migration 026) and worker execution telemetry (migration 027).

---


Global football data analysis and probabilistic forecasting workspace. This repository is an evolving research MVP; the current model outputs are experimental baselines, not guaranteed outcomes.

## Current application

- Executive overview of the fixtures currently stored.
- Match intelligence: 1X2, totals, BTTS, double chance and scoreline probabilities.
- Competition & team intelligence: results-derived competition tables, team profiles, last 5/10/20 match form, home/away scoring profiles and competition-local Elo ratings.
- Team identity registry: accent/case/punctuation normalization, explicit CSV alias mappings, provider provenance and collision audit. Ambiguous names are never fuzzy-merged automatically.
- Advanced team performance: competition-adjusted attack/defence indices, points and win rates with Wilson intervals, goal-difference volatility, home/away splits and up-to-four-team comparisons. Rankings enforce a user-selected minimum match sample.
- Predictive team strength workspace: chronological Elo ratings, recency-weighted attack/defence estimates shrunk toward competition baselines, approximate uncertainty intervals and downloadable strength ratings. These remain exploratory descriptive inputs until validated out of sample.
- Four-variant walk-forward forecast benchmark includes a stronger team-strength shrinkage ablation (prior strength 10 versus 5), tested on the same chronological fixtures as existing variants.
- Scientific laboratory: descriptive match-goal distributions.
- Model validation: chronological expanding-window, competition-specific backtest with multiclass Brier score, log loss and accuracy, plus separate binary market backtests for Over 1.5/2.5/3.5 goals and BTTS Yes.
- Forecast snapshots carry an explicit model version, active model specification, calibration status, training-data cutoff and per-market availability metadata. The Prediction Centre displays the model version and data cutoff alongside probabilities; unavailable corners/cards markets remain explicitly unavailable rather than inferred as zero.
- Calibration experiments split strictly between distinct kickoff timestamps, keeping simultaneous fixtures together and preventing timestamp overlap between calibration and later holdout samples.
- Data quality: missingness, duplicates, completeness and locally represented competitions.
- Multi-provider fixture/result ingestion through OpenFootball, football-data.org and the retained opt-in API-Football adapter.
- Corners/cards count distributions using Poisson or moment-matched Negative Binomial only when at least 20 fixture-level observations are available. The specialist walk-forward evaluator now scores total corners, yellow cards and red cards from strictly prior same-competition observations where complete event labels exist, reporting MAE, RMSE and count-distribution log loss. These remain pooled descriptive baselines, not team-specific or calibrated market models.

## Multi-provider football data layer

KFI now supports a provider-independent ingestion layer:

- **OpenFootball** is the default no-token source. The API catalogue importer requests the five configured seasons `2022-23` through `2026-27` by default, using the competition files defined for each season. Set `OPENFOOTBALL_SEASONS` to change the season list. If `OPENFOOTBALL_DATASETS` is set, that explicit JSON URL array overrides the season-based defaults; check this variable if the admin panel reports fewer seasons or datasets than expected. Full historical imports require both `REFRESH_FULL_CATALOGUE=true` and the explicit `KFI_ALLOW_HISTORICAL_BACKFILL=true` authorization; the latter defaults to false in GitHub Actions and must only be enabled after verifying that `DATABASE_URL` targets staging. The Streamlit interactive import remains bounded separately. Competition availability varies by season, so this is not a claim of complete league or worldwide coverage. The football.json datasets are published under CC0 and contain fixtures/results for selected competitions. Dataset update cadence varies; the JSON mirror documents daily generation for current-season files.
- **football-data.org v4** is optional. Register for a token and add `FOOTBALL_DATA_TOKEN` to Streamlit Secrets. Its Free tier currently lists 12 competitions, basic fixtures/results/tables and 10 calls per minute; verify current limits before production use.
- **API-Football** remains an opt-in adapter, but is not called by default. Set `KFI_DATA_PROVIDERS` explicitly to include it only when account access is valid.

Default provider selection: `openfootball,football_data`. A missing football-data token simply leaves OpenFootball active. Optional settings:

```toml
FOOTBALL_DATA_TOKEN = "your-private-token"
KFI_DATA_PROVIDERS = "openfootball,football_data"
OPENFOOTBALL_SEASONS = "2022-23,2023-24,2024-25,2025-26,2026-27"
REFRESH_FULL_CATALOGUE = "true"
# Optional explicit URL list; when set, it overrides OPENFOOTBALL_SEASONS:
# OPENFOOTBALL_DATASETS = '["https://raw.githubusercontent.com/openfootball/football.json/master/2026-27/en.1.json"]'
```

OpenFootball fixtures provide a calendar date and sometimes a local kickoff time without a guaranteed timezone. KFI retains that local time separately and does not convert it to UTC or invent venue data, statistics or scores. Team/competition IDs generated from names are source-local identifiers, not official federation IDs. Exact `match_key` matches are reconciled across providers, preferring verified UTC kickoff times and retaining contributing source names/URLs. Team-name alias resolution is not yet a fully curated entity-resolution system. The Competition & Team Intelligence workspace therefore uses team names within the selected competition and labels reconstructed tables as provisional where coverage may be incomplete. Elo ratings are competition-local descriptive indicators, not calibrated win probabilities.

Provider records retain `data_source`, `source_url`, `source_fixture_id` and `kickoff_precision`. Missing corners/cards/player data remain null. Do not interpret absence as zero or assume these sources provide equivalent coverage.

Official references:
- OpenFootball datasets and CC0: https://github.com/openfootball/football.json
- football-data.org API and limits: https://www.football-data.org/documentation/api
- football-data.org Free tier: https://www.football-data.org/client/register

## Deploy the retained Streamlit research workspace

Repository: `kyalorichard/kyalo-football-intelligence`  
Branch: `main`  
Entrypoint: `app/streamlit_app.py`  
Python: 3.12

OpenFootball works without a key. To enable the additional football-data.org source, add its token in App settings → Secrets:

```toml
FOOTBALL_DATA_TOKEN = "your-private-token"
KFI_DATA_PROVIDERS = "openfootball,football_data"
```

Never commit secrets, API keys or database connection strings. For PostgreSQL persistence, add `DATABASE_URL` to Streamlit Secrets; use a managed PostgreSQL connection string with SSL enabled.

## Run locally

```bash
python -m venv .venv
# Windows: .venv\Scripts\Activate.ps1
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
streamlit run app/streamlit_app.py
```

## PostgreSQL setup and CSV migration

1. Create a managed PostgreSQL database (for example, Supabase) and obtain its PostgreSQL connection string. Use the provider's pooled connection string if direct connections are restricted; keep SSL enabled.
2. Add `DATABASE_URL` to Streamlit Community Cloud → App settings → Secrets:
   ```toml
   DATABASE_URL = "postgresql://..."
   ```
3. If you have existing KFI CSV files, place them in the local repository's `data/` directory and run:
   ```bash
   pip install -r requirements.txt
   DATABASE_URL="postgresql://..." python scripts/migrate_csv_to_postgres.py
   ```
   On Windows PowerShell:
   ```powershell
   $env:DATABASE_URL = "postgresql://..."
   python scripts/migrate_csv_to_postgres.py
   ```
4. The migration is repeatable: matching keys are upserted and the original CSV files are retained. Review the per-table row counts before switching production traffic.

The migration script does not download data from a running Streamlit Cloud instance. If your only copy of the CSV files is inside an ephemeral cloud container, first export/download those files from the app or recover them from a local backup. Do not assume Streamlit Cloud's local filesystem is accessible to this migration command.

## Data and coverage caveats

API-Football coverage differs by competition, season and data type. The provider's leagues endpoint includes coverage flags; the application must not interpret missing statistics as zero or imply that a global fixture pull represents all competitions. Check current coverage, plan limits, recommended call frequencies and data licensing before scaling collection or redistribution.

Official documentation: https://www.api-football.com/documentation-v3  
Coverage: https://www.api-football.com/coverage/  
Streamlit deployment: https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/deploy  
Secrets: https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/secrets-management

## Scientific safeguards and known limitations

- The active shared forecast implementation is versioned as `kfi-poisson-elo-dc-v2-venue`. It combines time-decayed goal-rate estimates, team attack/defence shrinkage, Elo information and a Dixon–Coles low-score adjustment. It remains an `uncalibrated_research_baseline`; do not describe it as a production-calibrated or guaranteed prediction model.
- Chronological walk-forward and market-specific evaluation utilities are present. A strict season-holdout evaluator now trains only on earlier seasons within each competition; validate it against the deployed multi-season catalogue before relying on its results. Provider freshness and fixture metadata completeness are exposed in the Coverage monitor. These are research diagnostics, not model release approval or production performance claims.
- Corners/cards are conditional pooled count-distribution baselines, not yet validated team/opponent/competition-specific market models. They must remain unavailable when required statistics or sample sizes are insufficient.
- The commercial platform uses the shared PostgreSQL/Supabase database through FastAPI. The legacy Streamlit workspace can use optional managed PostgreSQL persistence; without a database URL it retains a local CSV prototype store, and Streamlit Community Cloud local files are ephemeral.
- Avoid data leakage: only matches completed before the target kickoff should be used for its forecast. Simultaneous kickoff timestamps must remain together when constructing chronological holdouts.
- Accuracy must be measured out of sample using proper scoring rules, market-specific sample sizes and calibration diagnostics, not selected by apparent hit rate on training data.
