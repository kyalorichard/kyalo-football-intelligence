import unittest
from kfi.provider import normalize_fixture


class ProviderNormalizationTests(unittest.TestCase):
    def test_normalize_fixture_preserves_team_and_competition_branding(self):
        raw = {
            "fixture": {
                "id": 123,
                "date": "2026-12-13T15:00:00+00:00",
                "status": {"short": "NS"},
                "venue": {"name": "Example Stadium"},
            },
            "league": {
                "id": 39, "name": "Premier League", "country": "England",
                "season": 2026, "logo": "https://media.api-sports.io/football/leagues/39.png",
                "flag": "https://media.api-sports.io/flags/gb.svg",
            },
            "teams": {
                "home": {"id": 1, "name": "Home FC", "logo": "https://media.api-sports.io/football/teams/1.png"},
                "away": {"id": 2, "name": "Away FC", "logo": "https://media.api-sports.io/football/teams/2.png"},
            },
            "goals": {"home": None, "away": None},
        }
        row = normalize_fixture(raw)
        self.assertEqual(row["home_logo"], raw["teams"]["home"]["logo"])
        self.assertEqual(row["away_logo"], raw["teams"]["away"]["logo"])
        self.assertEqual(row["league_logo"], raw["league"]["logo"])
        self.assertEqual(row["country_flag"], raw["league"]["flag"])
        self.assertEqual(row["venue"], "Example Stadium")

    def test_normalize_fixture_tolerates_missing_optional_branding(self):
        raw = {
            "fixture": {"id": 456, "date": "2026-12-14T15:00:00+00:00", "status": {"short": "NS"}},
            "league": {"id": 140, "name": "Competition", "country": "Country", "season": 2026},
            "teams": {
                "home": {"id": 10, "name": "Home"},
                "away": {"id": 20, "name": "Away"},
            },
            "goals": {},
        }
        row = normalize_fixture(raw)
        self.assertIsNone(row["home_logo"])
        self.assertIsNone(row["away_logo"])
        self.assertIsNone(row["league_logo"])
        self.assertIsNone(row["country_flag"])
        self.assertIsNone(row["venue"])


if __name__ == "__main__":
    unittest.main()
