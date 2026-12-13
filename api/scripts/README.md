# KFI API operations scripts

## Register Pesapal IPN
Configure `PESAPAL_CONSUMER_KEY`, `PESAPAL_CONSUMER_SECRET`, `PESAPAL_BASE_URL`, `PESAPAL_IPN_URL` and optionally `PESAPAL_IPN_NOTIFICATION_TYPE=GET`. Then run:

```bash
python api/scripts/register_pesapal_ipn.py
```

Copy the returned `ipn_id` to the backend's `PESAPAL_IPN_ID` environment variable. Register separately for sandbox and production.
