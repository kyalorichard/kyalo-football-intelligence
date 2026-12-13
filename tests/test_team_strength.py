import sys
import unittest
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from kfi.team_strength import build_team_strength_table


class TeamStrengthTests(unittest.TestCase):
    def setUp(self):
        rows = []
        for i in range(12):
            rows.append({
                "fixture_id": i + 1,
                "date": (pd.Timestamp("2026-01-01", tz="UTC") + pd.Timedelta(days=7*i)),
                "status": "FT",
                "home_team": "Alpha" if i % 2 == 0 else "Beta",
                "away_team": "Beta" if i % 2 == 0 else "Alpha",
                "home_goals": 3 if i % 2 == 0 else 0,
                "away_goals": 0 if i % 2 == 0 else 1,
            })
        rows.append({
            "fixture_id": 99, "date": "2027-01-01T15:00:00Z", "status": "NS",
            "home_team": "Alpha", "away_team": "Beta",
            "home_goals": None, "away_goals": None,
        })
        self.fixtures = pd.DataFrame(rows)

    def test_strength_table_uses_completed_matches_only(self):
        table = build_team_strength_table(self.fixtures)
        self.assertEqual(set(table["Team"]), {"Alpha", "Beta"})
        self.assertTrue((table["Matches"] == 12).all())

    def test_elo_ratings_are_deterministic_and_order_independent(self):
        first = build_team_strength_table(self.fixtures).set_index("Team")["Elo rating"].sort_index()
        second = build_team_strength_table(self.fixtures.iloc[::-1]).set_index("Team")["Elo rating"].sort_index()
        pd.testing.assert_series_equal(first, second)

    def test_attack_and_defence_indices_are_positive(self):
        table = build_team_strength_table(self.fixtures)
        self.assertTrue((table["Attack strength"] > 0).all())
        self.assertTrue((table["Defence strength"] > 0).all())
        self.assertTrue((table["Strength index"] > 0).all())

    def test_uncertainty_bounds_order_correctly(self):
        table = build_team_strength_table(self.fixtures)
        self.assertTrue((table["Attack 95% low"] <= table["Attack 95% high"]).all())
        self.assertTrue((table["Defence 95% low"] <= table["Defence 95% high"]).all())

    def test_low_sample_is_labelled(self):
        table = build_team_strength_table(self.fixtures.iloc[:4])
        self.assertTrue((table["Sample status"] == "Limited sample").all())

    def test_empty_input_returns_schema(self):
        table = build_team_strength_table(pd.DataFrame())
        self.assertIn("Elo rating", table.columns)
        self.assertTrue(table.empty)


if __name__ == "__main__":
    unittest.main()
