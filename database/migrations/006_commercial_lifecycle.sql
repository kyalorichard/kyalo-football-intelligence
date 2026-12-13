-- KFI Phase 2 commercial lifecycle: customer requests, email outbox and reconciliation.
-- Apply after migrations 001-005.

CREATE TABLE IF NOT EXISTS kfi_subscription_cancellation_requests (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL,
    subscription_id UUID NOT NULL REFERENCES kfi_subscriptions(id),
    reason TEXT NOT NULL CHECK (length(reason) BETWEEN 1 AND 2000),
    status TEXT NOT NULL DEFAULT 'requested'
        CHECK (status IN ('requested','approved','rejected','completed')),
    reviewed_by UUID,
    reviewed_at TIMESTAMPTZ,
    review_note TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_kfi_pending_cancellation_per_subscription
    ON kfi_subscription_cancellation_requests(subscription_id)
    WHERE status IN ('requested','approved');
CREATE INDEX IF NOT EXISTS idx_kfi_cancellation_queue
    ON kfi_subscription_cancellation_requests(status, created_at DESC);

CREATE TABLE IF NOT EXISTS kfi_refund_requests (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL,
    payment_order_id UUID NOT NULL REFERENCES kfi_payment_orders(id),
    reason TEXT NOT NULL CHECK (length(reason) BETWEEN 1 AND 2000),
    status TEXT NOT NULL DEFAULT 'requested'
        CHECK (status IN ('requested','approved_pending_provider','rejected','completed')),
    reviewed_by UUID,
    reviewed_at TIMESTAMPTZ,
    review_note TEXT,
    provider_refund_reference TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE(payment_order_id)
);
CREATE INDEX IF NOT EXISTS idx_kfi_refund_queue
    ON kfi_refund_requests(status, created_at DESC);

CREATE TABLE IF NOT EXISTS kfi_email_outbox (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL,
    recipient_email TEXT,
    template_key TEXT NOT NULL,
    subject TEXT NOT NULL,
    payload JSONB NOT NULL DEFAULT '{}'::jsonb,
    event_key TEXT NOT NULL UNIQUE,
    status TEXT NOT NULL DEFAULT 'queued'
        CHECK (status IN ('queued','sending','sent','failed')),
    attempts INTEGER NOT NULL DEFAULT 0,
    next_attempt_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    last_error TEXT,
    sent_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_kfi_email_outbox_queue
    ON kfi_email_outbox(status, next_attempt_at, created_at);

CREATE TABLE IF NOT EXISTS kfi_payment_reconciliations (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    payment_order_id UUID NOT NULL REFERENCES kfi_payment_orders(id),
    provider_statement_reference TEXT,
    statement_amount_minor BIGINT NOT NULL CHECK (statement_amount_minor >= 0),
    statement_currency CHAR(3) NOT NULL,
    result TEXT NOT NULL CHECK (result IN ('matched','amount_mismatch','currency_mismatch','order_not_paid')),
    notes TEXT,
    reconciled_by UUID NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_kfi_reconciliation_order
    ON kfi_payment_reconciliations(payment_order_id, created_at DESC);

CREATE TABLE IF NOT EXISTS kfi_ad_events (
    id BIGSERIAL PRIMARY KEY,
    campaign_id UUID NOT NULL REFERENCES kfi_ad_campaigns(id) ON DELETE CASCADE,
    event_type TEXT NOT NULL CHECK (event_type IN ('impression','click')),
    event_key TEXT NOT NULL UNIQUE,
    user_id UUID,
    placement TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_kfi_ad_events_campaign_date
    ON kfi_ad_events(campaign_id, created_at DESC);
