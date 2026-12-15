-- Explicit production-traffic approval state, separate from shadow pointer selection.
-- Existing pointers remain shadow-only after this migration.
ALTER TABLE kfi_model_serving_pointers
    ADD COLUMN IF NOT EXISTS traffic_enabled BOOLEAN NOT NULL DEFAULT FALSE,
    ADD COLUMN IF NOT EXISTS traffic_enabled_by TEXT,
    ADD COLUMN IF NOT EXISTS traffic_enabled_at TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS traffic_disabled_reason TEXT;

ALTER TABLE kfi_model_serving_pointers
    DROP CONSTRAINT IF EXISTS kfi_model_serving_traffic_metadata_check;
ALTER TABLE kfi_model_serving_pointers
    ADD CONSTRAINT kfi_model_serving_traffic_metadata_check
    CHECK (
        (traffic_enabled = FALSE)
        OR (traffic_enabled_by IS NOT NULL AND traffic_enabled_at IS NOT NULL)
    );

CREATE INDEX IF NOT EXISTS idx_kfi_model_serving_traffic_enabled
    ON kfi_model_serving_pointers(market, traffic_enabled);

COMMENT ON COLUMN kfi_model_serving_pointers.traffic_enabled IS
    'Explicit super-admin approval to route new forecasts through this model; defaults false and is independent of shadow pointer activation.';
