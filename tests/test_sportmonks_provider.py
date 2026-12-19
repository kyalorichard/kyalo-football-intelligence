import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from kfi.providers import SportmonksClient
from kfi.ingest import _merge_fixture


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
        self.assertEqual(SportmonksClient._status({"name": "Unexpected provider state"}), "UNK")

    def test_live_snapshot_supersedes_scheduled_snapshot(self):
        scheduled = {"fixture_id": 1, "match_key": "same", "kickoff_precision": "datetime",
                     "status": "NS", "home_goals": None, "away_goals": None}
        live = {"fixture_id": 2, "match_key": "same", "kickoff_precision": "datetime",
                "status": "1H", "home_goals": 1, "away_goals": 0}
        merged = _merge_fixture(scheduled, live)
        self.assertEqual(merged["status"], "1H")
        self.assertEqual(merged["home_goals"], 1)
        self.assertEqual(merged["away_goals"], 0)

    def test_scheduled_snapshot_does_not_revert_existing_live_snapshot(self):
        live = {"fixture_id": 1, "match_key": "same", "kickoff_precision": "datetime",
                "status": "2H", "home_goals": 2, "away_goals": 1}
        scheduled = {"fixture_id": 2, "match_key": "same", "kickoff_precision": "datetime",
                     "status": "NS", "home_goals": None, "away_goals": None}
        merged = _merge_fixture(live, scheduled)
        self.assertEqual(merged["status"], "2H")
        self.assertEqual(merged["home_goals"], 2)
        self.assertEqual(merged["away_goals"], 1)


if __name__ == "__main__":
    unittest.main()
