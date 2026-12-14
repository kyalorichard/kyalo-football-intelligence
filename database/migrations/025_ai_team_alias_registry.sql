-- Canonical alias registry for evidence-linked football news entities.
-- Aliases are operator-approved; no fuzzy or automatic entity promotion is performed.

CREATE TABLE IF NOT EXISTS kfi_ai_team_aliases (
    alias_key TEXT PRIMARY KEY,
    alias_name TEXT NOT NULL,
    canonical_team_name TEXT NOT NULL,
    team_identity_key TEXT NOT NULL,
    created_by TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT kfi_ai_team_aliases_alias_key_nonempty CHECK (length(trim(alias_key)) > 0),
    CONSTRAINT kfi_ai_team_aliases_identity_nonempty CHECK (length(trim(team_identity_key)) > 0)
);

CREATE INDEX IF NOT EXISTS idx_kfi_ai_team_aliases_identity
    ON kfi_ai_team_aliases(team_identity_key);

COMMENT ON TABLE kfi_ai_team_aliases IS
    'Operator-approved aliases that map extracted publisher team mentions to a canonical KFI team identity. Every change is audited.';
