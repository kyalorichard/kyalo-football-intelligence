-- Durable alert queue for user quiet-hour deferral.
-- Apply after migration 013.

CREATE TABLE IF NOT EXISTS kfi_pending_alerts (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL,
    notification_type TEXT NOT NULL,
    title TEXT NOT NULL,
    message TEXT NOT NULL,
    href TEXT NOT NULL DEFAULT '/account',
    event_key TEXT NOT NULL UNIQUE,
    in_app_enabled BOOLEAN NOT NULL DEFAULT TRUE,
    email_enabled BOOLEAN NOT NULL DEFAULT FALSE,
    deliver_after TIMESTAMPTZ NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_kfi_pending_alerts_due
    ON kfi_pending_alerts(deliver_after, created_at);

CREATE TABLE IF NOT EXISTS kfi_user_kickoff_alert_state (
    user_id UUID NOT NULL,
    fixture_id TEXT NOT NULL,
    kickoff_at TIMESTAMPTZ NOT NULL,
    notified_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (user_id, fixture_id, kickoff_at)
);
