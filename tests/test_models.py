import unittest
import sys
from pathlib import Path
import pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from kfi.models import predict_match, team_goal_rates, walk_forward_backtest


class ModelTests(unittest.TestCase):
    def setUp(self):
        self.history = pd.DataFrame([
            {"fixture_id": i, "league_id": 1, "home_id": 10 if i % 2 else 20,
             "away_id": 20 if i % 2 else 10, "home_goals": 2 if i % 3 else 1,
             "away_goals": 1 if i % 4 else 0, "status": "FT"}
            for i in range(1, 81)
        ])
        self.fixture = {"fixture_id": 999, "home_id": 10, "away_id": 20}

    def test_goal_rates_positive(self):
        home, away = team_goal_rates(self.history, 10, 20)
        self.assertGreater(home, 0)
        self.assertGreater(away, 0)

    def test_outcome_probabilities_sum_to_one(self):
        result = predict_match(self.fixture, self.history)
        self.assertAlmostEqual(result["home_win"] + result["draw"] + result["away_win"], 1.0, places=7)

    def test_double_chance_consistency(self):
        result = predict_match(self.fixture, self.history)
        self.assertAlmostEqual(result["home_or_draw"], result["home_win"] + result["draw"])
        self.assertAlmostEqual(result["home_or_away"], result["home_win"] + result["away_win"])

    def test_count_markets_are_withheld_without_data(self):
        result = predict_match(self.fixture, self.history, pd.DataFrame())
        self.assertIsNone(result["expected_corners"])
        self.assertIsNone(result["yellow_over_3_5"])


if __name__ == "__main__":
    unittest.main()
