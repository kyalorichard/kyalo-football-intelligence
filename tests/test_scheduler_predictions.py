import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from kfi import scheduler


class PredictionSchedulerTests(unittest.TestCase):
    def test_prediction_stage_runs_and_returns_pipeline_report(self):
        expected = {
            "reconciled": 2,
            "predictions": {
                "generated": 4,
                "skipped_existing": 3,
                "skipped_history": 5,
                "skipped_invalid": 1,
                "model_version": "test-model",
            },
        }
        with patch.object(scheduler, "run_prediction_cycle", return_value=expected) as run:
            result = scheduler.run_prediction_stage()

        run.assert_called_once_with()
        self.assertEqual(result, expected)

    def test_prediction_stage_propagates_storage_or_model_errors(self):
        with patch.object(
            scheduler, "run_prediction_cycle",
            side_effect=RuntimeError("prediction storage unavailable"),
        ):
            with self.assertRaisesRegex(RuntimeError, "prediction storage unavailable"):
                scheduler.run_prediction_stage()


if __name__ == "__main__":
    unittest.main()
