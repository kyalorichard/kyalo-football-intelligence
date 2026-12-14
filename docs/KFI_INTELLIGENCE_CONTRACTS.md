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

## Migration
Apply `database/migrations/016_integrated_intelligence_contracts.sql` after migration 015, first on staging. It creates provenance, feature snapshot, experiment, registry and audit tables. It does not backfill or modify existing fixture/prediction rows.

## Guardrails
- Production prediction generation remains on the existing baseline.
- No provider subscription, GPT/news flag, scheduler, retraining or historical backfill is enabled by this change.
- Candidate training cannot self-promote; no model is inserted as production by this migration.
- The migration must be applied and schema-verified in staging before persistence integration.
- Raw evidence should retain source terms/licence references and must not store credentials or unrestricted article bodies.
