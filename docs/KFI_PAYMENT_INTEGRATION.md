# KFI Kenya Payment Integration

## Provider decision

**Primary: Flutterwave Kenya.** KFI will use one hosted checkout integration for KES payments with the available methods `card, mpesa`. Flutterwave's Kenya payment-method documentation maps KES to card and M-Pesa. Its Kenyan M-Pesa API supports KES charges. Its hosted checkout supports payment options and server-generated transaction references.

**Alternative: Pesapal Kenya.** Keep as the second provider option if Flutterwave merchant onboarding, pricing, settlement, or KES subscription capability is unsuitable. Pesapal is regulated by the Central Bank of Kenya, accepts mobile money and cards, and documents recurring card payments using tokenization.

**Cost benchmark: IntaSend.** Its Kenya docs show M-Pesa, cards and hosted checkout, and its published support page lists indicative fees of 1% M-Pesa, 3.5% local cards and 4.5% international cards. Obtain a written merchant quote and confirm recurring-card support before choosing it over Flutterwave.

## Flutterwave published Kenya pricing (reviewed 13 Dec 2026)
- Local cards: 3.2%.
- International cards: 4.8%.
- Wallets/mobile money: 2.9%.
- Local settlements: published as next day.
- International settlement: varies by region; international card proceeds are described as settled in local currency by default.
- Transfer to bank or mobile money: KES 100 per transfer.
- Fees exclude VAT and other applicable taxes.

Fees, payout timing, currency conversion and limits must be reconfirmed in the merchant dashboard/contract before launch.

## Important subscription limitation
The first production integration creates a one-month KES membership following a verified payment. Both card and M-Pesa are accepted through hosted checkout. **Renewals are manual in this release.**

Flutterwave documents recurring payment plans, but the public payment-plan creation schema does not establish that KES recurring plans are enabled for this specific Kenyan merchant account. Do not configure a payment_plan ID until Flutterwave confirms KES recurring billing and provisions a KES plan. Once confirmed, implement recurring renewal and cancellation webhook events, then test them in sandbox. Pesapal separately documents recurring card subscriptions; M-Pesa should remain customer-initiated unless the provider explicitly supports a compliant recurring mandate.

## Merchant onboarding checklist
Flutterwave's Kenya onboarding guidance lists requirements depending on business type. Prepare:
- Verifiable website showing KFI's actual service and contact details.
- Business registration certificate if registered as a sole proprietorship or company.
- KRA PIN certificate.
- Owner/director identity documents and proof of address.
- Business/operational address evidence.
- Bank account or supported mobile-money payout details.
- Estimated monthly turnover and a clear business profile.
- For a company: incorporation documents, CR12, memorandum/articles, shareholder information and board resolution where requested.
- If the owner is a foreign national, applicable Kenyan residence/work authorization may be required.

Disclose KFI's actual sports analytics, prediction and any betting-related features to the provider during underwriting. Do not describe or disguise the service inaccurately. Obtain written approval for the business category before taking live payments.

## Settlement architecture
1. Customers pay in KES through Flutterwave hosted checkout.
2. Flutterwave processes card or M-Pesa.
3. Flutterwave sends a signed webhook to `POST /v1/webhooks/flutterwave`.
4. KFI validates the `verif-hash` header using `FLUTTERWAVE_SECRET_HASH`.
5. KFI independently verifies the transaction using `GET /v3/transactions/{id}/verify`.
6. KFI matches the transaction reference, amount and currency to a server-created pending order.
7. Only then does KFI activate a 30-day membership in `kfi_subscriptions`.
8. Flutterwave settles proceeds to the approved Kenyan bank account or supported mobile-money payout destination under the merchant agreement.
9. Reconcile the provider dashboard/payout statements against KFI's payment ledger at least daily.

Do not treat a browser redirect or client callback as payment proof. Never store card numbers, CVV or raw card credentials.

## Implemented API
- `POST /v1/payments/checkout`: authenticated; amount and plan are server-controlled; returns hosted checkout URL.
- `GET /v1/payments/{tx_ref}`: authenticated owner-only payment status.
- `POST /v1/webhooks/flutterwave`: verifies signature and independently verifies transaction before membership activation.

## Database
Apply migrations in order:
1. `database/migrations/001_commercial_platform.sql`
2. `database/migrations/002_flutterwave_payments.sql`

The new `kfi_payment_orders` table stores transaction reference, user, plan, amount, currency, provider transaction ID and payment status. `kfi_payment_events` enforces provider event idempotency. Existing KFI fixture and prediction ledgers are unchanged.

## API environment variables
Configure only in the backend hosting provider's encrypted environment settings:
- `DATABASE_URL`: Supabase PostgreSQL Session Pooler connection string if required by the host.
- `SUPABASE_URL`
- `SUPABASE_ANON_KEY`
- `ALLOWED_ORIGINS`: exact production frontend origin(s).
- `FLUTTERWAVE_SECRET_KEY`: TEST key first, LIVE key only after acceptance testing.
- `FLUTTERWAVE_SECRET_HASH`: random webhook secret hash configured identically in Flutterwave dashboard.
- `FLUTTERWAVE_BASE_URL=https://api.flutterwave.com/v3`
- `WEB_BASE_URL`: deployed KFI web origin.
- `KFI_PLAN_PRICES_KES_JSON`: server-controlled approved prices, e.g. `{"starter":400,"professional":900,"vip":1900}`. Those numbers are examples, not approved KFI prices.

Never commit live credentials. Never prefix secret keys with `NEXT_PUBLIC_`.

## Test and launch gates
- Create and approve the Kenya merchant account.
- Obtain test keys and confirm the business category is accepted.
- Confirm KES checkout shows both card and M-Pesa.
- Test successful, failed, cancelled, duplicate and delayed webhook delivery.
- Verify amount/currency/reference mismatch is rejected.
- Confirm M-Pesa callback and card verification.
- Confirm settlement bank account, settlement currency, fee schedule, payout timing and refund process in writing.
- Configure live keys only after sandbox tests and merchant approval.
- Reconcile at least one live low-value transaction before public launch.
