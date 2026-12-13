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
