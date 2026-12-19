-- Core KFI fixture and prediction stores required by the application runtime.
-- These tables use the same JSONB record contract as src/kfi/storage.py.
CREATE TABLE IF NOT EXISTS public.kfi_fixtures (
    record_key TEXT PRIMARY KEY,
    payload JSONB NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS public.kfi_prediction_ledger (
    record_key TEXT PRIMARY KEY,
    payload JSONB NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_kfi_fixtures_payload_fixture_id
    ON public.kfi_fixtures ((payload->>'fixture_id'));
CREATE INDEX IF NOT EXISTS idx_kfi_prediction_ledger_payload_prediction_id
    ON public.kfi_prediction_ledger ((payload->>'prediction_id'));
CREATE INDEX IF NOT EXISTS idx_kfi_prediction_ledger_payload_fixture_id
    ON public.kfi_prediction_ledger ((payload->>'fixture_id'));
