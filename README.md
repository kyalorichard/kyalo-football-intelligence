# Kyalo Football Intelligence

Global football data analysis and probabilistic forecasting workspace. This repository is an evolving research MVP; the current model outputs are experimental baselines, not guaranteed outcomes.

## Current application

- Executive overview of the fixtures currently stored.
- Match intelligence: 1X2, totals, BTTS, double chance and scoreline probabilities.
- Scientific laboratory: descriptive match-goal distributions.
- Model validation: chronological expanding-window, competition-specific backtest with multiclass Brier score, log loss and accuracy.
- Data quality: missingness, duplicates, completeness and locally represented competitions.
- API-Football v3 fixture and available match-statistics ingestion.
- Corners/cards count distributions using Poisson or moment-matched Negative Binomial only when at least 20 fixture-level observations are available. These are global descriptive baselines, not yet team-specific or calibrated.

## Deploy on Streamlit Community Cloud

Repository: `kyalorichard/kyalo-football-intelligence`  
Branch: `main`  
Entrypoint: `app/streamlit_app.py`  
Python: 3.12

Add the following in App settings → Secrets:

```toml
API_FOOTBALL_KEY = "your-private-api-key"
```

Never commit secrets or API keys.

## Run locally

```bash
python -m venv .venv
# Windows: .venv\Scripts\Activate.ps1
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
streamlit run app/streamlit_app.py
```

## Data and coverage caveats

API-Football coverage differs by competition, season and data type. The provider's leagues endpoint includes coverage flags; the application must not interpret missing statistics as zero or imply that a global fixture pull represents all competitions. Check current coverage, plan limits, recommended call frequencies and data licensing before scaling collection or redistribution.

Official documentation: https://www.api-football.com/documentation-v3  
Coverage: https://www.api-football.com/coverage/  
Streamlit deployment: https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/deploy  
Secrets: https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/secrets-management

## Scientific safeguards and known limitations

- Match prediction uses a baseline independent-Poisson goals model. It is not a trained XGBoost, Bayesian or Dixon–Coles model.
- The current backtest is a simple chronological same-competition expanding-window evaluation. It does not yet implement nested hyperparameter selection, probability calibration, season holdouts or uncertainty intervals.
- Corners/cards use pooled historical count distributions and are not yet team/opponent/competition-specific predictive models. They should not be promoted as validated markets.
- The current local CSV store is not durable on Streamlit Community Cloud. Add managed PostgreSQL (e.g. Supabase) and an external scheduled worker before enabling unattended production ingestion.
- Avoid data leakage: only matches completed before the target kickoff should be used for its forecast.
- Accuracy must be measured out of sample using proper scoring rules and calibration diagnostics, not selected by apparent hit rate on training data.
