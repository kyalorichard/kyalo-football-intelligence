import unittest

import numpy as np
import pandas as pd

from api.scripts.train_export_onnx_candidates import (
    MARKETS,
    probability_metrics,
    split_chronologically,
    build_baseline_experiment,
)


class OnnxCandidateTrainingTests(unittest.TestCase):
    def test_binary_market_contracts_put_positive_outcome_first(self):
        self.assertEqual(MARKETS["totals"][1:], (["over_2_5", "under_2_5"], [0, 1]))
        self.assertEqual(MARKETS["btts"][1:], (["yes", "no"], [0, 1]))

    def test_probability_metrics_report_perfect_predictions(self):
        y = np.asarray([0, 1, 2, 0, 1, 2])
        probabilities = np.eye(3)[y]
        metrics = probability_metrics(y, probabilities, [0, 1, 2])
        self.assertEqual(metrics["n"], 6)
        self.assertAlmostEqual(metrics["brier_score"], 0.0)
        self.assertAlmostEqual(metrics["ece"], 0.0)
        self.assertLess(metrics["log_loss"], 1e-6)

    def test_chronological_windows_do_not_overlap(self):
        dates = pd.date_range("2025-01-01", periods=20, freq="D", tz="UTC")
        frame = pd.DataFrame({
            "date": np.repeat(dates, 10),
            "target": np.tile([0, 1, 2, 0, 1, 2, 0, 1, 2, 0], len(dates)),
        })
        train, calibration, test = split_chronologically(
            frame, minimum_train=50, minimum_calibration=20, minimum_test=20
        )
        self.assertLess(train.date.max(), calibration.date.min())
        self.assertLess(calibration.date.max(), test.date.min())
        self.assertGreaterEqual(len(train), 50)
        self.assertGreaterEqual(len(calibration), 20)
        self.assertGreaterEqual(len(test), 20)


if __name__ == "__main__":
    unittest.main()

    def test_baseline_comparison_uses_only_strictly_prior_fixtures(self):
        from unittest.mock import patch

        dates = pd.date_range("2025-01-01", periods=5, freq="D", tz="UTC")
        fixtures = pd.DataFrame({
            "fixture_id": [str(i) for i in range(5)],
            "date": dates,
            "home_id": [1, 2, 1, 2, 1],
            "away_id": [2, 1, 2, 1, 2],
            "home_goals": [1, 2, 0, 1, 2],
            "away_goals": [0, 1, 1, 2, 1],
            "status": ["FT"] * 5,
        })
        train = pd.DataFrame({"fixture_id": ["0"], "date": dates[:1]})
        calibration = pd.DataFrame({"fixture_id": ["1"], "date": dates[1:2]})
        test = pd.DataFrame({
            "fixture_id": ["2", "3", "4"],
            "date": dates[2:],
            "target_1x2": [0, 1, 2],
        })

        def baseline_predict(fixture, history, _stats):
            self.assertLess(history["date"].max(), fixture["date"])
            return {"home_win": 0.6, "draw": 0.25, "away_win": 0.15}

        with patch("src.kfi.models.predict_match", side_effect=baseline_predict):
            result = build_baseline_experiment(
                fixtures, "1x2", train, calibration, test,
                "a" * 64, "b" * 64,
            )
        self.assertEqual(result["model_name"], "KFI_Baseline_Poisson")
        self.assertEqual(result["test_n"], 3)
        self.assertIn("brier_score", result["metrics"])
        self.assertIn("log_loss", result["metrics"])

