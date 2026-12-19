# KFI Six-Module Development Programme

## Objective

Develop the six core workspaces as one coherent football intelligence product while preserving the existing Streamlit research application, provider-independent data layer and probabilistic model safeguards.

## Delivery sequence

### 1. Prediction Engine
- Establish a common prediction contract and model-version identifier.
- Keep chronological, leakage-safe training/evaluation.
- Add market-level probability validation and calibration diagnostics.
- Expose sample size, data freshness, model family and limitations beside each forecast.
- Never label an unvalidated probability as a guaranteed or "sure" outcome.

### 2. Fixtures & Results
- Improve provider health reporting, import retries and incremental sync.
- Preserve source provenance and kickoff precision.
- Add explicit competition/season coverage reporting and duplicate/conflict review.
- Keep missing statistics null; do not infer zero or claim worldwide completeness.

### 3. Advanced Match Analytics
- Consolidate team form, home/away splits, head-to-head, scoring, corners and cards.
- Enforce pre-kickoff data cut-offs for every match preview.
- Distinguish observed statistics from modelled estimates and show sample sizes.
- Suppress unsupported markets when coverage is inadequate.

### 4. Prediction Performance
- Track immutable prediction snapshots and reconcile outcomes after matches finish.
- Report accuracy and proper scoring rules by market, model version, competition and time window.
- If financial simulation is shown, make odds, stake, settlement and assumptions explicit; do not present hypothetical ROI as actual profit.

### 5. User Dashboard & UX
- Unify navigation, match cards, filters and responsive layouts.
- Provide clear free/member entitlements and useful empty/loading/error states.
- Make data freshness, confidence and forecast caveats visible.
- Retain accessible contrast and usable mobile layouts.

### 6. Administrator & Data Management
- Add provider configuration and health monitoring, ingestion controls and data-quality review.
- Provide model release/version controls and audit history.
- Expose operational status without revealing credentials or private provider tokens.
- Keep privileged actions role-gated and audited.

## Shared engineering rules

- Work in coordinated, reviewable changes directly on the existing `development` branch; do not create additional feature branches or merge to `main` without a separate release decision.
- Add unit tests for domain logic and regression tests for UI-facing contracts.
- Run the repository quality workflow before opening or updating a pull request.
- Do not enable live paid data providers, payments, automated betting or production migrations as part of module development.
- Provider coverage, data licensing, timezone precision and historical completeness must be described accurately.
- No deployment or production data change is considered complete until explicitly verified.

## Completion criteria

Each module is complete only when its implementation, tests, user-facing explanations and operational limitations are documented. The programme is delivered incrementally; a roadmap entry alone is not an implementation claim.
