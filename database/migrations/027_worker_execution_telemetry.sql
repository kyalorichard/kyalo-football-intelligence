-- Durable execution history for scheduled KFI jobs and operational workers.
-- Apply after migrations 001-026 in the intended local/staging database.

CREATE TABLE IF NOT EXISTS kfi_operation_runs (
    id BIGSERIAL PRIMARY KEY,
    service TEXT NOT NULL,
    operation TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('success', 'failed')),
    started_at TIMESTAMPTZ NOT NULL,
    finished_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    duration_ms BIGINT NOT NULL DEFAULT 0 CHECK (duration_ms >= 0),
    records_processed BIGINT CHECK (records_processed IS NULL OR records_processed >= 0),
    details JSONB NOT NULL DEFAULT '{}'::jsonb,
    error_summary TEXT
);

CREATE INDEX IF NOT EXISTS idx_kfi_operation_runs_operation_started
    ON kfi_operation_runs(operation, started_at DESC);

CREATE INDEX IF NOT EXISTS idx_kfi_operation_runs_status_started
    ON kfi_operation_runs(status, started_at DESC);

COMMENT ON TABLE kfi_operation_runs IS
    'Execution metadata for scheduled KFI workers; do not store credentials, tokens, raw provider payloads or personal data in details/error_summary.';
