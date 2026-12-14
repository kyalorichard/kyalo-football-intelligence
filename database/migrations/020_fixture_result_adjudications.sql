-- Append-only, auditable operator decisions for conflicting football results.
-- The provider fixture payload is deliberately not modified by an adjudication.
CREATE TABLE IF NOT EXISTS kfi_fixture_adjudications (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    fixture_id TEXT NOT NULL,
    result_status TEXT NOT NULL CHECK (result_status IN ('FT','AET','PEN')),
    home_goals INTEGER NOT NULL CHECK (home_goals BETWEEN 0 AND 30),
    away_goals INTEGER NOT NULL CHECK (away_goals BETWEEN 0 AND 30),
    rationale TEXT NOT NULL CHECK (length(btrim(rationale)) BETWEEN 1 AND 2000),
    evidence_snapshot JSONB NOT NULL DEFAULT '[]'::jsonb,
    is_current BOOLEAN NOT NULL DEFAULT TRUE,
    created_by UUID NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    withdrawn_at TIMESTAMPTZ,
    withdrawn_reason TEXT,
    CHECK (
      (is_current = TRUE AND withdrawn_at IS NULL AND withdrawn_reason IS NULL)
      OR
      (is_current = FALSE AND withdrawn_at IS NOT NULL
       AND withdrawn_reason IS NOT NULL AND length(btrim(withdrawn_reason)) BETWEEN 1 AND 2000)
    )
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_kfi_fixture_adjudications_current
    ON kfi_fixture_adjudications (fixture_id) WHERE is_current = TRUE;
CREATE INDEX IF NOT EXISTS idx_kfi_fixture_adjudications_fixture_created
    ON kfi_fixture_adjudications (fixture_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_kfi_fixture_adjudications_created
    ON kfi_fixture_adjudications (created_at DESC);
