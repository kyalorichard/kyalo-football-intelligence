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


class HistoricalTeamIntelligenceTests(unittest.TestCase):
    def setUp(self):
        from kfi.competition import build_historical_team_intelligence
        self.build = build_historical_team_intelligence
        rows = []
        for i in range(18):
            home, away = (("Alpha", "Beta") if i % 2 == 0 else ("Beta", "Alpha"))
            hg, ag = ((2, 0) if i % 3 else (1, 1))
            rows.append({
                "fixture_id": i + 1,
                "date": (pd.Timestamp("2026-01-01", tz="UTC") + pd.Timedelta(days=7*i)).isoformat(),
                "status": "FT", "home_team": home, "away_team": away,
                "home_goals": hg, "away_goals": ag,
            })
        rows.append({
            "fixture_id": 99, "date": "2026-06-01T15:00:00Z", "status": "NS",
            "home_team": "Alpha", "away_team": "Beta",
            "home_goals": None, "away_goals": None,
        })
        self.fixtures = pd.DataFrame(rows)

    def test_returns_requested_form_windows_and_venue_splits(self):
        result = self.build(self.fixtures, "Alpha", "Beta")
        self.assertEqual(set(result["home_team"]["form"]), {5, 10, 15})
        self.assertEqual(result["home_team"]["form"][5]["matches"], 5)
        self.assertGreaterEqual(result["home_team"]["home_form"]["matches"], 1)
        self.assertGreaterEqual(result["away_team"]["away_form"]["matches"], 1)

    def test_head_to_head_is_team_relative_and_excludes_unplayed_matches(self):
        result = self.build(self.fixtures, "Alpha", "Beta")
        h2h = result["head_to_head"]
        self.assertEqual(h2h["matches_available"], 18)
        self.assertEqual(len(h2h["recent_matches"]), 10)
        self.assertEqual(
            h2h["home_team_wins"] + h2h["draws"] + h2h["away_team_wins"], 10
        )

    def test_standings_include_points_and_rank_context(self):
        result = self.build(self.fixtures, "Alpha", "Beta")
        self.assertEqual(result["home_team"]["league_position"], 1)
        self.assertEqual(result["away_team"]["league_position"], 2)
        self.assertIn("Pts", result["standings"][0])

    def test_invalid_windows_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "positive match counts"):
            self.build(self.fixtures, "Alpha", "Beta", windows=(5, 0))

    def test_empty_history_returns_explicit_insufficient_context(self):
        result = self.build(pd.DataFrame(), "Alpha", "Beta")
        self.assertEqual(result["source_matches"], 0)
        self.assertEqual(result["home_team"]["form"][5]["matches"], 0)
        self.assertIsNone(result["home_team"]["league_position"])
