# KFI Customer Account Workspace

## Scope

The member account page at `/account` now provides an authenticated customer support workspace.

- Uses the active Supabase browser session and bearer access token.
- Redirects signed-out visitors to `/login`.
- Creates support tickets through `POST /v1/support/tickets`.
- Lists only the signed-in customer's tickets through `GET /v1/support/tickets`.
- Opens a ticket conversation through `GET /v1/support/tickets/{ticket_id}`.
- Sends customer replies through `POST /v1/support/tickets/{ticket_id}/messages`.
- Hides reply controls for closed tickets.
- Includes a link to membership plans and secure checkout.

## Security

Ticket ownership is enforced by the API using the authenticated Supabase user ID. The browser does not supply or select a customer ID. Ticket messages are loaded only through the customer-owned endpoint. Do not expose admin ticket endpoints to this page.

## Prerequisites and limitations

- Apply database migrations 001 through 004 before enabling the support workflow in an environment. Migration 004 creates the support ticket and message tables.
- Configure `NEXT_PUBLIC_KFI_API_URL`, `NEXT_PUBLIC_SUPABASE_URL`, and `NEXT_PUBLIC_SUPABASE_ANON_KEY`.
- The account workspace does not yet show subscription or payment history. It links to the membership plans page; the next account milestone should add a customer-scoped account summary and payment history API.
- Email notifications, attachments, ticket SLA tracking, and customer profile editing are not included.
- No payment processing or subscription state is changed by this page.


## Billing history extension

The account API `GET /v1/account` now returns:
- The customer's latest subscription record (or a free/inactive default).
- Up to 20 subscription records for that authenticated user.
- Up to 50 payment orders for that authenticated user, including transaction reference, plan, amount in minor units, currency, provider, payment method, status, creation time and paid time.

The account page displays current membership status and expiry, payment history, transaction references, provider/method, original currency amounts, payment status, paid date, and subscription history. Paid transactions can be printed as a receipt using the browser print dialog.

## Data and receipt limitations

- Amounts are stored in minor units by the payment schema and formatted using the transaction's own currency. Currencies are not converted or aggregated.
- A printable receipt is a customer-facing print view of the stored transaction record, not a tax invoice or provider-issued receipt.
- Only orders marked paid by the verified provider webhook are labelled paid. A pending or failed order is not represented as settled.
- The API filters all billing queries by the authenticated Supabase user ID; a customer cannot pass another user's ID to retrieve records.
- The account billing page requires migrations 001 and 002 for subscriptions and payment orders. Support ticket functions additionally require migration 004.
- No refund, cancellation, recurring renewal, card storage, or payment-method editing has been added.


## Customer notification centre

Migration `005_customer_notifications.sql` adds durable, customer-scoped in-app notifications. Apply it after migrations 001-004.

### Included events and customer actions

- A payment confirmation notification is created only after the Pesapal IPN handler has queried Pesapal and validated the paid transaction.
- A support-reply notification is created when an administrator sends a reply to a customer's ticket.
- Customers can list their latest 50 notifications, see the unread count, mark an individual notification as read, or mark all notifications as read.
- Notification queries and updates are scoped to the authenticated Supabase user ID. The browser cannot request or update another customer's notifications.
- Event keys make payment confirmation notification creation idempotent when a provider webhook is retried.

### Boundaries

- Notifications are currently in-app only. Email, SMS, push and WhatsApp delivery are not configured.
- Subscription expiry and renewal notification types are reserved in the schema, but automated reminder scheduling and delivery are not implemented. A scheduled job and reminder policy must be added before these are advertised as active.
- This is not a real-time push service; the account page loads notifications when opened.
- The account notification centre requires migration 005 in addition to the existing account and support migrations.
