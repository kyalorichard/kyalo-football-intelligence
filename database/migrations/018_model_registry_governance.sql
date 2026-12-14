-- KFI model registry governance hardening.
-- Requires 016_integrated_intelligence_contracts.sql.
-- The API writes state changes and audit records in one database transaction.
ALTER TABLE kfi_model_registry
    DROP CONSTRAINT IF EXISTS kfi_model_registry_state_check;
ALTER TABLE kfi_model_registry
    ADD CONSTRAINT kfi_model_registry_state_check
    CHECK (state IN ('candidate','approved','production','retired','rejected'));

CREATE INDEX IF NOT EXISTS idx_kfi_model_registry_market_state_updated
    ON kfi_model_registry(market, state, updated_at DESC);

CREATE INDEX IF NOT EXISTS idx_kfi_model_registry_audit_market_time
    ON kfi_model_registry_audit(market, created_at DESC);

-- Preserve the one-production-version-per-market invariant.
CREATE UNIQUE INDEX IF NOT EXISTS idx_kfi_model_registry_one_production_per_market
    ON kfi_model_registry(market) WHERE state = 'production';
