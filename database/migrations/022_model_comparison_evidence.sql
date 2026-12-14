-- Persist immutable, reproducible champion/challenger comparison evidence.
CREATE TABLE IF NOT EXISTS kfi_model_comparisons (
    comparison_id UUID PRIMARY KEY,
    market TEXT NOT NULL,
    champion_experiment_id TEXT NOT NULL REFERENCES kfi_model_experiments(experiment_id),
    challenger_experiment_id TEXT NOT NULL REFERENCES kfi_model_experiments(experiment_id),
    evaluation_cohort_hash CHAR(64) NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('evidence_passed','evidence_not_passed','incomparable_evaluation_cohort')),
    evidence JSONB NOT NULL,
    created_by TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CHECK (champion_experiment_id <> challenger_experiment_id)
);
CREATE INDEX IF NOT EXISTS idx_kfi_model_comparisons_market_created
    ON kfi_model_comparisons(market, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_kfi_model_comparisons_experiments
    ON kfi_model_comparisons(champion_experiment_id, challenger_experiment_id);
