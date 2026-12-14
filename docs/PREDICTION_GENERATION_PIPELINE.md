# KFI automated prediction generation

## Overview

The daily fixture refresh now invokes `kfi.prediction_pipeline.run_prediction_cycle()` after fixture and optional team-history updates. The cycle first reconciles previously generated forecasts against completed results, then creates forecasts for eligible upcoming fixtures.

## Eligibility and leakage controls

- Only scheduled/not-started fixtures (`NS`, `TBD`, `SCHEDULED`, `TIMED`) are candidates.
- The default minimum is 30 completed matches from the same competition (`league_id`) before the target fixture.
- Training history is restricted to fixtures that occurred before the target kickoff. The existing `prior_fixture_mask` respects date-only and unknown-timezone kickoff precision; same-day date-only results are not treated as known earlier results.
- Date-only upcoming fixtures remain eligible throughout their calendar date. Exact verified kickoffs are compared with the current UTC timestamp.
- Fixtures with missing or invalid team/competition identifiers are skipped.
- Existing forecasts for the same fixture and model version are not overwritten. A deliberate model revision must use a new model version.

## Current model and available markets

Model version: `kfi-poisson-elo-dc-v1`.

Calibration status: `uncalibrated_research_baseline`. Each ledger record also carries the training-history count, latest training-data timestamp, model family and market-availability flags.

The goal model uses the existing time-decayed team goal rates, Elo ratings and Dixon-Coles low-score adjustment. The prediction ledger stores probabilities for:

- 1X2: home, draw and away.
- Goals: Over and Under 0.5, 1.5, 2.5, 3.5, 4.5 and 5.5.
- BTTS: Yes and No.
- Double Chance: Home or Draw, Away or Draw, Home or Away.
- Correct score: top scoreline candidates and the score probability matrix.

The score matrix and the derived 1X2, goal-total and BTTS probabilities are validated before persistence. Probabilities must be finite and bounded, the 1X2 vector and score matrix must each sum to one, and paired over/under probabilities must be complementary. A malformed model output is skipped and counted as invalid rather than written to the ledger.

Corners and cards are stored only when the underlying match-statistics data is sufficient for the existing count-distribution model. The current model requires at least 20 observed match totals for a count-market fit. Missing statistics remain null; the pipeline does not fabricate those markets.

## Ledger and reconciliation

Forecasts are stored in `kfi_prediction_ledger` (PostgreSQL when `DATABASE_URL` is configured; local CSV fallback otherwise). The prediction ID is a stable hash of fixture ID and model version, making scheduled reruns idempotent.

When a fixture is marked FT, AET or PEN and has a valid final score, reconciliation records actual 1X2, Over 2.5 and BTTS outcomes. Reconciliation is repeatable: already settled forecasts are not counted as newly settled on subsequent runs. Unfinished fixtures are never settled. Performance reporting is based on reconciled outcomes only.

## Operational behaviour

The daily scheduler logs the number of newly generated forecasts and counts skipped because a forecast already exists, historical coverage is insufficient, or fixture identifiers are invalid. Prediction-cycle errors are logged with a traceback and cause the scheduled workflow to fail visibly. Successfully persisted fixture updates remain in the database, so a prediction failure does not roll back the preceding ingestion transaction.

The current scheduler uses its existing daily cadence. To change the training minimum or fixture processing limit, expose explicit environment-backed configuration and test the change before deployment; current defaults are 30 historical matches and at most 500 upcoming fixtures per cycle.

## Model limitations and release status

The current goal model is explicitly provisional and uncalibrated. A minimum history threshold is a guardrail, not proof of predictive skill. Model quality must be assessed with chronological walk-forward evaluation, calibration diagnostics, competition-level sample sizes and settled out-of-sample results before marketing claims or confidence tiers are introduced.

Corners/cards and other data-dependent markets should remain unavailable when their source observations are missing or below threshold. Predictions are probabilities, not guarantees or betting instructions.

## Validation

The prediction pipeline has regression tests for:
- probability completeness and ledger fields;
- rejection of invalid, non-finite or internally inconsistent probabilities and score matrices;
- withholding forecasts when same-competition history is insufficient;
- idempotent handling of existing fixture/model forecasts;
- inclusion of date-only upcoming fixtures on the current calendar day;
- exclusion of same-day date-only results from prior history.
