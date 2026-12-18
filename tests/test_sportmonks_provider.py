import unittest

from kfi.providers import SportmonksClient


def sample_fixture(state="1st Half"):
    return {
        "id": 987654,
        "starting_at": "2026-12-18 10:00:00",
        "state_id": 2,
        "state": {"name": state},
        "league_id": 501,
        "league": {"name": "Test League", "country": {"name": "Testland"}},
        "season": {"name": "2026/2027"},
        "participants": [
            {"id": 11, "name": "Home FC", "meta": {"location": "home"}},
            {"id": 22, "name": "Away FC", "meta": {"location": "away"}},
        ],
        "scores": [
            {"description": "CURRENT", "score": {"participant": "home", "goals": 2}},
            {"description": "CURRENT", "score": {"participant": "away", "goals": 1}},
        ],
        "periods": [{"minutes": 37}],
        "events": [],
        "venue": {"name": "Test Ground"},
    }


class SportmonksProviderTests(unittest.TestCase):
    def test_normalises_live_fixture_and_scores(self):
        row = SportmonksClient._normalise(sample_fixture())
        self.assertEqual(row["status"], "1H")
        self.assertEqual(row["home_team"], "Home FC")
        self.assertEqual(row["away_team"], "Away FC")
        self.assertEqual(row["home_goals"], 2)
        self.assertEqual(row["away_goals"], 1)
        self.assertEqual(row["live_minute"], 37)
        self.assertTrue(row["match_key"])
        self.assertEqual(row["source_fixture_id"], 987654)

    def test_maps_terminal_and_break_states(self):
        self.assertEqual(SportmonksClient._status({"name": "Half Time"}), "HT")
        self.assertEqual(SportmonksClient._status({"name": "2nd Half"}), "2H")
        self.assertEqual(SportmonksClient._status({"name": "Finished"}), "FT")
        self.assertEqual(SportmonksClient._status({"name": "Postponed"}), "PST")

    def test_maps_inplay_state_to_live(self):
        self.assertEqual(SportmonksClient._status({"name": "In Progress"}), "LIVE")


if __name__ == "__main__":
    unittest.main()
