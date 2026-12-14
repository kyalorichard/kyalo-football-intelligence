-- Governed per-market serving pointers.
-- This records the selected artifact but does not itself route live inference.
CREATE TABLE IF NOT EXISTS kfi_model_serving_pointers (
    market TEXT PRIMARY KEY,
    artifact_id UUID NOT NULL REFERENCES kfi_model_artifacts(artifact_id),
    model_name TEXT NOT NULL,
    model_version TEXT NOT NULL,
    artifact_sha256 CHAR(64) NOT NULL,
    activated_by TEXT NOT NULL,
    activated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    reason TEXT NOT NULL,
    FOREIGN KEY (model_name, model_version, market)
        REFERENCES kfi_model_registry(model_name, model_version, market)
);

ALTER TABLE kfi_model_serving_audit
    DROP CONSTRAINT IF EXISTS kfi_model_serving_audit_action_check;
ALTER TABLE kfi_model_serving_audit
    ADD CONSTRAINT kfi_model_serving_audit_action_check
    CHECK (action IN ('staged','revoked','activation_blocked','activated','deactivated'));

CREATE INDEX IF NOT EXISTS idx_kfi_model_serving_pointer_artifact
    ON kfi_model_serving_pointers(artifact_id);

COMMENT ON TABLE kfi_model_serving_pointers IS
    'Governed desired serving artifact per market. This is a control-plane pointer only; inference adapters must explicitly consume it before traffic changes.';
