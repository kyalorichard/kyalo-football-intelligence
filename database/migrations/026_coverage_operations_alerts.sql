-- Durable state for provider and historical catalogue operations alerts.
-- Apply after migrations 001-025 in the intended local/staging database.

CREATE TABLE IF NOT EXISTS kfi_coverage_alert_state (
    alert_key TEXT PRIMARY KEY,
    fingerprint TEXT NOT NULL,
    episode_id UUID NOT NULL DEFAULT gen_random_uuid(),
    severity TEXT NOT NULL CHECK (severity IN ('critical', 'warning')),
    title TEXT NOT NULL CHECK (length(title) BETWEEN 1 AND 160),
    message TEXT NOT NULL CHECK (length(message) BETWEEN 1 AND 1000),
    href TEXT NOT NULL DEFAULT '/coverage',
    first_seen_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    last_seen_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    last_notified_at TIMESTAMPTZ,
    resolved_at TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS idx_kfi_coverage_alert_state_active
    ON kfi_coverage_alert_state(resolved_at, severity, last_seen_at DESC);
