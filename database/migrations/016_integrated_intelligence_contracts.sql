-- KFI integrated intelligence contracts (WP0).
-- Apply after database/migrations/015_user_saved_prediction_history.sql.
-- Append-only provenance and experiment evidence; model promotion is explicit.
CREATE TABLE IF NOT EXISTS kfi_data_provenance (
    provenance_id TEXT PRIMARY KEY,
    provider_id TEXT NOT NULL,
    source_id TEXT NOT NULL,
    raw_payload_hash CHAR(64) NOT NULL,
    hash_basis TEXT NOT NULL DEFAULT 'raw_provider_payload',
    retrieved_at TIMESTAMPTZ NOT NULL,
    published_at TIMESTAMPTZ,
    effective_at TIMESTAMPTZ,
    licence_ref TEXT,
    run_id TEXT,
    canonical_fixture_id TEXT NOT NULL,
    contract_version TEXT NOT NULL DEFAULT 'kfi-intelligence-contract-v1',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_kfi_data_provenance_fixture_time
    ON kfi_data_provenance(canonical_fixture_id, retrieved_at DESC);
CREATE INDEX IF NOT EXISTS idx_kfi_data_provenance_provider_time
    ON kfi_data_provenance(provider_id, retrieved_at DESC);

CREATE TABLE IF NOT EXISTS kfi_feature_snapshots (
    snapshot_hash CHAR(64) PRIMARY KEY,
    feature_set TEXT NOT NULL,
    feature_set_version TEXT NOT NULL,
    entity_type TEXT NOT NULL,
    entity_id TEXT NOT NULL,
    as_of TIMESTAMPTZ NOT NULL,
    kickoff_at TIMESTAMPTZ NOT NULL,
    feature_values JSONB NOT NULL,
    source_refs JSONB NOT NULL DEFAULT '[]'::jsonb,
    computed_at TIMESTAMPTZ NOT NULL,
    contract_version TEXT NOT NULL DEFAULT 'kfi-intelligence-contract-v1',
    CHECK (as_of <= kickoff_at)
);
CREATE INDEX IF NOT EXISTS idx_kfi_feature_snapshots_entity_time
    ON kfi_feature_snapshots(entity_type, entity_id, as_of DESC);
CREATE INDEX IF NOT EXISTS idx_kfi_feature_snapshots_feature_version
    ON kfi_feature_snapshots(feature_set, feature_set_version);

CREATE TABLE IF NOT EXISTS kfi_model_experiments (
    experiment_id TEXT PRIMARY KEY,
    market TEXT NOT NULL,
    model_name TEXT NOT NULL,
    model_version TEXT NOT NULL,
    train_start TIMESTAMPTZ NOT NULL,
    train_end TIMESTAMPTZ NOT NULL,
    holdout_start TIMESTAMPTZ NOT NULL,
    holdout_end TIMESTAMPTZ NOT NULL,
    train_n INTEGER NOT NULL CHECK (train_n > 0),
    holdout_n INTEGER NOT NULL CHECK (holdout_n > 0),
    metrics JSONB NOT NULL DEFAULT '{}'::jsonb,
    data_snapshot_hash CHAR(64) NOT NULL,
    feature_snapshot_hash CHAR(64) NOT NULL,
    artifact_ref TEXT,
    status TEXT NOT NULL DEFAULT 'completed'
        CHECK (status IN ('created','running','completed','failed','rejected')),
    promotion_eligible BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CHECK (train_start <= train_end AND train_end < holdout_start AND holdout_start <= holdout_end)
);
CREATE INDEX IF NOT EXISTS idx_kfi_model_experiments_market_time
    ON kfi_model_experiments(market, created_at DESC);

CREATE TABLE IF NOT EXISTS kfi_model_registry (
    model_name TEXT NOT NULL,
    model_version TEXT NOT NULL,
    market TEXT NOT NULL,
    state TEXT NOT NULL DEFAULT 'candidate'
        CHECK (state IN ('candidate','approved','production','retired')),
    experiment_id TEXT REFERENCES kfi_model_experiments(experiment_id),
    calibration_status TEXT NOT NULL DEFAULT 'not_evaluated',
    approval_actor TEXT,
    approval_at TIMESTAMPTZ,
    rollback_target TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (model_name, model_version, market),
    CHECK (state NOT IN ('approved','production') OR
           (approval_actor IS NOT NULL AND approval_at IS NOT NULL)),
    CHECK (state <> 'production' OR calibration_status IN ('passed','waived_with_audit'))
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_kfi_model_registry_one_production_per_market
    ON kfi_model_registry(market) WHERE state = 'production';

CREATE TABLE IF NOT EXISTS kfi_model_registry_audit (
    audit_id BIGSERIAL PRIMARY KEY,
    model_name TEXT NOT NULL,
    model_version TEXT NOT NULL,
    market TEXT NOT NULL,
    prior_state TEXT,
    new_state TEXT NOT NULL,
    actor TEXT NOT NULL,
    reason TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_kfi_model_registry_audit_model_time
    ON kfi_model_registry_audit(model_name, model_version, market, created_at DESC);
