-- Immutable, integrity-checked ONNX artifact intake for governed KFI models.
-- Artifacts are staged only; this migration does not change forecast serving.
CREATE TABLE IF NOT EXISTS kfi_model_artifacts (
    artifact_id UUID PRIMARY KEY,
    model_name TEXT NOT NULL,
    model_version TEXT NOT NULL,
    market TEXT NOT NULL,
    experiment_id TEXT NOT NULL REFERENCES kfi_model_experiments(experiment_id),
    artifact_format TEXT NOT NULL CHECK (artifact_format = 'onnx'),
    artifact_sha256 CHAR(64) NOT NULL,
    artifact_size_bytes BIGINT NOT NULL CHECK (artifact_size_bytes > 0 AND artifact_size_bytes <= 20971520),
    artifact_bytes BYTEA NOT NULL,
    input_schema JSONB NOT NULL DEFAULT '{}'::jsonb,
    output_schema JSONB NOT NULL DEFAULT '{}'::jsonb,
    validation_status TEXT NOT NULL CHECK (validation_status IN ('validated','revoked')),
    validation_report JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_by TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (model_name, model_version, market, artifact_sha256),
    FOREIGN KEY (model_name, model_version, market)
        REFERENCES kfi_model_registry(model_name, model_version, market),
    CHECK (octet_length(artifact_bytes) = artifact_size_bytes)
);
CREATE INDEX IF NOT EXISTS idx_kfi_model_artifacts_registry
    ON kfi_model_artifacts(market, model_name, model_version, created_at DESC);

CREATE TABLE IF NOT EXISTS kfi_model_serving_audit (
    serving_audit_id BIGSERIAL PRIMARY KEY,
    market TEXT NOT NULL,
    prior_artifact_id UUID REFERENCES kfi_model_artifacts(artifact_id),
    next_artifact_id UUID REFERENCES kfi_model_artifacts(artifact_id),
    action TEXT NOT NULL CHECK (action IN ('staged','revoked','activation_blocked')),
    actor TEXT NOT NULL,
    reason TEXT NOT NULL,
    details JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_kfi_model_serving_audit_market_time
    ON kfi_model_serving_audit(market, created_at DESC);

-- Model binaries and their validated manifests are immutable after staging.
CREATE OR REPLACE FUNCTION kfi_reject_model_artifact_mutation()
RETURNS TRIGGER AS $$
BEGIN
    RAISE EXCEPTION 'KFI model artifacts are immutable; stage a new artifact version instead.';
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_kfi_model_artifacts_immutable ON kfi_model_artifacts;
CREATE TRIGGER trg_kfi_model_artifacts_immutable
    BEFORE UPDATE OR DELETE ON kfi_model_artifacts
    FOR EACH ROW EXECUTE FUNCTION kfi_reject_model_artifact_mutation();
