"""Guarded ONNX inference adapter for KFI 1X2 forecasts.

This module is deliberately opt-in. It does not activate a serving pointer or
change the existing prediction engine. A caller must supply an approved,
integrity-checked artifact and the exact versioned feature/output contracts.
"""
from __future__ import annotations

import hashlib
import math
import threading
import time
from collections import OrderedDict
from typing import Callable

import numpy as np

FEATURE_SET = "kfi_match_context"
FEATURE_SET_VERSION = "1.0.0"
MARKET = "1x2"
OUTPUT_LABELS = ("home", "draw", "away")


class ServingContractError(ValueError):
    """Artifact, feature or output contract is incompatible."""


_SESSION_CACHE = OrderedDict()
_SESSION_CACHE_LOCK = threading.RLock()
_SESSION_CACHE_MAX = 4


def _get_session(artifact: bytes, artifact_hash: str, runtime):
    """Reuse validated CPU sessions across fixtures; bound memory to four models."""
    key = (artifact_hash, id(runtime))
    with _SESSION_CACHE_LOCK:
        session = _SESSION_CACHE.get(key)
        if session is not None:
            _SESSION_CACHE.move_to_end(key)
            return session
        session = runtime.InferenceSession(
            artifact, providers=["CPUExecutionProvider"]
        )
        _SESSION_CACHE[key] = session
        _SESSION_CACHE.move_to_end(key)
        while len(_SESSION_CACHE) > _SESSION_CACHE_MAX:
            _SESSION_CACHE.popitem(last=False)
        return session


def build_feature_vector(features: dict, input_schema: dict) -> np.ndarray:
    """Build the exact ordered float32 input; missing/non-finite values fail closed."""
    if not isinstance(features, dict) or not isinstance(input_schema, dict):
        raise ServingContractError("Feature values and input schema must be objects.")
    if input_schema.get("feature_set") != FEATURE_SET:
        raise ServingContractError("Unsupported feature set.")
    if str(input_schema.get("feature_set_version")) != FEATURE_SET_VERSION:
        raise ServingContractError("Feature-set version mismatch.")
    names = input_schema.get("features")
    if not isinstance(names, list) or not names or any(
        not isinstance(name, str) or not name for name in names
    ):
        raise ServingContractError("Input schema must declare an ordered features list.")
    if len(names) != len(set(names)):
        raise ServingContractError("Input feature names must be unique.")
    values = []
    for name in names:
        value = features.get(name)
        if value is None:
            number = float("nan")
        else:
            try:
                number = float(value)
            except (TypeError, ValueError) as exc:
                raise ServingContractError(f"Feature is not numeric: {name}.") from exc
        if math.isnan(number):
            imputation_values = input_schema.get("imputation_values")
            if not isinstance(imputation_values, dict) or name not in imputation_values:
                raise ServingContractError(f"Feature is missing and has no registered imputation value: {name}.")
            try:
                number = float(imputation_values[name])
            except (TypeError, ValueError) as exc:
                raise ServingContractError(f"Registered imputation value is not numeric: {name}.") from exc
        if not math.isfinite(number):
            raise ServingContractError(f"Feature or imputation value is not finite: {name}.")
        values.append(number)
    return np.asarray([values], dtype=np.float32)


def validate_1x2_output(output, output_schema: dict) -> dict:
    """Validate the declared output order and a finite, calibrated probability simplex."""
    if not isinstance(output_schema, dict):
        raise ServingContractError("Output schema must be an object.")
    labels = output_schema.get("labels")
    if labels != list(OUTPUT_LABELS):
        raise ServingContractError("Output labels must be ordered home, draw, away.")
    values = np.asarray(output, dtype=np.float64).reshape(-1)
    if values.shape != (3,) or not np.isfinite(values).all():
        raise ServingContractError("ONNX output must contain three finite probabilities.")
    if (values < 0).any() or (values > 1).any():
        raise ServingContractError("ONNX probabilities must lie between zero and one.")
    if not math.isclose(float(values.sum()), 1.0, rel_tol=0.0, abs_tol=1e-5):
        raise ServingContractError("ONNX 1X2 probabilities must sum to one.")
    return {
        "home_win": float(values[0]),
        "draw": float(values[1]),
        "away_win": float(values[2]),
    }


def run_onnx_1x2(
    artifact: bytes,
    expected_sha256: str,
    features: dict,
    input_schema: dict,
    output_schema: dict,
    *,
    runtime=None,
) -> dict:
    """Run one ONNX 1X2 model after hash, feature and output contract checks."""
    if not isinstance(artifact, bytes) or not artifact:
        raise ServingContractError("ONNX artifact bytes are missing.")
    actual_hash = hashlib.sha256(artifact).hexdigest()
    if not isinstance(expected_sha256, str) or actual_hash != expected_sha256.lower():
        raise ServingContractError("ONNX artifact SHA-256 mismatch.")
    input_name = input_schema.get("input_name") if isinstance(input_schema, dict) else None
    output_name = output_schema.get("output_name") if isinstance(output_schema, dict) else None
    if not input_name or not output_name:
        raise ServingContractError("Input and output tensor names are required.")
    vector = build_feature_vector(features, input_schema)
    if runtime is None:
        try:
            import onnxruntime as runtime
        except ImportError as exc:
            raise ServingContractError("onnxruntime is not installed.") from exc
    started = time.perf_counter()
    try:
        session = _get_session(artifact, actual_hash, runtime)
        inputs = {item.name: item for item in session.get_inputs()}
        outputs = {item.name: item for item in session.get_outputs()}
        if input_name not in inputs or output_name not in outputs:
            raise ServingContractError("ONNX tensor names do not match the registered contract.")
        shape = inputs[input_name].shape
        if len(shape) != 2 or (isinstance(shape[1], int) and shape[1] != vector.shape[1]):
            raise ServingContractError("ONNX input tensor shape does not match feature count.")
        result = session.run([output_name], {input_name: vector})
        if not isinstance(result, list) or len(result) != 1:
            raise ServingContractError("ONNX runtime returned an unexpected output structure.")
        probabilities = validate_1x2_output(result[0], output_schema)
    except ServingContractError:
        raise
    except Exception as exc:
        raise ServingContractError(f"ONNX inference failed: {type(exc).__name__}.") from exc
    return {
        **probabilities,
        "model_family": "onnx",
        "market": MARKET,
        "feature_set": FEATURE_SET,
        "feature_set_version": FEATURE_SET_VERSION,
        "artifact_sha256": actual_hash,
        "inference_latency_ms": round((time.perf_counter() - started) * 1000.0, 3),
        "inference_status": "success",
    }


def predict_with_fallback(
    baseline_predict: Callable[[], dict],
    *,
    enabled: bool,
    artifact: bytes | None = None,
    expected_sha256: str | None = None,
    features: dict | None = None,
    input_schema: dict | None = None,
    output_schema: dict | None = None,
    runtime=None,
) -> dict:
    """Use ONNX only when explicitly enabled; every adapter error returns baseline."""
    if not enabled:
        baseline = dict(baseline_predict())
        baseline["serving_path"] = "baseline_disabled"
        return baseline
    try:
        result = run_onnx_1x2(
            artifact or b"",
            expected_sha256 or "",
            features or {},
            input_schema or {},
            output_schema or {},
            runtime=runtime,
        )
        result["serving_path"] = "onnx"
        return result
    except Exception as exc:
        baseline = dict(baseline_predict())
        baseline["serving_path"] = "baseline_fallback"
        baseline["fallback_reason"] = type(exc).__name__
        return baseline


def run_onnx_binary(
    market: str,
    artifact: bytes,
    expected_sha256: str,
    features: dict,
    input_schema: dict,
    output_schema: dict,
    *,
    runtime=None,
) -> dict:
    """Run a calibrated binary ONNX head for totals (2.5) or BTTS."""
    contracts = {
        "totals": ("over_2_5", "under_2_5"),
        "btts": ("yes", "no"),
    }
    if market not in contracts:
        raise ServingContractError("Unsupported binary market contract.")
    if not isinstance(artifact, bytes) or not artifact:
        raise ServingContractError("ONNX artifact bytes are missing.")
    actual_hash = hashlib.sha256(artifact).hexdigest()
    if not isinstance(expected_sha256, str) or actual_hash != expected_sha256.lower():
        raise ServingContractError("ONNX artifact SHA-256 mismatch.")
    if not isinstance(input_schema, dict) or not isinstance(output_schema, dict):
        raise ServingContractError("Input and output schemas must be objects.")
    if input_schema.get("feature_set") != FEATURE_SET or str(
        input_schema.get("feature_set_version")
    ) != FEATURE_SET_VERSION:
        raise ServingContractError("Feature-set contract mismatch.")
    input_name = input_schema.get("input_name")
    output_name = output_schema.get("output_name")
    if not input_name or not output_name or output_schema.get("labels") != list(contracts[market]):
        raise ServingContractError("Binary output tensor or ordered labels do not match market contract.")
    vector = build_feature_vector(features, input_schema)
    if runtime is None:
        try:
            import onnxruntime as runtime
        except ImportError as exc:
            raise ServingContractError("onnxruntime is not installed.") from exc
    started = time.perf_counter()
    try:
        session = _get_session(artifact, actual_hash, runtime)
        inputs = {item.name: item for item in session.get_inputs()}
        outputs = {item.name: item for item in session.get_outputs()}
        if input_name not in inputs or output_name not in outputs:
            raise ServingContractError("ONNX tensor names do not match the registered contract.")
        shape = inputs[input_name].shape
        if len(shape) != 2 or (isinstance(shape[1], int) and shape[1] != vector.shape[1]):
            raise ServingContractError("ONNX input tensor shape does not match feature count.")
        result = session.run([output_name], {input_name: vector})
        if not isinstance(result, list) or len(result) != 1:
            raise ServingContractError("ONNX runtime returned an unexpected output structure.")
        values = np.asarray(result[0], dtype=np.float64).reshape(-1)
        if values.shape != (2,) or not np.isfinite(values).all():
            raise ServingContractError("Binary ONNX output must contain two finite probabilities.")
        if (values < 0).any() or (values > 1).any() or not math.isclose(
            float(values.sum()), 1.0, rel_tol=0.0, abs_tol=1e-5
        ):
            raise ServingContractError("Binary probabilities must be in [0,1] and sum to one.")
    except ServingContractError:
        raise
    except Exception as exc:
        raise ServingContractError(f"ONNX inference failed: {type(exc).__name__}.") from exc
    return {
        contracts[market][0]: float(values[0]),
        contracts[market][1]: float(values[1]),
        "model_family": "onnx",
        "market": market,
        "feature_set": FEATURE_SET,
        "feature_set_version": FEATURE_SET_VERSION,
        "artifact_sha256": actual_hash,
        "inference_latency_ms": round((time.perf_counter() - started) * 1000.0, 3),
        "inference_status": "success",
    }
