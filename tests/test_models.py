import unittest
import sys
from pathlib import Path
import pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from kfi.models import (predict_match, team_goal_rates, walk_forward_backtest,
                        calculate_elo_ratings)


class ModelTests(unittest.TestCase):
    def setUp(self):
        dates = pd.date_range("2025-01-01", periods=80, freq="7D", tz="UTC")
        self.history = pd.DataFrame([
            {"fixture_id": i, "league_id": 1, "date": dates[i-1],
             "home_id": 10 if i % 2 else 20, "away_id": 20 if i % 2 else 10,
             "home_goals": 2 if i % 3 else 1,
             "away_goals": 1 if i % 4 else 0, "status": "FT"}
            for i in range(1, 81)
        ])
        self.fixture = {"fixture_id": 999, "home_id": 10, "away_id": 20,
                        "date": pd.Timestamp("2027-01-01", tz="UTC")}

    def test_goal_rates_positive(self):
        home, away = team_goal_rates(self.history, 10, 20, as_of=self.fixture["date"])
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

    def test_elo_ratings_are_created_for_observed_teams(self):
        ratings = calculate_elo_ratings(self.history)
        self.assertIn(10, ratings)
        self.assertIn(20, ratings)
        self.assertTrue(all(1000 < value < 2000 for value in ratings.values()))

    def test_elo_ratings_use_chronological_results(self):
        ratings = calculate_elo_ratings(self.history)
        reversed_ratings = calculate_elo_ratings(self.history.iloc[::-1])
        self.assertNotEqual(ratings, reversed_ratings)

    def test_time_decay_changes_rates_when_recent_form_changes(self):
        changed = self.history.copy()
        changed.loc[changed.index[-5:], "home_goals"] = 5
        recent = team_goal_rates(changed, 10, 20, as_of=self.fixture["date"], half_life_days=60)
        long_term = team_goal_rates(changed, 10, 20, as_of=self.fixture["date"], half_life_days=5000)
        self.assertNotEqual(recent, long_term)


if __name__ == "__main__":
    unittest.main()
