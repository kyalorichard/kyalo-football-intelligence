-- Durable, resumable OpenFootball historical recovery campaigns.
CREATE TABLE IF NOT EXISTS kfi_historical_recovery_jobs (
 job_id UUID PRIMARY KEY, provider_id TEXT NOT NULL CHECK(provider_id='openfootball'),
 plan_hash CHAR(64) NOT NULL, selected_datasets JSONB NOT NULL CHECK(jsonb_typeof(selected_datasets)='array'),
 status TEXT NOT NULL DEFAULT 'queued' CHECK(status IN ('queued','running','completed','completed_with_gaps','failed')),
 total_datasets INTEGER NOT NULL CHECK(total_datasets>0), completed_datasets INTEGER NOT NULL DEFAULT 0 CHECK(completed_datasets>=0),
 failed_datasets INTEGER NOT NULL DEFAULT 0 CHECK(failed_datasets>=0), created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
 started_at TIMESTAMPTZ, finished_at TIMESTAMPTZ, updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
 CHECK(completed_datasets+failed_datasets<=total_datasets)
);
CREATE INDEX IF NOT EXISTS idx_kfi_recovery_jobs_status_created ON kfi_historical_recovery_jobs(status,created_at DESC);
CREATE TABLE IF NOT EXISTS kfi_historical_recovery_dataset_runs (
 job_id UUID NOT NULL REFERENCES kfi_historical_recovery_jobs(job_id) ON DELETE CASCADE,
 dataset_url TEXT NOT NULL, season TEXT NOT NULL, competition_code TEXT NOT NULL,
 status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','running','completed','missing','empty','failed')),
 attempts INTEGER NOT NULL DEFAULT 0 CHECK(attempts>=0), fixtures_imported INTEGER NOT NULL DEFAULT 0 CHECK(fixtures_imported>=0),
 error_type TEXT, error_message TEXT, started_at TIMESTAMPTZ, finished_at TIMESTAMPTZ,
 updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(), PRIMARY KEY(job_id,dataset_url)
);
CREATE INDEX IF NOT EXISTS idx_kfi_recovery_dataset_status ON kfi_historical_recovery_dataset_runs(job_id,status,season,competition_code);
