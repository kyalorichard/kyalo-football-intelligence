# Kyalo Football Intelligence — MVP v0.1

A standalone Streamlit application for football fixture ingestion and transparent probability-based match analysis.

## Deploy on Streamlit Community Cloud

1. Connect this GitHub repository at https://share.streamlit.io/.
2. Select branch `main`.
3. Set the main file path to `app/streamlit_app.py`.
4. Under App settings → Secrets, add:

```toml
API_FOOTBALL_KEY = "your-private-api-key"
```

Never commit an API key, `.env`, or Streamlit secrets file.

## Run locally

```bash
python -m venv .venv
# Windows: .venv\Scripts\Activate.ps1
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
streamlit run app/streamlit_app.py
```

## MVP features

- API-Football v3 fixture retrieval, subject to provider coverage and plan quota.
- Recent completed team match collection.
- Baseline Poisson goal model for 1X2, goal totals, BTTS, double chance and correct-score candidates.
- Historical corners/cards averages shown only when sufficient observations exist; calibrated corners/cards probabilities are not yet implemented.
- CSV storage for local MVP testing.

## Important deployment limitation

Streamlit Community Cloud is suitable for the user interface, not for persistent local data storage or an always-on scheduler. Its local filesystem may be reset. For dependable automated ingestion and retained history, the next phase should add managed PostgreSQL (for example Supabase) and an external scheduled worker (for example GitHub Actions or a hosted job runner). Do not run the APScheduler process inside the Streamlit app.

## Data coverage and responsible use

API-Football coverage varies by competition, season and data type. Treat unavailable values as missing, not zero. Review current provider pricing, request quotas, terms and redistribution rights before production or commercial use. Do not bypass logins, CAPTCHAs, access controls or website terms.

Official documentation: https://www.api-football.com/documentation-v3
Coverage: https://www.api-football.com/coverage/
Pricing: https://www.api-football.com/pricing

## Prediction limitations

Outputs are statistical estimates, not guarantees or betting instructions. This MVP uses a baseline Poisson model and has not yet undergone comprehensive time-based backtesting or probability calibration. Corners and cards markets should remain unavailable until enough relevant historical data and validated count models are implemented.
