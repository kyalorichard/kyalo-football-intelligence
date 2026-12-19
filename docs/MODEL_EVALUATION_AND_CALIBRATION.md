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

- `evaluation`: `walk_forward` (paired deterministic 1X2 model comparison), `season_holdout` (strict earlier-season deterministic training), `market_walk_forward` (market-specific goal/BTTS probability scoring), `market_expanding` (expanding-window HistGradientBoosting research folds), or `market_season_holdout` (one independent holdout per later season using earlier seasons only).
- `competition`: partial competition-name filter.
- `max_test`: number of most recent completed fixtures to consider (25–150; default 100).
- `minimum_train`: minimum prior same-competition matches required per test fixture (10–200; default 30).

The endpoint requires a valid signed-in Supabase session and reads completed fixtures from the fixture catalogue, normalizes known score/date/competition aliases, and passes the historical rows to `walk_forward_model_comparison`. The model function enforces a strictly prior same-competition training set for each test fixture. Model variants are compared on the same available fixture intersection through `paired_model_comparison`.

The response includes model-level accuracy, Brier score, log loss, test period, paired deltas, catalogue counts and up to 20 example forecast rows. An unavailable response is returned when the catalogue lacks the required team/competition identifiers or sufficient prior history. It does not manufacture metrics for missing data.

This is a research endpoint, not a live prediction endpoint. It does not alter the prediction ledger, fit or apply a calibrator, or change production model selection. Paired deltas are descriptive; they are not statistical significance tests. Restrict access or add rate limiting before exposing repeated computational backtests to a broad public audience.


## Probability-distribution uncertainty

Each new forecast records normalized Shannon entropy for the 1X2 outcome distribution, the maximum outcome probability, and the gap between the two highest outcome probabilities. Entropy is normalized to the interval [0, 1] and grouped into descriptive low, moderate, and high distribution-dispersion bands. These are diagnostics of how concentrated the model probabilities are; they are **not** confidence intervals, calibrated confidence scores, or empirical probabilities that the forecast will be correct. The underlying model remains explicitly uncalibrated until independent market-level evidence supports a reviewed release.


The `market_walk_forward` mode evaluates Over 1.5, Over 2.5, Over 3.5 and BTTS Yes probabilities separately. It reports sample size, Brier score, log loss, threshold accuracy, mean predicted probability and observed event rate for each market. Each fixture is scored using only strictly prior completed matches from its competition. These are research diagnostics; they do not fit a calibration transform or automatically promote the live model.

The `market_specialist_walk_forward` mode extends the chronological specialist evaluation to 1X2, goal totals, BTTS, Double Chance, Correct Score and event-count markets (total corners, yellow cards and red cards) when complete event statistics are available. Probability markets report Brier score, log loss, accuracy, reliability ECE and Wilson accuracy intervals. Count markets report MAE, RMSE, and distribution log loss, with the fitted count-distribution family. Count-market metrics are not probability-calibration metrics; they must not be compared directly with Brier/ECE or used as evidence of calibrated event probabilities. Event-stat observations are drawn only from strictly prior same-competition fixtures, and each market/competition cohort has its own minimum evaluation sample gate. All results remain research-only and do not change production predictions.


## Advanced market-model research folds

The API also exposes two research-only modes using the experimental HistGradientBoosting market evaluator:

- `market_expanding`: chronological expanding-window folds. Training rows must precede the holdout boundary; all fixtures sharing a kickoff timestamp are kept together. The API bounds the run to at most three folds per request.
- `market_season_holdout`: evaluates each later season independently using only earlier labelled seasons. A usable `season` field is mandatory; if it is absent, the endpoint returns an unavailable status rather than inferring season labels.

Each fold reports market-level 1X2, Over 2.5 goals and BTTS Yes metrics where class diversity permits: sample counts, accuracy, Brier score, log loss and descriptive probability bins. Markets with insufficient class diversity are explicitly marked unavailable for that fold. Every response sets `promotion_eligible=false`; these experiments do not update the production prediction engine, calibrators or prediction ledger.

The modes are selected through `GET /v1/backtest?evaluation=market_expanding` and `GET /v1/backtest?evaluation=market_season_holdout`. Both remain behind the existing `research_backtesting` access requirement. They are not a substitute for market-specific calibration on a separate chronological calibration sample and a later untouched test sample.


## Three-window market calibration research

The Performance Workbench also exposes `market_calibrated_holdout`. This protocol creates three disjoint chronological partitions at complete kickoff-date boundaries:

1. **Training:** fit the experimental market classifier using the earliest eligible observations.
2. **Calibration:** generate out-of-training predictions for a later, separate window and fit a sigmoid (Platt) transform. Binary markets use one sigmoid; 1X2 uses one-vs-rest sigmoid transforms followed by probability renormalization.
3. **Final test:** evaluate raw and calibrated probabilities on the latest untouched window. No final-test labels or probabilities are used to fit either the classifier or calibrator.

The response reports Brier score, log loss, expected calibration error (ECE), reliability bins and sample counts for raw and calibrated test probabilities. ECE is the sample-weighted absolute gap between mean predicted confidence and observed frequency across five equal-width bins. For 1X2, confidence is the top-class probability and the observed event is whether the top class was correct; for binary markets, confidence is the positive-class probability and the observed event is the positive outcome.

The evaluator fails closed when a window is too small, chronological boundaries overlap, required classes are absent, dependencies are missing, or calibration fitting fails. Minimum row counts are engineering safeguards, not guarantees of statistical power. A lower test Brier/log loss/ECE after calibration is descriptive evidence only; it does not prove generalization or justify release. All results remain `research_only`, and `promotion_eligible` is always false. Production forecasts, ledger records and model selection are unchanged.


## Champion/challenger and model-state governance contracts

The shared `kfi.intelligence_contracts` module provides storage-agnostic governance checks. `assess_challenger` requires both versions to use the same evaluation identifier, final evaluation date and test sample size. It reports Brier improvement, log-loss regression and explicit sample/metric gates. `validate_model_transition` constrains lifecycle transitions: candidate to approved/rejected/retired, approved to production/retired, and production to retired. Approval requires a named actor, timestamp and passed champion/challenger evidence. Production additionally requires an explicitly passed calibration gate or an audited waiver. These functions validate proposed decisions only; they do not write registry records, modify production routing, or grant promotion eligibility. A persistence layer must store the transition and its audit event atomically before any operational state change.

## Persistent model registry and administrator governance

Migration `021_model_registry_governance.sql` hardens the registry created by migration 016. It adds the `rejected` terminal state and market/state indexes while preserving the database invariant of at most one production model per market.

The administrator API now exposes:
- `GET /v1/admin/models` — filter registry entries by market and lifecycle state, including linked experiment metrics.
- `POST /v1/admin/models` — register a new candidate, optionally linked to a completed experiment for the same market.
- `POST /v1/admin/models/{model_name}/{model_version}/{market}/transition` — super-admin-only lifecycle transitions with a required reason, persisted evidence checks, calibration gates, and append-only registry plus administrator audit entries.

Candidate registration is available to super-admin and operations-admin roles. Lifecycle transitions are restricted to super-admin. Approval and production transitions require a completed persisted experiment whose metrics explicitly record a passed champion/challenger comparison on the same evaluation cohort and a minimum holdout size of 100. Production additionally requires calibration status `passed` or `waived_with_audit`.

The database update and both audit writes are committed together. A failed transition does not update the registry. The API does not load a registered artifact, change the prediction-serving model, or automatically promote a candidate. The unique partial index prevents two production registry entries for the same market; operational rollout and rollback still require a separate controlled serving integration.

