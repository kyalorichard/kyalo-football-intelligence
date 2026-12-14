-- Secure one-click unsubscribe tokens and conservative channel defaults.
-- Apply after 008_marketing_delivery.sql.

ALTER TABLE kfi_marketing_preferences
    ALTER COLUMN in_app_marketing_opt_in SET DEFAULT FALSE;
UPDATE kfi_marketing_preferences
SET in_app_marketing_opt_in=FALSE
WHERE consent_source IS NULL;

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

CREATE TABLE IF NOT EXISTS kfi_marketing_consent_events (
    id BIGSERIAL PRIMARY KEY,
    user_id UUID NOT NULL,
    channel TEXT NOT NULL CHECK (channel IN ('email','push','in_app')),
    opted_in BOOLEAN NOT NULL,
    source TEXT NOT NULL,
    recorded_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_kfi_marketing_consent_user_date
    ON kfi_marketing_consent_events(user_id, recorded_at DESC);
