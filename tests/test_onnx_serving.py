import hashlib

import numpy as np
import pytest

from kfi.onnx_serving import (
    ServingContractError,
    build_feature_vector,
    predict_with_fallback,
    run_onnx_1x2,
    validate_1x2_output,
)

INPUT = {
    "feature_set": "kfi_match_context",
    "feature_set_version": "1.0.0",
    "features": ["home_elo", "away_elo", "elo_difference"],
    "input_name": "features",
}
OUTPUT = {"output_name": "probabilities", "labels": ["home", "draw", "away"]}


def test_feature_vector_respects_registered_order_and_dtype():
    vector = build_feature_vector(
        {"home_elo": 1600, "away_elo": 1500, "elo_difference": 100}, INPUT
    )
    assert vector.dtype == np.float32
    assert vector.tolist() == [[1600.0, 1500.0, 100.0]]


@pytest.mark.parametrize("features", [
    {"home_elo": 1500, "away_elo": 1500},
    {"home_elo": 1500, "away_elo": 1500, "elo_difference": float("nan")},
])
def test_missing_or_nonfinite_features_fail_closed(features):
    with pytest.raises(ServingContractError):
        build_feature_vector(features, INPUT)


@pytest.mark.parametrize("values", [
    [0.4, 0.3, 0.2],
    [1.1, -0.1, 0.0],
    [0.4, float("nan"), 0.6],
    [0.5, 0.5],
])
def test_invalid_probability_outputs_are_rejected(values):
    with pytest.raises(ServingContractError):
        validate_1x2_output(values, OUTPUT)


def test_probability_labels_must_match_market_contract():
    with pytest.raises(ServingContractError):
        validate_1x2_output([0.5, 0.25, 0.25], {
            "output_name": "probabilities", "labels": ["draw", "home", "away"]
        })


class FakeTensor:
    def __init__(self, name, shape):
        self.name, self.shape = name, shape


class FakeSession:
    def __init__(self, artifact, providers):
        self.artifact = artifact
        self.providers = providers

    def get_inputs(self):
        return [FakeTensor("features", [1, 3])]

    def get_outputs(self):
        return [FakeTensor("probabilities", [1, 3])]

    def run(self, names, feeds):
        assert names == ["probabilities"]
        assert feeds["features"].shape == (1, 3)
        return [np.asarray([[0.55, 0.25, 0.20]], dtype=np.float32)]


class FakeRuntime:
    InferenceSession = FakeSession


def test_valid_onnx_contract_runs_and_returns_named_probabilities():
    artifact = b"test-model-bytes"
    result = run_onnx_1x2(
        artifact, hashlib.sha256(artifact).hexdigest(),
        {"home_elo": 1600, "away_elo": 1500, "elo_difference": 100},
        INPUT, OUTPUT, runtime=FakeRuntime,
    )
    assert result["home_win"] == pytest.approx(0.55)
    assert result["draw"] == pytest.approx(0.25)
    assert result["away_win"] == pytest.approx(0.20)
    assert result["inference_status"] == "success"


def test_hash_mismatch_fails_before_runtime():
    with pytest.raises(ServingContractError, match="SHA-256"):
        run_onnx_1x2(b"model", "0" * 64, {}, INPUT, OUTPUT, runtime=FakeRuntime)


def test_disabled_adapter_uses_baseline_without_loading_onnx():
    result = predict_with_fallback(lambda: {"home_win": 0.4}, enabled=False)
    assert result["serving_path"] == "baseline_disabled"
    assert result["home_win"] == 0.4


def test_adapter_error_falls_back_to_baseline():
    result = predict_with_fallback(
        lambda: {"home_win": 0.4},
        enabled=True,
        artifact=b"tampered",
        expected_sha256="0" * 64,
        features={},
        input_schema=INPUT,
        output_schema=OUTPUT,
        runtime=FakeRuntime,
    )
    assert result["serving_path"] == "baseline_fallback"
    assert result["fallback_reason"] == "ServingContractError"
    assert result["home_win"] == 0.4
