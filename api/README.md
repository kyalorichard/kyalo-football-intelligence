# KFI API

## Local development
1. Create a virtual environment.
2. Install: `pip install -r requirements-dev.txt`.
3. Copy `.env.example` to `.env` and configure the database and Supabase Auth values.
4. Run from the repository root: `uvicorn api.app.main:app --reload --port 8000`.
5. Health check: `http://localhost:8000/health`.

The API reads the existing `kfi_fixtures` and `kfi_prediction_ledger` JSONB ledgers. Apply `database/migrations/001_commercial_platform.sql` to the same Supabase/PostgreSQL database before using account entitlements.

The subscription read path is present, but payment checkout and webhook writers are intentionally not enabled until merchant/provider configuration is verified.
