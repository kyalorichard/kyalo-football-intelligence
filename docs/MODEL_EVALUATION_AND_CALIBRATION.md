# KFI Model Evaluation and Calibration Readiness

## Purpose
The performance endpoint evaluates only immutable prediction-ledger records reconciled to completed fixture results. Unsettled fixtures and records with invalid probabilities are excluded from the relevant metric.

## Metrics
- 1X2 top-class accuracy.
- Normalized multiclass Brier score (sum of three squared class errors divided by three).
- Multiclass log loss.
- Five-bin reliability diagnostics based on maximum predicted class probability and whether that class was correct.
- Over 2.5 goals and BTTS accuracy, Brier score and binary log loss where both a settled label and a valid probability exist.

## Chronological holdout
Settled 1X2 records are ordered by forecast generation timestamp. The first 70% form the development history; the final 30% form a chronological holdout. The holdout is reported separately and is not used to fit a calibration transform. This is a simple temporal split, not a competition-stratified cross-validation protocol. Small samples should be interpreted cautiously.

## Model release governance

The production forecast version is `kfi-poisson-elo-dc-v2-venue`, using recency-weighted team goal rates, Elo adjustment and a Dixon–Coles low-score correction. It is a provisional research baseline, not a trained gradient-boosting model and not a calibrated probability service. A model change must receive a new version identifier; existing fixture/version ledger records are not overwritten by routine scheduler runs.

## Calibration policy
No Platt, isotonic or other probability transform is currently applied. The API explicitly reports `diagnostic_only`. A calibrator is not enabled merely because a sample threshold is reached: it must be trained only on earlier settled forecasts, versioned, and evaluated on later unseen forecasts. The current readiness threshold is 200 settled observations; this is a minimum engineering gate, not proof of statistical adequacy. Market-specific and competition-specific calibration should be independently validated before release.

## Interpretation
- Higher accuracy is not equivalent to better probability quality.
- Lower Brier score and log loss are better on the same evaluation population.
- Reliability bins can be sparse; empty bins are returned with null values.
- The 70/30 holdout is not a guarantee of future performance and may be unstable with limited settled data. It is a ledger-time diagnostic, not a substitute for a season-based, competition-stratified walk-forward evaluation.
- No performance metric is a promise of future outcomes.

## Walk-forward model research endpoint

The API exposes `GET /v1/backtest` for an on-demand expanding-window comparison of the existing model variants.

Optional query parameters:

- `evaluation`: `walk_forward` (paired 1X2 model comparison), `season_holdout` (strict earlier-season training), or `market_walk_forward` (market-specific goals and BTTS scoring).
- `competition`: partial competition-name filter.
- `max_test`: number of most recent completed fixtures to consider (25–150; default 100).
- `minimum_train`: minimum prior same-competition matches required per test fixture (10–200; default 30).

The endpoint requires a valid signed-in Supabase session and reads completed fixtures from the fixture catalogue, normalizes known score/date/competition aliases, and passes the historical rows to `walk_forward_model_comparison`. The model function enforces a strictly prior same-competition training set for each test fixture. Model variants are compared on the same available fixture intersection through `paired_model_comparison`.

The response includes model-level accuracy, Brier score, log loss, test period, paired deltas, catalogue counts and up to 20 example forecast rows. An unavailable response is returned when the catalogue lacks the required team/competition identifiers or sufficient prior history. It does not manufacture metrics for missing data.

This is a research endpoint, not a live prediction endpoint. It does not alter the prediction ledger, fit or apply a calibrator, or change production model selection. Paired deltas are descriptive; they are not statistical significance tests. Restrict access or add rate limiting before exposing repeated computational backtests to a broad public audience.


## Probability-distribution uncertainty

Each new forecast records normalized Shannon entropy for the 1X2 outcome distribution, the maximum outcome probability, and the gap between the two highest outcome probabilities. Entropy is normalized to the interval [0, 1] and grouped into descriptive low, moderate, and high distribution-dispersion bands. These are diagnostics of how concentrated the model probabilities are; they are **not** confidence intervals, calibrated confidence scores, or empirical probabilities that the forecast will be correct. The underlying model remains explicitly uncalibrated until independent market-level evidence supports a reviewed release.


The `market_walk_forward` mode evaluates Over 1.5, Over 2.5, Over 3.5 and BTTS Yes probabilities separately. It reports sample size, Brier score, log loss, threshold accuracy, mean predicted probability and observed event rate for each market. Each fixture is scored using only strictly prior completed matches from its competition. These are research diagnostics; they do not fit a calibration transform or automatically promote the live model.
