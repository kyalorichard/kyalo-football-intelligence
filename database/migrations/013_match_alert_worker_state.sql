-- Durable deduplication state for scheduled customer match/prediction alerts.
-- Apply after 012_customer_watchlists_and_alert_preferences.sql.

CREATE TABLE IF NOT EXISTS kfi_fixture_alert_state (
    fixture_id TEXT PRIMARY KEY,
    last_status TEXT NOT NULL,
    last_score TEXT,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS kfi_user_prediction_alert_state (
    user_id UUID NOT NULL,
    fixture_id TEXT NOT NULL,
    prediction_id TEXT NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (user_id, fixture_id)
);
