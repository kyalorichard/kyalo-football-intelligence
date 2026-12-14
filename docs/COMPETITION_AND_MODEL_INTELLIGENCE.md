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


## Matched-fixture model comparison
The backtesting module includes a paired comparison helper for model variants. It uses only the intersection of fixture IDs forecast by every compared model, then reports per-pair mean differences in Brier score, log loss and accuracy, plus fixture-level Brier wins/ties. Positive loss deltas for model A mean model A has worse loss than model B; positive accuracy deltas mean model A is more accurate.

This reduces bias from variants being evaluated on different fixture samples. It remains descriptive: it does not establish statistical significance, causality or future superiority. Only the common fixture intersection is used, and duplicate forecasts for the same model/fixture are rejected.

## Walk-forward backtesting boundary
Historical forecasts are reconstructed one fixture at a time using only completed matches from the same competition that pass the kickoff-precision-aware prior-fixture cutoff. Date-only and timezone-unknown same-day records are excluded from the training set for a target fixture. This is an expanding-window replay over the currently stored completed fixture catalogue, not a complete historical archive or evidence of performance outside that stored sample. Model variants are compared on the same eligible test fixtures.


## Persisted champion/challenger and rolling monitoring

KFI now stores each champion/challenger comparison in `kfi_model_comparisons` (migration 019). The comparison endpoint accepts two completed experiment IDs and verifies that market, holdout start/end, sample size, data snapshot hash and feature snapshot hash match. It then applies the shared Brier, log-loss and minimum-sample gates and stores the evidence and actor. A comparison is evidence only: it cannot approve or activate a model.

The administrator model registry now exposes per-version lifecycle audit history. Approval and production transitions require a persisted passing comparison linked to the candidate experiment; a comparison from a different cohort is rejected.

The rolling model monitor compares settled 1X2 forecasts in the latest window with the immediately preceding equal-length window, grouped by model version and competition. It reports accuracy, multiclass Brier score and mean maximum predicted probability, and raises descriptive review signals for large deterioration or shifts. Cohorts below the minimum sample threshold remain insufficient-sample. These signals do not establish statistical significance, trigger retraining, or change production forecasts.


## Controlled registry rollback

The super-admin rollback endpoint moves the current production registry version to retired and an approved target version to production in one database transaction. It requires a passing persisted matched-cohort comparison of the target against the current production version, a minimum comparison sample of 100, and passed calibration or an audited waiver. Both lifecycle changes receive registry audit records and one administrator audit event. If either transition fails, the transaction is not committed.

This operation changes registry state only. It explicitly returns `serving_traffic_changed: false`; the live prediction engine and deployed artifacts are not switched by this endpoint. Serving rollback requires a separate artifact activation and deployment integration.


## Immutable model artifact intake

The API now supports super-admin staging of ONNX model artifacts against a completed, persisted experiment and the exact matching candidate/approved registry version. Uploads are limited to 20 MiB, SHA-256 is recomputed from the uploaded bytes, and the ONNX graph is checked server-side before the artifact and validation report are stored in PostgreSQL. Artifact listing exposes metadata and validation evidence without returning model bytes. Artifact rows are immutable at the database layer. The administrator Model Governance screen supports selecting and staging ONNX files and reviewing their integrity metadata. Staging writes an administrator and serving audit record, but **does not activate serving or alter forecast generation**. The current forecast engine remains the fallback while the ONNX feature/market adapter and explicit serving-pointer activation/rollback are implemented and tested.
