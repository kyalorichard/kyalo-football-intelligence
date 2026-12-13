-- Pesapal hosted checkout orders. Amounts are stored in minor units (KES cents).
CREATE TABLE IF NOT EXISTS kfi_payment_orders (
    id UUID PRIMARY KEY,
    user_id UUID NOT NULL,
    provider TEXT NOT NULL CHECK (provider IN ('flutterwave', 'pesapal', 'intasend')),
    tx_ref TEXT NOT NULL UNIQUE,
    plan TEXT NOT NULL CHECK (plan IN ('starter', 'professional', 'vip', 'enterprise')),
    amount_minor BIGINT NOT NULL CHECK (amount_minor > 0),
    currency CHAR(3) NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending', 'paid', 'failed', 'cancelled', 'expired', 'refunded', 'reversed')),
    checkout_url TEXT,
    provider_order_tracking_id TEXT,
    provider_transaction_id TEXT,
    payment_method TEXT CHECK (payment_method IN ('card', 'mpesa', 'unknown')),
    paid_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_kfi_payment_orders_user_created
    ON kfi_payment_orders (user_id, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_kfi_payment_orders_status_created
    ON kfi_payment_orders (status, created_at DESC);

CREATE UNIQUE INDEX IF NOT EXISTS uq_kfi_payment_orders_provider_transaction
    ON kfi_payment_orders (provider, provider_transaction_id)
    WHERE provider_transaction_id IS NOT NULL;

CREATE UNIQUE INDEX IF NOT EXISTS uq_kfi_payment_orders_provider_tracking
    ON kfi_payment_orders (provider, provider_order_tracking_id)
    WHERE provider_order_tracking_id IS NOT NULL;
