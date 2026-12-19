# KFI AI and Machine Learning Intelligence

## Scope and operating principle
This capability adds an optional research layer around the existing Poisson/Elo/Dixon–Coles production baseline. It does not replace that baseline, publish unvalidated model outputs, or imply that GPT can discover or scrape every football dataset. The existing engine remains the fallback whenever the AI layer is unconfigured, unavailable, or fails its data-quality gates.

## Data acquisition and provenance
The source registry in `src/kfi/ai_intelligence.py` describes intended sources, access mode, license class, purpose and configuration state. OpenFootball's CC0 datasets remain the default historical source. football-data.org, API-Football and Sportmonks are optional and require valid credentials and compliance with their respective terms. Official club/league news may be collected only where automated access and retention are permitted. No credential is returned by the registry.

Every future ingestion adapter must retain provider name, source URL or dataset identifier, retrieval timestamp, season, competition, source license/terms reference, and raw payload hash. Reconcile fixtures through KFI's canonical identity layer; do not fuzzy-merge records. Respect robots directives where applicable, provider rate limits, attribution, retention restrictions and licensing. Do not bypass authentication, paywalls, CAPTCHAs or technical access controls.

## Feature engineering and model research
`build_match_features` and `build_training_frame` apply the existing strict prior-fixture cutoff. The initial feature set covers team scoring/conceding rates, sample sizes, goal differences and competition-level scoring averages. The experimental 1X2 learner uses scikit-learn HistGradientBoosting with a chronological 80/20 split. It reports accuracy and log loss, but is explicitly research-only and cannot promote itself.

Next feature families, subject to reliable coverage, include rest/travel, player availability, lineups, team/player statistics, odds snapshots, weather and referee/corner/card histories. Missingness and provenance must be measured before use. Build separate models for 1X2, goals, BTTS, corners and cards; derive Double Chance from 1X2 and Correct Score from a validated score distribution rather than training redundant labels without sufficient data.

## GPT enrichment
`extract_match_context` calls the OpenAI Responses API only when `OPENAI_API_KEY` is configured and evidence text is supplied by a permitted source adapter. Structured output is constrained to sourced events, evidence snippets, optional source URLs and explicit limitations. GPT is not a web crawler, is not a source of match statistics, and must not create facts from memory. Store the originating source and retrieval timestamp alongside every extracted event in the persistence layer before using it in features.

Suggested secrets: `OPENAI_API_KEY`, `KFI_OPENAI_MODEL` (defaults to `gpt-4.1-mini`), `FOOTBALL_DATA_TOKEN`, `API_FOOTBALL_KEY`, `SPORTMONKS_API_TOKEN`, and `KFI_ENABLE_PERMITTED_NEWS_SOURCES`. Keep all secrets in server-side deployment settings; never expose them to browser code.

## Release gates
1. Validate fixture identity, duplicates, result conflicts, season completeness and source coverage.
2. Generate chronological features without future or same-day date-only leakage.
3. Compare each candidate against the existing baseline on identical fixtures and strict time-based holdouts.
4. Report Brier score, log loss, calibration/reliability, coverage and market-specific sample sizes. Accuracy alone is insufficient.
5. Require reviewed model versioning, drift monitoring, reproducible training data and explicit administrator approval before production promotion.
6. Fall back to the existing baseline when data or model health gates fail.

No model is promoted or calibration transform applied by this module. The research classifier is not a calibrated probability service. A minimum row count is only an engineering guard, not proof of statistical adequacy.

## Opt-in automation and evidence persistence
The daily scheduler now calls `run_ai_intelligence_cycle` only when one of these server-side flags is explicitly enabled:
- `KFI_NEWS_ENRICHMENT_ENABLED=true`: read configured RSS/Atom feeds from `KFI_NEWS_FEED_URLS` (JSON array) only when every feed hostname is present in `KFI_NEWS_ALLOWED_HOSTS` (JSON array). HTTPS is required, redirects are disabled, DNS-resolved addresses must be public, response size is capped at 1 MB, and only a small number of feed items are processed per run. Configure only feeds whose terms permit automated retrieval and retention.
- `KFI_ML_RESEARCH_ENABLED=true`: run chronological research evaluations for 1X2, Over 2.5 goals and BTTS Yes on the stored fixture history.

The pipeline persists source evidence, extracted events and model experiment metrics in idempotent PostgreSQL tables: `kfi_ai_news_evidence`, `kfi_ai_events` and `kfi_ml_experiment_runs`. These tables are created lazily by the pipeline. No source feed is configured by default. If the database is not configured, evidence and experiment records are not persisted.

The administrator endpoint and Platform Operations Centre display whether the flags and credentials are configured, the evidence/event/run counts and the latest market metrics. They are read-only controls; enabling a flag requires an operator to configure the server environment and redeploy/restart the worker.

## Scheduled three-window calibration evaluation

When `KFI_ML_RESEARCH_ENABLED=true`, the scheduled research cycle now runs two separate evaluations against the stored fixture catalogue:

1. The existing chronological HistGradientBoosting market experiment.
2. A disjoint train/calibration/final-test evaluation for 1X2, Over 2.5 and BTTS Yes. The classifier is fitted on the earliest window, Platt calibration is fitted only on the middle window, and the final later window is used once for untouched evaluation.

Both reports are persisted in `kfi_ml_experiment_runs` with separate experiment records. The calibration report includes window boundaries, per-market sample sizes, raw versus calibrated Brier/log-loss/ECE diagnostics, and an explicit `promotion_eligible=false` flag. Insufficient history, missing class diversity or a calibration error fails closed and is recorded as unavailable/insufficient evidence.

This closes the scheduled-evaluation integration gap; it does **not** activate a calibrator in live prediction generation, register a production artifact, or change the serving pointer. Model promotion still requires independent review, matching champion/challenger cohorts, governance approval and a separately validated inference adapter.

## Market coverage and limits
The current experimental classifier evaluates 1X2, Over 2.5 and BTTS Yes on a shared chronological holdout. Double Chance can be derived from the 1X2 distribution; Correct Score remains tied to the validated score matrix. The specialist walk-forward evaluator now assesses corner and card count baselines where complete historical labels and at least 20 prior fixture-level observations are available. These are pooled count-distribution diagnostics only; separate team/opponent models require a broader event-data coverage audit and independent market-specific validation.

The provider registry distinguishes implemented connectors from planned ones. Sportmonks is listed as a potential licensed source but its connector is not implemented in this batch. Existing fixture catalogue ingestion remains the current historical source pipeline; this AI stage does not start a new historical backfill or silently activate paid providers.


## Source registry operations (WP1)

The administrator source registry exposes connector implementation/configuration state, source domain and licence metadata, plus optional operator-owned freshness and quota configuration. Configure these backend-only JSON objects when provider/account terms have been confirmed:

- `KFI_SOURCE_FRESHNESS_SLA_HOURS_JSON`: map source keys to positive freshness thresholds in hours, for example `{"openfootball":24,"football_data_org":12}`.
- `KFI_SOURCE_QUOTAS_JSON`: map source keys to account-confirmed quota metadata, for example `{"football_data_org":{"requests_per_minute":10,"plan":"free"}}`.

These values are operator configuration, not automatically discovered provider limits. Invalid JSON is ignored and displayed as unconfigured. Never include credentials, tokens or private account identifiers in either setting.


## Specialist market evaluation (research-only)

Run `walk_forward_specialist_market_backtest` from `kfi.market_evaluation` to produce strictly chronological, same-competition evaluation records for 1X2, Over 1.5/2.5/3.5 goals, BTTS, all three Double Chance combinations, exact Correct Score, total corners, total yellow cards and total red cards when complete event-stat fields are present. Event-stat forecasts are built only from earlier same-competition fixtures. The output includes probability scores and reliability diagnostics for categorical markets, plus MAE, RMSE and count-distribution log loss for event-count markets.

Example:

```python
from kfi.market_evaluation import walk_forward_specialist_market_backtest
summary, forecasts, error = walk_forward_specialist_market_backtest(
    completed_fixtures,
    max_test=150,
    minimum_train=30,
    minimum_evaluation_n=100,
)
if error is None:
    print(summary.sort_values(["market", "league_id"]))
```

The minimum evaluation threshold is an evidence-sufficiency gate, not a calibration or deployment approval. Results below the threshold are marked `insufficient_sample`. The evaluator does not fit or apply calibrators and does not change the active forecast engine. Correct Score is evaluated over the finite score matrix; the summary reports the share of target fixtures whose actual score lies inside that matrix. Corner/card count forecasts use pooled same-competition historical distributions and are research diagnostics, not team-specific or calibrated market models. A market is omitted when event statistics are missing or the minimum historical sample is unavailable.


## Feature lineage audit and reproducible experiment persistence

The feature store now exposes `audit_feature_snapshot` and `summarize_feature_snapshot_audits`. These report expected feature coverage, missing feature names, temporal ordering, source-reference counts and whether provider publication/retrieval timestamps are actually present. Missing source availability timestamps remain `unknown`; kickoff time is never substituted as a publication timestamp.

Run a read-only audit of persisted staging snapshots:

```bash
PYTHONPATH=api:. python api/scripts/build_feature_snapshots.py --report-only --limit 500
```

Feature snapshot writes remain staging-only and require `KFI_ENVIRONMENT=staging`, `KFI_ALLOW_FEATURE_SNAPSHOT_WRITES=true`, and `--confirm-staging`. The target fixture batch is bounded, but each feature snapshot uses the full loaded historical fixture catalogue as its history. This avoids accidentally training from only the selected target tail.

Reproducible chronological market experiments can be generated and persisted to `kfi_model_experiments`:

```bash
PYTHONPATH=api:. python api/scripts/run_market_research.py --minimum-rows 120 --confirm-staging
```

This requires `KFI_ENVIRONMENT=staging` and `KFI_ALLOW_MODEL_EXPERIMENT_WRITES=true`. Experiment identifiers are deterministic from the data/feature snapshot hashes and temporal windows. Writes are idempotent. The records remain research-only and have `promotion_eligible=false`; registration, calibration review, matched-cohort comparison and human approval are separate governance steps.

## Match Centre source-linked intelligence

The opt-in RSS/Atom pipeline remains restricted to explicitly configured HTTPS feed URLs and allowed hostnames. It persists source evidence and structured events; the Match Centre now exposes a read-only endpoint at `GET /v1/matches/{fixture_id}/intelligence` and renders matching team events when available. Events are matched to the fixture's exact participant names, retain source and retrieval metadata, and are labelled as unverified extracted context. The request path never calls the LLM and these events do not alter the statistical forecast. A missing AI evidence table or no matching source evidence returns a non-error empty state.


## Evidence lineage, caching and observability

The permitted RSS/Atom reader now preserves both the publisher-supplied publication timestamp and a normalized UTC timestamp when the source value includes a timezone. Missing or timezone-ambiguous publication values remain unknown; retrieval time is recorded independently. Extracted events retain publication, retrieval, extraction and evidence-key references.

GPT extraction responses record the configured model, a versioned prompt identifier, input/output/total token usage and request latency. The operations administrator view aggregates token usage, average latency, extraction outcomes and source-link coverage. Token counts are telemetry, not a monetary billing estimate; no price is guessed because model pricing can change.

Successful evidence is cached by the feed-record content hash and reused only when both model and prompt versions match. The hard per-run request cap is controlled by `KFI_GPT_MAX_EXTRACTIONS_PER_RUN` (default 10, maximum 20); excess items are recorded as deferred and can be retried on the next scheduled run. A model or prompt upgrade invalidates that cache entry and triggers a new extraction. Failed or disabled extractions are not treated as successful cache entries and can be retried. This limits repeat calls for unchanged evidence while preserving a reproducible extraction version.

Team names are resolved conservatively against persisted fixture team names and canonical identity keys. Only a unique normalized exact-name match with a non-empty canonical identity key is accepted. Ambiguous, unknown or unkeyed entities are marked for review and are excluded from the Match Centre team-news panel; no fuzzy guess is made. The administrator view reports exact matches, ambiguous entities and unresolved entities, and exposes a read-only queue with safe publisher links and source timestamps. The administrator can create an audited alias mapping against a canonical fixture team identity; existing matching events are updated to the canonical identity, and future enrichment cycles reuse the alias registry. Conflict cases remain blocked until an operator selects a unique canonical identity.

No feed is enabled by default. The news pipeline remains opt-in, the Match Centre request path remains read-only and never calls GPT, and extracted reports do not alter statistical predictions.


## Staging ONNX candidate export and governed shadow inference

The staging candidate workflow is `api/scripts/train_export_onnx_candidates.py`, with a manual GitHub Actions entrypoint named **KFI staging ONNX candidate training**. It trains separate 1X2, Over/Under 2.5 and BTTS classifiers from the versioned 14-feature `kfi_match_context@1.0.0` snapshots. Whole kickoff-date cohorts are separated into training, calibration-assessment and untouched final-test windows. The pipeline exports ONNX graphs, validates tensor contracts and CPU inference, and persists candidate experiments and registry entries before optional authenticated artifact staging.

The binary model class order is fixed to match the runtime contract: Over 2.5 before Under 2.5, and BTTS Yes before No. The candidate workflow deliberately does not fit a calibration transform or mark calibration as passed. Metrics are evidence for review, not automatic approval. The forecast worker reads only approved/production registry entries with passed or audited calibration and runs them in shadow mode. User-facing forecasts continue to use the existing baseline.

KFI does not maintain a persistent staging database or staging candidate-registration workflow. Use a disposable local/CI PostgreSQL database for model research and artifact validation. Do not point candidate training or registration scripts at production. The stateless Render staging API is for health/CORS smoke tests only.
