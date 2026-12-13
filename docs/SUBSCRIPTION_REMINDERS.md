# KFI subscription expiry reminders

The daily reminder worker creates durable in-app notifications for active subscriptions whose UTC expiry date is 7, 3 or 1 calendar day away.

## Deployment

1. Apply database migrations 001 through 005 in order.
2. Configure `DATABASE_URL` as a secret in the managed job environment.
3. Run once daily in UTC:

   ```bash
   PYTHONPATH=api python api/scripts/subscription_reminders.py
   ```

4. Monitor the job exit code and the reported number of newly created notifications.

The worker is safe to retry: each reminder has a unique event key containing the subscription ID, billing-period end timestamp and lead time. A renewed billing period therefore receives its own reminders.

## Scope and safeguards

- Only subscriptions with status `active` and a non-null `current_period_end` are considered.
- Expiry dates are evaluated in UTC; reminders are generated at 7, 3 and 1 calendar days before expiry.
- Notifications are in-app only and appear when the customer opens the account page.
- This worker does not send email, SMS, push or WhatsApp messages.
- It does not renew subscriptions, charge customers, or change subscription status.
- The worker requires migration 005. Payments should remain disabled until the separate payment-provider staging checks are completed.
