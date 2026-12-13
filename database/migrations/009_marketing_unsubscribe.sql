-- Secure one-click unsubscribe tokens for marketing email.
-- Apply after 008_marketing_delivery.sql.

CREATE TABLE IF NOT EXISTS kfi_marketing_unsubscribe_tokens (
    token_hash CHAR(64) PRIMARY KEY,
    user_id UUID NOT NULL,
    campaign_id UUID REFERENCES kfi_marketing_campaigns(id) ON DELETE SET NULL,
    expires_at TIMESTAMPTZ NOT NULL DEFAULT (NOW() + INTERVAL '365 days'),
    used_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_kfi_marketing_unsubscribe_user
    ON kfi_marketing_unsubscribe_tokens(user_id, created_at DESC);
