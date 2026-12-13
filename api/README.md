# KFI API

## Local development
1. Create a virtual environment.
2. Install: `pip install -r api/requirements-dev.txt`.
3. Configure values from `api/.env.example` in the backend environment.
4. Run from the repository root: `PYTHONPATH=api uvicorn app.main:app --reload --port 8000`.
5. Health check: `http://localhost:8000/health`.

## Payments
Apply migrations `001_commercial_platform.sql` and `002_flutterwave_payments.sql` in order. Configure Flutterwave test credentials and server-side KES plan prices. See `docs/KFI_PAYMENT_INTEGRATION.md` for onboarding, settlement, security and launch gates.

The checkout amount is selected from backend configuration; it is never accepted from the browser. Payment completion requires a matching signed webhook and server-side transaction verification. The first release grants a 30-day term; renewals are manual until KES recurring plans are explicitly confirmed and tested with the Kenyan merchant account.
