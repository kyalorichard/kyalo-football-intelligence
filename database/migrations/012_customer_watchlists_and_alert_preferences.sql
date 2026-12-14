-- KFI customer watchlists and match/prediction alert preferences.
-- Apply after migrations 001-011. The API enforces per-user ownership.

CREATE TABLE IF NOT EXISTS kfi_user_watchlist (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL,
    entity_type TEXT NOT NULL CHECK (entity_type IN ('team','competition')),
    entity_key TEXT NOT NULL CHECK (length(entity_key) BETWEEN 1 AND 160),
    entity_label TEXT NOT NULL CHECK (length(entity_label) BETWEEN 1 AND 160),
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (user_id, entity_type, entity_key)
);
CREATE INDEX IF NOT EXISTS idx_kfi_user_watchlist_user
    ON kfi_user_watchlist(user_id, entity_type, created_at DESC);

CREATE TABLE IF NOT EXISTS kfi_user_alert_preferences (
    user_id UUID PRIMARY KEY,
    match_kickoff BOOLEAN NOT NULL DEFAULT TRUE,
    match_status BOOLEAN NOT NULL DEFAULT TRUE,
    prediction_updates BOOLEAN NOT NULL DEFAULT TRUE,
    settlement_updates BOOLEAN NOT NULL DEFAULT TRUE,
    in_app_enabled BOOLEAN NOT NULL DEFAULT TRUE,
    email_enabled BOOLEAN NOT NULL DEFAULT FALSE,
    quiet_hours_enabled BOOLEAN NOT NULL DEFAULT FALSE,
    quiet_hours_start TIME,
    quiet_hours_end TIME,
    timezone TEXT NOT NULL DEFAULT 'UTC',
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CHECK (
      (quiet_hours_enabled = FALSE)
      OR (quiet_hours_start IS NOT NULL AND quiet_hours_end IS NOT NULL)
    )
);

ALTER TABLE kfi_notifications DROP CONSTRAINT IF EXISTS kfi_notifications_notification_type_check;
ALTER TABLE kfi_notifications ADD CONSTRAINT kfi_notifications_notification_type_check
    CHECK (notification_type IN (
      'payment_confirmed', 'subscription_expiry', 'subscription_renewal',
      'support_reply', 'system', 'match_alert', 'kickoff_alert', 'prediction_alert',
      'settlement_update', 'settlement_correction'
    ));
