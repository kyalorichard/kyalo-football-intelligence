# KFI Kenya Payment Integration

## Provider selection and regulatory position

**Primary integration: Pesapal Limited.** The Central Bank of Kenya's authorized PSP directory dated 10 August 2026 includes Pesapal Limited and approves merchant payment processing services. Pesapal also states that it is regulated by the CBK. It accepts local mobile money and international card brands and documents API 3.0 for custom websites.

**Flutterwave: conditional alternative only.** Flutterwave has Kenyan terms and a Kenyan registered entity, but its legal entity was not found in the CBK 10 August 2026 authorized PSP directory reviewed for this implementation. Do not route KFI live payments through it unless Flutterwave provides written evidence of the applicable Kenyan authorization or the licensed acquiring/processing partner and contractual structure.

**IntaSend: not selected for launch.** Its API and pricing are interesting, but the current CBK directory status was not established in the evidence reviewed. Request written regulatory/partner details before using it for live Kenyan merchant collections.

## Pesapal methods
- M-Pesa and local mobile money.
- Visa and Mastercard; Pesapal's merchant information also lists American Express.
- International card acceptance is subject to merchant account activation, card acquiring and supported customer-country rules.
- Recurring card subscriptions are documented using tokenization and customer consent. M-Pesa recurring debits are not assumed.

## Subscription approach
Initial release: one-off KES payment for a 30-day membership, then customer-initiated renewal. Pesapal's recurring-card facility may be enabled after merchant approval and sandbox validation. Recurring must be an explicit opt-in, with clear renewal terms, cancellation and failed-payment handling. Do not represent M-Pesa as automatically recurring.

## Settlement architecture
1. KFI creates a unique server-side payment order and calculates the amount from backend plan configuration.
2. FastAPI obtains a short-lived Pesapal API 3.0 access token.
3. FastAPI calls SubmitOrderRequest and stores the Pesapal tracking ID.
4. Customer is redirected to Pesapal's hosted checkout to choose an available method.
5. Pesapal redirects the customer to KFI and sends an IPN notification to `GET/POST /v1/webhooks/pesapal`.
6. KFI obtains a fresh access token and calls GetTransactionStatus using the tracking ID. The callback/IPN payload itself is not treated as proof of payment.
7. KFI matches tracking ID, merchant reference, amount and KES currency against the pending order.
8. Only a COMPLETED status activates 30 days of membership.
9. Collections are settled to the approved Kenyan merchant bank account under the Pesapal merchant agreement. Pesapal's FAQ states settlements are requested by the merchant and can take up to 72 working hours (three working days).
10. Reconcile the Pesapal merchant dashboard and bank statement daily.

## Published settlement information
Pesapal says funds are held in a trust account until the merchant requests settlement to a bank account in the country of registration. Its published FAQ gives a maximum of three working days for settlement after withdrawal request. Confirm settlement cut-offs, fees, reserve/hold terms, refund process and payout currency in the signed merchant agreement.

## Merchant onboarding checklist
Prepare the legal entity/sole-proprietor details, registration documents as applicable, KRA PIN, beneficial owner/director identification, proof of business and residential address, Kenyan bank settlement details, verifiable website, contact details, business description and estimated monthly turnover. Pesapal will provide the definitive onboarding checklist and merchant agreement.

Disclose KFI's actual football analytics and prediction product, including any betting-related functionality. Obtain written approval for the product category; do not misdescribe it as unrelated software.

## Implemented API
- `GET /v1/plans`: public plan catalogue with server-controlled KES prices.
- `POST /v1/payments/checkout`: authenticated Pesapal hosted order creation.
- `GET /v1/payments/{tx_ref}`: authenticated owner-only payment status.
- `GET /v1/webhooks/pesapal`: IPN handler that accepts registered GET or JSON POST notifications and independently queries Pesapal transaction status.

## Database migrations
Apply in order:
1. `database/migrations/001_commercial_platform.sql`
2. `database/migrations/002_pesapal_payments.sql`
3. Apply `database/migrations/016_integrated_intelligence_contracts.sql` after migration 015, then apply `database/migrations/017_payment_subscription_link.sql`; it adds the originating payment-order reference to each new subscription term.

The payment order table stores the KFI merchant reference, Pesapal order tracking ID, amount, currency, verified payment method and provider confirmation code. IPN events are idempotent through the payment-event table. Existing fixture and prediction ledgers are unchanged.

## Environment variables
Backend only:
- `DATABASE_URL`
- `SUPABASE_URL`
- `SUPABASE_ANON_KEY`
- `ALLOWED_ORIGINS`
- `PESAPAL_CONSUMER_KEY`
- `PESAPAL_CONSUMER_SECRET`
- `PESAPAL_BASE_URL`: sandbox `https://cybqa.pesapal.com/pesapalv3`; live `https://pay.pesapal.com/v3`.
- `PESAPAL_IPN_ID`: ID returned by IPN registration.
- `PESAPAL_IPN_URL`: public FastAPI endpoint used by the registration script.
- `WEB_BASE_URL`
- `KFI_PLAN_PRICES_KES_JSON`: e.g. `{"starter":400,"professional":900,"vip":1900}`. These are examples, not approved KFI prices.

Never commit merchant credentials. Never expose secrets in `NEXT_PUBLIC_*` variables.

## IPN registration
Run `python api/scripts/register_pesapal_ipn.py` with Pesapal credentials and the public `PESAPAL_IPN_URL` configured. The API endpoint accepts both GET query-string IPNs and JSON POST IPNs; keep `PESAPAL_IPN_NOTIFICATION_TYPE` aligned with the method selected during registration. Copy the returned `ipn_id` into `PESAPAL_IPN_ID`. Register once per environment (sandbox and production separately).

## Launch gates
- Pesapal merchant account approved for KFI's actual product category.
- Confirm M-Pesa, local cards and international card brands are enabled.
- Confirm KES collection, bank settlement currency, fees, payout schedule and refund workflow.
- Run sandbox cases: success, failed, reversed, delayed IPN, duplicate IPN, wrong amount, wrong currency and mismatched merchant reference.
- Confirm the payment return page shows the verified backend status.
- Test recurring card opt-in/cancellation separately before enabling it.
- Switch to production credentials only after merchant approval and end-to-end tests.
