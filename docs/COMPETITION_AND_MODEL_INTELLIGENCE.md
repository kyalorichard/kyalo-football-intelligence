# KFI Competition and Model Intelligence

## Purpose
The performance service now provides descriptive 1X2 comparisons by competition and prediction model version. These summaries are computed only from ledger forecasts reconciled against completed match outcomes.

## Competition-level comparison
For each competition represented in settled forecasts, KFI reports:
- Number of evaluated forecasts.
- Top-class 1X2 accuracy.
- Normalized multiclass Brier score.
- Multiclass log loss.
- Sample-size status.

## Model-version comparison
The same metrics are grouped by the stored `model_version`. This makes model releases traceable in the prediction ledger and gives an initial view of historical results by version.

## Sample-size guardrail
Groups with fewer than 30 valid settled 1X2 forecasts are flagged `descriptive_only`. Thirty is an operational display guardrail, not a claim of statistical power or significance. Larger groups remain observational and can still differ because of competition mix, forecast timing, season, opponent strength and other confounders.

## No automatic model winner
The comparison is not a controlled head-to-head experiment. It must not be used alone to promote a model version, rank competitions by predictability, or imply future performance. Model releases should be compared on matched fixtures and identical temporal evaluation windows before promotion.

## Confidence labels
KFI does not currently label forecasts as high/medium/low confidence. Current probabilities are provisional and uncalibrated. A top predicted class or a large maximum probability is not evidence of calibrated confidence. Any future confidence tier requires:
1. Sufficient settled out-of-time observations.
2. Market-specific calibration and reliability checks.
3. A predeclared decision rule validated on a later untouched period.
4. Monitoring for drift and sample adequacy.

## Future validation work
- Matched-fixture, rolling-origin comparisons across model versions.
- Competition-specific reliability and calibration once samples support it.
- Confidence-tier decision rules validated out of sample.
- Drift monitoring by season and competition.
