# KFI guarded ONNX inference milestone

## Scope delivered in this change

- Adds a reusable, market-specific 1X2 ONNX adapter.
- Binds model inputs to the existing `kfi_match_context@1.0.0` feature contract.
- Enforces exact feature ordering, finite numeric inputs, tensor names/shapes,
  artifact SHA-256 integrity and the `home, draw, away` output order.
- Rejects invalid probabilities rather than silently normalising them.
- Adds an explicit opt-in wrapper with a fail-safe baseline fallback.
- Adds unit tests for valid inference, schema mismatch, missing/non-finite
  features, invalid outputs, artifact tampering and fallback behaviour.

## Activation boundary

This change does **not** activate a model or change live prediction traffic.
The production forecast generator continues to use the existing validated
baseline until all of the following have been completed in staging:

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

The adapter imports `onnxruntime` lazily. Install a compatible CPU runtime in
the API deployment environment before staging inference tests. Do not enable
`KFI_ONNX_SERVING_ENABLED` as a deployment switch: activation is deliberately
controlled by the approved serving workflow, not an environment flag alone.

## Market rollout

1. 1X2: adapter contract implemented; real artifact and staging acceptance pending.
2. Over/Under (2.5) and BTTS: separate binary-market adapters now enforce ordered
   two-class outputs and probability-simplex checks; real artifacts and independent
   calibration/acceptance evidence remain pending.
3. Correct Score: requires a separately specified score-grid contract.
4. Corners/cards: remain unavailable until validated event-stat labels, sufficient
   cohort sizes and out-of-time specialist evaluation pass.

## Acceptance commands

```bash
PYTHONPATH=src pytest -q tests/test_onnx_serving.py
```

Run the full repository CI and staging release audit after applying the change.
A passing unit suite is not evidence that a real artifact is approved, a serving
pointer is active, or production inference has switched. The adapters are reusable
inference components; the live prediction pipeline has intentionally not been wired
to consume serving pointers until real market artifacts, feature schemas and staging
parity evidence are accepted.
