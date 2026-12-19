import hashlib
import unittest
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import numpy as np

from kfi.onnx_serving import (
    ServingContractError,
    build_feature_vector,
    predict_with_fallback,
    run_onnx_1x2,
    run_onnx_binary,
    validate_1x2_output,
)

INPUT = {
    "feature_set": "kfi_match_context",
    "feature_set_version": "1.0.0",
    "features": ["home_elo", "away_elo", "elo_difference"],
    "input_name": "features",
}
OUTPUT = {"output_name": "probabilities", "labels": ["home", "draw", "away"]}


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


class OnnxServingTests(unittest.TestCase):
    def test_feature_vector_respects_registered_order_and_dtype(self):
        vector = build_feature_vector(
            {"home_elo": 1600, "away_elo": 1500, "elo_difference": 100}, INPUT
        )
        self.assertEqual(vector.dtype, np.float32)
        self.assertEqual(vector.tolist(), [[1600.0, 1500.0, 100.0]])

    def test_missing_features_use_only_registered_finite_imputation_values(self):
        schema = {
            **INPUT,
            "imputation_values": {"home_elo": 1500, "away_elo": 1400, "elo_difference": 100},
        }
        vector = build_feature_vector(
            {"home_elo": 1550, "away_elo": 1400}, schema
        )
        self.assertEqual(vector.tolist(), [[1550.0, 1400.0, 100.0]])
        with self.assertRaises(ServingContractError):
            build_feature_vector(
                {"home_elo": 1550, "away_elo": 1400, "elo_difference": float("inf")},
                schema,
            )

    def test_missing_or_nonfinite_features_fail_closed(self):
        for features in (
            {"home_elo": 1500, "away_elo": 1500},
            {"home_elo": 1500, "away_elo": 1500, "elo_difference": float("nan")},
        ):
            with self.subTest(features=features), self.assertRaises(ServingContractError):
                build_feature_vector(features, INPUT)

    def test_invalid_probability_outputs_are_rejected(self):
        for values in ([0.4, 0.3, 0.2], [1.1, -0.1, 0.0],
                       [0.4, float("nan"), 0.6], [0.5, 0.5]):
            with self.subTest(values=values), self.assertRaises(ServingContractError):
                validate_1x2_output(values, OUTPUT)

    def test_probability_labels_must_match_market_contract(self):
        with self.assertRaises(ServingContractError):
            validate_1x2_output([0.5, 0.25, 0.25], {
                "output_name": "probabilities", "labels": ["draw", "home", "away"]
            })

    def test_valid_onnx_contract_runs_and_returns_named_probabilities(self):
        artifact = b"test-model-bytes"
        result = run_onnx_1x2(
            artifact, hashlib.sha256(artifact).hexdigest(),
            {"home_elo": 1600, "away_elo": 1500, "elo_difference": 100},
            INPUT, OUTPUT, runtime=FakeRuntime,
        )
        self.assertAlmostEqual(result["home_win"], 0.55, places=5)
        self.assertAlmostEqual(result["draw"], 0.25, places=5)
        self.assertAlmostEqual(result["away_win"], 0.20, places=5)
        self.assertEqual(result["inference_status"], "success")
        self.assertGreaterEqual(result["inference_latency_ms"], 0.0)

    def test_hash_mismatch_fails_before_runtime(self):
        with self.assertRaisesRegex(ServingContractError, "SHA-256"):
            run_onnx_1x2(b"model", "0" * 64, {}, INPUT, OUTPUT, runtime=FakeRuntime)

    def test_disabled_adapter_uses_baseline_without_loading_onnx(self):
        result = predict_with_fallback(lambda: {"home_win": 0.4}, enabled=False)
        self.assertEqual(result["serving_path"], "baseline_disabled")
        self.assertEqual(result["home_win"], 0.4)

    def test_adapter_error_falls_back_to_baseline(self):
        result = predict_with_fallback(
            lambda: {"home_win": 0.4}, enabled=True,
            artifact=b"tampered", expected_sha256="0" * 64,
            features={}, input_schema=INPUT, output_schema=OUTPUT,
            runtime=FakeRuntime,
        )
        self.assertEqual(result["serving_path"], "baseline_fallback")
        self.assertEqual(result["fallback_reason"], "ServingContractError")
        self.assertEqual(result["home_win"], 0.4)


    def test_totals_binary_adapter_validates_and_maps_output(self):
        class BinarySession(FakeSession):
            def get_outputs(self):
                return [FakeTensor("probabilities", [1, 2])]

            def run(self, names, feeds):
                return [np.asarray([[0.62, 0.38]], dtype=np.float32)]

        class BinaryRuntime:
            InferenceSession = BinarySession

        artifact = b"binary-model"
        result = run_onnx_binary(
            "totals", artifact, hashlib.sha256(artifact).hexdigest(),
            {"home_elo": 1600, "away_elo": 1500, "elo_difference": 100},
            INPUT, {"output_name": "probabilities",
                    "labels": ["over_2_5", "under_2_5"]},
            runtime=BinaryRuntime,
        )
        self.assertAlmostEqual(result["over_2_5"], 0.62, places=5)
        self.assertAlmostEqual(result["under_2_5"], 0.38, places=5)

    def test_btts_binary_adapter_rejects_wrong_output_order(self):
        artifact = b"binary-model"
        with self.assertRaises(ServingContractError):
            run_onnx_binary(
                "btts", artifact, hashlib.sha256(artifact).hexdigest(),
                {"home_elo": 1600, "away_elo": 1500, "elo_difference": 100},
                INPUT, {"output_name": "probabilities", "labels": ["no", "yes"]},
                runtime=FakeRuntime,
            )


if __name__ == "__main__":
    unittest.main()
