# KFI API

## Local development
1. Create a virtual environment.
2. Install: `pip install -r api/requirements-dev.txt`.
3. Configure values from `api/.env.example` in the backend environment.
4. Run from the repository root: `PYTHONPATH=api uvicorn app.main:app --reload --port 8000`.
5. Health check: `http://localhost:8000/health`.

## Kenya payments
Apply migrations `001_commercial_platform.sql` through `006_commercial_lifecycle.sql` in numeric order. Configure Pesapal sandbox credentials, register the public IPN endpoint using `python api/scripts/register_pesapal_ipn.py`, then set the returned `PESAPAL_IPN_ID`. Configure approved KES plan prices on the backend. See `docs/KFI_PAYMENT_INTEGRATION.md`.

Checkout amounts are selected from backend configuration; the browser never supplies the amount. Payment completion is confirmed by querying Pesapal's transaction-status endpoint from the IPN handler. The first release grants a 30-day term; renewals are manual until recurring-card enrollment is explicitly enabled and tested with the merchant account.
