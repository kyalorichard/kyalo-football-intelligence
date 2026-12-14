import sys
import unittest
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from kfi.ai_intelligence import build_market_experiment_records


class MarketExperimentRecordTests(unittest.TestCase):
    def setUp(self):
        self.fixtures = pd.DataFrame([
            {
                "fixture_id": index + 1,
                "date": pd.Timestamp("2025-01-01T12:00:00Z") + pd.Timedelta(days=index),
                "home_id": 10 if index % 2 == 0 else 20,
                "away_id": 20 if index % 2 == 0 else 10,
                "home_goals": index % 3,
                "away_goals": (index + 1) % 2,
            }
            for index in range(30)
        ])
        self.evaluation = {
            "status": "research_only",
            "model_version": "kfi-hist-gradient-markets-exp-v1",
            "train_start": "2025-01-09T12:00:00+00:00",
            "train_end": "2025-01-24T12:00:00+00:00",
            "holdout_start": "2025-01-25T12:00:00+00:00",
            "holdout_end": "2025-01-30T12:00:00+00:00",
            "markets": {
                "target_1x2": {
                    "status": "research_only", "train_rows": 16, "holdout_rows": 6,
                    "accuracy": 0.5, "log_loss": 1.02, "brier_score": 0.21,
                    "promotion_eligible": False,
                },
                "target_over_2_5": {"status": "insufficient_class_diversity"},
            },
        }

    def test_builds_completed_record_for_research_market_only(self):
        records = build_market_experiment_records(self.fixtures, self.evaluation)
        self.assertEqual(len(records), 1)
        record = records[0]
        self.assertEqual(record["market"], "target_1x2")
        self.assertEqual(record["status"], "completed")
        self.assertEqual(record["train_n"], 16)
        self.assertEqual(record["holdout_n"], 6)
        self.assertEqual(record["metrics"]["brier_score"], 0.21)
        self.assertFalse(record["promotion_eligible"])
        self.assertEqual(len(record["data_snapshot_hash"]), 64)
        self.assertEqual(len(record["feature_snapshot_hash"]), 64)

    def test_experiment_id_is_deterministic(self):
        first = build_market_experiment_records(self.fixtures, self.evaluation)
        second = build_market_experiment_records(self.fixtures, self.evaluation)
        self.assertEqual(first[0]["experiment_id"], second[0]["experiment_id"])

    def test_non_research_or_missing_evaluation_is_not_recorded(self):
        self.assertEqual(build_market_experiment_records(self.fixtures), [])
        failed = dict(self.evaluation, status="insufficient_data")
        self.assertEqual(build_market_experiment_records(self.fixtures, failed), [])

    def test_invalid_or_overlapping_windows_are_rejected(self):
        invalid = dict(self.evaluation, holdout_start="2025-01-20T12:00:00+00:00")
        with self.assertRaises(ValueError):
            build_market_experiment_records(self.fixtures, invalid)


if __name__ == "__main__":
    unittest.main()
