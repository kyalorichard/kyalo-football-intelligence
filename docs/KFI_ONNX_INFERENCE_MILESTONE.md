# KFI guarded ONNX inference milestone

## Scope delivered in this change

- Adds reusable, market-specific ONNX adapters for 1X2, Over/Under 2.5 and BTTS.
- Adds a staging-only candidate training/export workflow using the exact versioned 14-feature contract, whole-date chronological splits, ONNX graph/runtime smoke tests, candidate experiment persistence and authenticated artifact staging.
- Validates staged artifacts against the exact KFI feature list, tensor names and market-specific output label order.
- Loads only per-market serving pointers whose artifact, registry state, calibration status and experiment status pass the governance query.
- Runs eligible artifacts in shadow mode during forecast generation and stores model identity, artifact hash, market outputs and inference status in the prediction evidence payload.
- Keeps the existing baseline probabilities authoritative; shadow outputs do not change public or premium prediction fields.
- Binds model inputs to the existing `kfi_match_context@1.0.0` feature contract.
- Enforces exact feature ordering, finite numeric inputs, tensor names/shapes,
  artifact SHA-256 integrity and the `home, draw, away` output order.
- Rejects invalid probabilities rather than silently normalising them.
- Adds an explicit opt-in wrapper with a fail-safe baseline fallback.
- Adds unit tests for valid inference, schema mismatch, missing/non-finite
  features, invalid outputs, artifact tampering and fallback behaviour.

## Activation boundary

This change does **not** activate a model or change live prediction traffic.
The production forecast generator now executes eligible ONNX pointers in shadow mode alongside the existing validated baseline. Baseline probabilities remain authoritative; no serving traffic is switched. A production cutover remains blocked until all of the following have been completed in staging:

1. A real ONNX artifact is linked to a completed experiment and approved
   registry version for the same market.
2. Its registered input schema declares `feature_set=kfi_match_context`,
   `feature_set_version=1.0.0`, the exact ordered feature list and input tensor.
3. Its output schema declares output tensor and labels in exact
   `home, draw, away` order.
4. The real artifact passes ONNX graph validation and SHA-256 verification.
5. Champion/challenger comparison uses identical chronological holdout fixtures;
   calibration uses a disjoint earlier window and the final test remains untouched.
6. Runtime parity, API/browser journeys, latency, fallback and rollback are tested.
7. A super-administrator separately approves serving activation.

## Environment and dependencies

The adapter imports `onnxruntime` lazily. Install a compatible CPU runtime in the environment that runs the forecast worker and the API deployment environment before staging inference tests. If the runtime is unavailable, the shadow result is recorded as unavailable and baseline forecasts continue. Do not enable
`KFI_ONNX_SERVING_ENABLED` as a deployment switch: activation is deliberately
controlled by the approved serving workflow, not an environment flag alone.

## Market rollout

1. 1X2: adapter and shadow-pipeline integration implemented; real artifact and staging acceptance pending.
2. Over/Under (2.5) and BTTS: separate binary adapters and shadow-pipeline integration enforce ordered two-class outputs and probability-simplex checks; real artifacts and independent calibration/acceptance evidence remain pending.
3. Correct Score: requires a separately specified score-grid contract.
4. Corners/cards: remain unavailable until validated event-stat labels, sufficient
   cohort sizes and out-of-time specialist evaluation pass.

## Acceptance commands

```bash
python -m unittest discover -s tests -v
```

Run the full repository CI and staging release audit after applying the change.
A passing unit suite is not evidence that a real artifact is approved, a serving pointer is active, or production inference has switched. The pipeline now consumes eligible serving pointers for shadow inference only. Production cutover, live market-field replacement, browser acceptance and staging parity remain separate release gates.


## Candidate training workflow

A dedicated Neon staging database (`kfi_staging`, PostgreSQL 17, Frankfurt) was provisioned on 2026-12-16 as a separate project from production Supabase. It is initially empty; migrations 001–028 and the staging database audit have not yet been run. The new manual workflow `.github/workflows/staging-database-bootstrap.yml` applies those migrations only after validating the pinned Neon staging host, database and migration-owner role. The standalone ONNX candidate-training workflow is not currently present in the development workflow directory. The candidate CLI still requires explicit staging/write flags, `KFI_STAGING_DATABASE_URL`, `KFI_STAGING_API_URL` and `KFI_STAGING_ADMIN_TOKEN`; it will not fall back to production. Do not register candidates in the production database or stage artifacts through the production API. Candidate evaluation, calibration review and any production registration remain separate controlled activities.


Migration 028 adds a default-off `traffic_enabled` gate. A super-admin first selects an artifact for shadow inference, then separately enables production traffic only after matched-cohort evidence, passed calibration, at least 100 successful shadow observations, zero unavailable results, p95 latency within the configured limit, runtime parity, fallback and rollback acceptance. Disabling traffic, registry retirement and rollback return forecasts to the baseline. Neither pointer selection nor registry production state alone switches user-facing traffic.
