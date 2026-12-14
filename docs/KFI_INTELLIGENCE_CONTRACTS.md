# KFI intelligence contract baseline (WP0)

**Contract version:** `kfi-intelligence-contract-v1`

This document freezes the shared record contracts used by the four intelligence workstreams. The implementation is additive: current ingestion, AI research and production prediction interfaces remain intact.

## Existing components reused
- `src/kfi/providers.py` and `src/kfi/ingest.py`: provider adapters, catalogue retrieval, fixture validation, cross-source merging and run telemetry.
- `src/kfi/storage.py`: canonical fixture persistence and prediction ledger.
- `src/kfi/ai_intelligence.py`: leakage-aware features, chronological research models, evidence-bounded GPT extraction, reliability/calibration utilities.
- `src/kfi/ai_pipeline.py`: opt-in allowlisted RSS/Atom evidence ingestion and research orchestration.
- `src/kfi/models.py`: active Poisson/Elo/Dixon–Coles baseline, walk-forward evaluation and calibration primitives.
- `src/kfi/prediction_pipeline.py`: immutable versioned prediction records.
- Existing AI JSONB experiment/evidence tables are retained for backward compatibility; new normalized tables provide queryable shared contracts.

## Frozen records
1. **Provenance:** provider/source IDs, SHA-256 source-payload hash, hash basis, retrieval/publication/effective timestamps, licence reference, ingestion run ID and canonical fixture ID. OpenFootball and football-data.org adapters hash each source match object; fallback adapters are explicitly labelled `normalized_provider_record` rather than represented as raw-wire hashes.
2. **Feature snapshot:** feature-set name/version, entity type/ID, point-in-time `as_of`, fixture kickoff, values, provenance references, computation time and deterministic snapshot hash. Reject `as_of > kickoff_at`.
3. **Experiment:** market, model name/version, strictly non-overlapping training and holdout windows, sample sizes, metrics, data/feature snapshot hashes, optional artifact reference and lifecycle status. Experiments are not promotion approvals.
4. **Model registry:** model/version/market, candidate/approved/production/retired state, experiment reference, calibration status, approver/time and rollback target. Approved/production requires an actor and timestamp; production additionally requires a passed calibration gate or explicitly audited waiver. One production model per market is enforced by a partial unique index.
5. **Registry audit:** append-oriented state-transition record with actor and reason.

## WP1 data-intelligence foundation

- OpenFootball and football-data.org adapters now attach a stable source identifier, SHA-256 hash of the provider match object and a source-terms/licence reference to each normalized fixture.
- Ingestion adds retrieval time and a per-run UUID, then stores a `_kfi_source_provenance` list inside the existing JSONB fixture payload. Multi-provider fixture merges and storage deduplication preserve distinct source records rather than dropping provenance when one canonical fixture is selected.
- Adapters without a source-object hash are labelled `normalized_provider_record`; the system does not claim this is a hash of the original HTTP payload.
- The normalized `kfi_data_provenance` table remains pending staging migration 016. Once migration is applied and verified, the embedded evidence can be backfilled idempotently into the normalized table.

## WP2 feature-store generation foundation

- `build_feature_snapshot_records()` in `src/kfi/ai_intelligence.py` now creates versioned, point-in-time team-form snapshots for eligible fixtures using the existing strict-prior-fixture mask.
- Snapshot records include fixture identity, feature-set version, kickoff/as-of timestamps, computed feature values and a deterministic contract hash. The generator performs no database writes.
- `build_feature_dataset_hash()` produces a stable hash over the selected fixture outcome and identity fields for experiment lineage.
- Unit tests cover prior-only feature values, deterministic snapshot hashes, order-independent dataset hashes and incomplete inputs.
- Normalized persistence remains intentionally blocked until migration 016 is applied and verified on staging. The current generator does not invent provenance IDs; source references remain empty until embedded provenance is normalized.

## Migration
Apply `database/migrations/016_integrated_intelligence_contracts.sql` after migration 015, first on staging. It creates provenance, feature snapshot, experiment, registry and audit tables. It does not backfill or modify existing fixture/prediction rows.

## Guardrails
- Production prediction generation remains on the existing baseline.
- No provider subscription, GPT/news flag, scheduler, retraining or historical backfill is enabled by this change.
- Candidate training cannot self-promote; no model is inserted as production by this migration.
- The migration must be applied and schema-verified in staging before persistence integration.
- Raw evidence should retain source terms/licence references and must not store credentials or unrestricted article bodies.


## Market experiment record generation

Chronological market evaluation now exposes its exact training and holdout time
windows. `build_market_experiment_records()` converts only completed
research-only market results into deterministic experiment records containing
sample sizes, accuracy, log loss, Brier score, dataset hash and feature-row hash.
The builder rejects missing or overlapping windows, omits markets without a
valid research result, and performs no database writes. Experiment records are
research lineage, not approval: `promotion_eligible` remains false and the
production Poisson/Elo/Dixon–Coles forecast path is unchanged.


## WP2 rolling and season-held-out evaluation

- `evaluate_market_walk_forward()` evaluates expanding training windows against
  successive later holdout windows. Window boundaries are grouped by kickoff
  date so fixtures sharing a date cannot be split between training and test.
- `evaluate_market_season_holdout()` trains on earlier labelled seasons and
  evaluates each subsequent season independently. It requires explicit season
  labels and fixture IDs; it does not infer season boundaries from calendar year.
- Both evaluators report market-specific sample sizes, accuracy, log loss,
  Brier score and descriptive predicted-versus-observed probability bins.
  The bins are diagnostics only; no calibration transform is applied.
- Insufficient samples and class diversity are reported rather than silently
  treated as successful evaluations. Every result remains research-only and
  ineligible for automatic production promotion.
