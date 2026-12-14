-- User-owned saved prediction history for the subscriber Prediction Centre.
-- Apply after migrations 001-014.

CREATE TABLE IF NOT EXISTS kfi_user_saved_predictions (
    user_id UUID NOT NULL,
    prediction_id TEXT NOT NULL,
    fixture_id TEXT NOT NULL,
    saved_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (user_id, prediction_id)
);
CREATE INDEX IF NOT EXISTS idx_kfi_user_saved_predictions_recent
    ON kfi_user_saved_predictions(user_id, saved_at DESC);
