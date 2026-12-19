-- Preserve structured historical dataset outcomes in resumable recovery jobs.
ALTER TABLE kfi_historical_recovery_dataset_runs
  DROP CONSTRAINT IF EXISTS kfi_historical_recovery_dataset_runs_status_check;
ALTER TABLE kfi_historical_recovery_dataset_runs
  ADD CONSTRAINT kfi_historical_recovery_dataset_runs_status_check
  CHECK (status IN ('pending','running','completed','missing','empty','failed','download_failed','parse_failed'));
