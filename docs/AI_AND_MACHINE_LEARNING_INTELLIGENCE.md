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
