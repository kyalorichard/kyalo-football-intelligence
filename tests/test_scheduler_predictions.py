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



class SchedulerTimezoneTests(unittest.TestCase):
    def test_pipeline_date_uses_configured_timezone_near_utc_midnight(self):
        from datetime import datetime, timezone

        instant = datetime(2026, 12, 13, 22, 30, tzinfo=timezone.utc)
        self.assertEqual(
            scheduler._pipeline_today("Africa/Nairobi", instant).isoformat(),
            "2026-12-14",
        )
        self.assertEqual(
            scheduler._pipeline_today("UTC", instant).isoformat(),
            "2026-12-13",
        )

    def test_pipeline_date_rejects_invalid_timezone(self):
        with self.assertRaisesRegex(ValueError, "Invalid DEFAULT_TIMEZONE"):
            scheduler._pipeline_today("Not/A_Timezone")
