import sys
import unittest
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from kfi.competition import (
    build_competition_table, build_team_match_history,
    completed_matches, team_form_summary,
)


class CompetitionIntelligenceTests(unittest.TestCase):
    def setUp(self):
        self.matches = pd.DataFrame([
            {"fixture_id": 1, "date": "2026-08-01T15:00:00Z", "status": "FT",
             "home_team": "Arsenal", "away_team": "Chelsea", "home_goals": 2, "away_goals": 0},
            {"fixture_id": 2, "date": "2026-08-08T15:00:00Z", "status": "FT",
             "home_team": "Chelsea", "away_team": "Arsenal", "home_goals": 1, "away_goals": 1},
            {"fixture_id": 3, "date": "2026-08-15T15:00:00Z", "status": "FT",
             "home_team": "Arsenal", "away_team": "Liverpool", "home_goals": 0, "away_goals": 1},
            {"fixture_id": 4, "date": "2026-08-22T15:00:00Z", "status": "NS",
             "home_team": "Arsenal", "away_team": "Chelsea", "home_goals": None, "away_goals": None},
        ])

    def test_completed_matches_excludes_unplayed_fixtures(self):
        self.assertEqual(len(completed_matches(self.matches)), 3)

    def test_competition_table_calculates_points_and_goal_difference(self):
        table = build_competition_table(self.matches).set_index("Team")
        self.assertEqual(int(table.loc["Arsenal", "Pts"]), 4)
        self.assertEqual(int(table.loc["Arsenal", "GD"]), 1)
        self.assertEqual(int(table.loc["Liverpool", "Pts"]), 3)

    def test_team_history_is_team_relative_and_newest_first(self):
        history = build_team_match_history(self.matches, "Arsenal")
        self.assertEqual(len(history), 3)
        self.assertEqual(history.iloc[0]["Result"], "L")
        self.assertEqual(history.iloc[0]["Venue"], "Home")
        self.assertEqual(history.iloc[0]["Opponent"], "Liverpool")

    def test_form_summary_uses_available_sample_without_fabricating_matches(self):
        history = build_team_match_history(self.matches, "Arsenal")
        summary = team_form_summary(history)
        self.assertEqual(summary.iloc[0]["Matches"], 3)
        self.assertEqual(summary.iloc[0]["Wins"], 1)
        self.assertEqual(summary.iloc[0]["Draws"], 1)
        self.assertEqual(summary.iloc[0]["Losses"], 1)
        self.assertEqual(summary.iloc[1]["Matches"], 3)


if __name__ == "__main__":
    unittest.main()
