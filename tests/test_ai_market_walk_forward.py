import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from kfi.ai_intelligence import (
    evaluate_market_season_holdout,
    evaluate_market_walk_forward,
)


def fake_market_scores(train, test):
    return {
        "target_1x2": {
            "status": "research_only", "train_rows": len(train),
            "holdout_rows": len(test), "accuracy": 0.5,
            "log_loss": 1.0, "brier_score": 0.2,
            "calibration_bins": [], "promotion_eligible": False,
        }
    }


class MarketWalkForwardTests(unittest.TestCase):
    def setUp(self):
        rows = []
        for day in range(40):
            season = f"season-{day // 10 + 1}"
            for match in range(2):
                index = day * 2 + match
                rows.append({
                    "fixture_id": index + 1,
                    "date": pd.Timestamp("2023-01-01T12:00:00Z") + pd.Timedelta(days=day),
                    "season": season,
                    "home_id": 10 if index % 2 == 0 else 20,
                    "away_id": 20 if index % 2 == 0 else 10,
                    "home_goals": index % 3,
                    "away_goals": (index + 1) % 2,
                })
        self.fixtures = pd.DataFrame(rows)

    @patch("kfi.ai_intelligence._score_market_fold", side_effect=fake_market_scores)
    def test_walk_forward_folds_are_strictly_chronological(self, _score):
        result = evaluate_market_walk_forward(
            self.fixtures, minimum_train_rows=20,
            test_window=5, step_size=5, max_folds=3,
        )
        self.assertEqual(result["status"], "research_only")
        self.assertEqual(result["fold_count"], 3)
        for fold in result["folds"]:
            self.assertLess(fold["train_end"], fold["holdout_start"])
            self.assertFalse(fold["promotion_eligible"])
            self.assertIn("target_1x2", fold["markets"])

    @patch("kfi.ai_intelligence._score_market_fold", side_effect=fake_market_scores)
    def test_season_holdout_trains_only_on_earlier_seasons(self, _score):
        result = evaluate_market_season_holdout(
            self.fixtures, minimum_train_rows=20, minimum_test_rows=10,
        )
        self.assertEqual(result["evaluation"], "season_holdout")
        valid = [fold for fold in result["folds"] if fold["status"] == "research_only"]
        self.assertTrue(valid)
        for fold in valid:
            self.assertLess(fold["train_end"], fold["holdout_start"])
            self.assertFalse(fold["promotion_eligible"])

    def test_season_holdout_requires_explicit_season_column(self):
        result = evaluate_market_season_holdout(
            self.fixtures.drop(columns=["season"])
        )
        self.assertEqual(result["status"], "season_column_missing")

    def test_invalid_walk_forward_parameters_are_rejected(self):
        with self.assertRaises(ValueError):
            evaluate_market_walk_forward(self.fixtures, test_window=1)


if __name__ == "__main__":
    unittest.main()
