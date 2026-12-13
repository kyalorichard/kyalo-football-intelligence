import sys
import unittest
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from kfi.team_performance import (
    team_match_rows, team_performance_table, team_venue_performance,
    compare_team_performance,
)


class TeamPerformanceTests(unittest.TestCase):
    def setUp(self):
        self.fixtures = pd.DataFrame([
            {"fixture_id": 1, "date": "2026-08-01T15:00:00Z", "status": "FT",
             "home_team": "Alpha", "away_team": "Beta", "home_goals": 2, "away_goals": 0},
            {"fixture_id": 2, "date": "2026-08-08T15:00:00Z", "status": "FT",
             "home_team": "Beta", "away_team": "Alpha", "home_goals": 1, "away_goals": 1},
            {"fixture_id": 3, "date": "2026-08-15T15:00:00Z", "status": "FT",
             "home_team": "Alpha", "away_team": "Gamma", "home_goals": 0, "away_goals": 1},
            {"fixture_id": 4, "date": "2026-08-22T15:00:00Z", "status": "FT",
             "home_team": "Gamma", "away_team": "Alpha", "home_goals": 0, "away_goals": 2},
            {"fixture_id": 5, "date": "2026-08-29T15:00:00Z", "status": "FT",
             "home_team": "Beta", "away_team": "Gamma", "home_goals": 0, "away_goals": 0},
            {"fixture_id": 6, "date": "2026-09-05T15:00:00Z", "status": "NS",
             "home_team": "Alpha", "away_team": "Beta", "home_goals": None, "away_goals": None},
        ])

    def test_match_rows_expand_two_team_observations_per_completed_fixture(self):
        rows = team_match_rows(self.fixtures)
        self.assertEqual(len(rows), 10)
        self.assertEqual(set(rows["Venue"]), {"Home", "Away"})

    def test_performance_table_calculates_attack_defence_and_wilson_interval(self):
        table = team_performance_table(self.fixtures, min_matches=3).set_index("Team")
        alpha = table.loc["Alpha"]
        self.assertEqual(int(alpha["Matches"]), 4)
        self.assertAlmostEqual(float(alpha["Points per match"]), 1.75)
        self.assertGreater(float(alpha["Win rate 95% high"]), float(alpha["Win rate 95% low"]))
        self.assertIsNotNone(alpha["Attack index"])
        self.assertEqual(alpha["Sample status"], "Eligible")

    def test_minimum_sample_withholds_rank_for_small_samples(self):
        table = team_performance_table(self.fixtures, min_matches=5).set_index("Team")
        self.assertEqual(table.loc["Alpha", "Sample status"], "Insufficient sample")
        self.assertTrue(pd.isna(table.loc["Alpha", "Performance rank"]))

    def test_home_away_profiles_are_separated(self):
        table = team_venue_performance(self.fixtures, min_matches=2)
        alpha = table[table["Team"] == "Alpha"].set_index("Venue")
        self.assertEqual(int(alpha.loc["Home", "Matches"]), 2)
        self.assertEqual(int(alpha.loc["Away", "Matches"]), 2)

    def test_team_comparison_returns_only_requested_teams(self):
        table = compare_team_performance(self.fixtures, ["Alpha", "Gamma"])
        self.assertEqual(set(table["Team"]), {"Alpha", "Gamma"})

    def test_unplayed_fixtures_do_not_enter_analytics(self):
        rows = team_match_rows(self.fixtures)
        self.assertNotIn("NS", rows.columns)
        self.assertEqual(rows["Team"].value_counts().sum(), 10)


if __name__ == "__main__":
    unittest.main()
