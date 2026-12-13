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

## Calibration policy
No Platt, isotonic or other probability transform is currently applied. The API explicitly reports `diagnostic_only`. A calibrator is not enabled merely because a sample threshold is reached: it must be trained only on earlier settled forecasts, versioned, and evaluated on later unseen forecasts. The current readiness threshold is 200 settled observations; this is a minimum engineering gate, not proof of statistical adequacy. Market-specific and competition-specific calibration should be independently validated before release.

## Interpretation
- Higher accuracy is not equivalent to better probability quality.
- Lower Brier score and log loss are better on the same evaluation population.
- Reliability bins can be sparse; empty bins are returned with null values.
- The 70/30 holdout is not a guarantee of future performance and may be unstable with limited settled data.
- No performance metric is a promise of future outcomes.
