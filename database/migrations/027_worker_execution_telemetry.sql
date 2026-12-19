-- Durable execution history for scheduled KFI jobs and operational workers.
-- Apply after migrations 001-026 in the intended local/staging database.

CREATE TABLE IF NOT EXISTS kfi_operation_runs (
    id BIGSERIAL PRIMARY KEY,
    service TEXT NOT NULL,
    operation TEXT NOT NULL,
    status TEXT NOT NULL CONSTRAINT kfi_operation_runs_status_check CHECK (status IN ('success', 'failed')),
    started_at TIMESTAMPTZ NOT NULL,
    finished_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    duration_ms BIGINT NOT NULL DEFAULT 0 CONSTRAINT kfi_operation_runs_duration_nonnegative CHECK (duration_ms >= 0),
    records_processed BIGINT CONSTRAINT kfi_operation_runs_records_nonnegative CHECK (records_processed IS NULL OR records_processed >= 0),
    details JSONB NOT NULL DEFAULT '{}'::jsonb,
    error_summary TEXT
);

CREATE INDEX IF NOT EXISTS idx_kfi_operation_runs_operation_started
    ON kfi_operation_runs(operation, started_at DESC);

CREATE INDEX IF NOT EXISTS idx_kfi_operation_runs_status_started
    ON kfi_operation_runs(status, started_at DESC);

COMMENT ON TABLE kfi_operation_runs IS
    'Execution metadata for scheduled KFI workers; do not store credentials, tokens, raw provider payloads or personal data in details/error_summary.';

-- The worker can create this table before the numbered migration is applied.
-- Add the same constraints when that idempotent bootstrap table already exists.
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conrelid = 'public.kfi_operation_runs'::regclass
          AND conname = 'kfi_operation_runs_status_check'
    ) THEN
        ALTER TABLE kfi_operation_runs
            ADD CONSTRAINT kfi_operation_runs_status_check
            CHECK (status IN ('success', 'failed'));
    END IF;
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conrelid = 'public.kfi_operation_runs'::regclass
          AND conname = 'kfi_operation_runs_duration_nonnegative'
    ) THEN
        ALTER TABLE kfi_operation_runs
            ADD CONSTRAINT kfi_operation_runs_duration_nonnegative
            CHECK (duration_ms >= 0) NOT VALID;
    END IF;
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conrelid = 'public.kfi_operation_runs'::regclass
          AND conname = 'kfi_operation_runs_records_nonnegative'
    ) THEN
        ALTER TABLE kfi_operation_runs
            ADD CONSTRAINT kfi_operation_runs_records_nonnegative
            CHECK (records_processed IS NULL OR records_processed >= 0) NOT VALID;
    END IF;
END $$;
