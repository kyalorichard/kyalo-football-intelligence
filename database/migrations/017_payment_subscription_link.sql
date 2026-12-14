-- Tie each paid subscription term to the payment order that funded it.
-- This allows a later provider reversal to revoke only the affected term.
ALTER TABLE kfi_subscriptions
    ADD COLUMN IF NOT EXISTS payment_order_id UUID
    REFERENCES kfi_payment_orders(id);

CREATE UNIQUE INDEX IF NOT EXISTS uq_kfi_subscriptions_payment_order
    ON kfi_subscriptions (payment_order_id)
    WHERE payment_order_id IS NOT NULL;
