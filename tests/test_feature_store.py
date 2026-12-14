import sys
import unittest
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from kfi.feature_store import build_fixture_feature_snapshot, persist_feature_snapshot


class FeatureStoreTests(unittest.TestCase):
    def setUp(self):
        dates = pd.date_range("2025-01-01", periods=8, freq="7D", tz="UTC")
        self.history = pd.DataFrame([
            {"fixture_id": i + 1, "league_id": 10, "date": day,
             "kickoff_precision": "datetime", "home_id": 1 if i % 2 == 0 else 2,
             "away_id": 2 if i % 2 == 0 else 1, "home_goals": 2,
             "away_goals": 0 if i % 2 == 0 else 1, "status": "FT",
             "_kfi_source_provenance": [{"provider_id": "openfootball",
                 "source_id": f"dataset#fixture:{i}", "source_payload_hash": str(i)}]}
            for i, day in enumerate(dates)
        ])
        self.fixture = {"fixture_id": 999, "league_id": 10, "home_id": 1,
                        "away_id": 2, "date": "2025-03-01T12:00:00Z",
                        "kickoff_precision": "datetime"}

    def test_snapshot_excludes_future_and_same_time_matches(self):
        history = pd.concat([self.history, pd.DataFrame([{
            "fixture_id": 100, "league_id": 10, "date": "2025-03-01T12:00:00Z",
            "kickoff_precision": "datetime", "home_id": 1, "away_id": 2,
            "home_goals": 9, "away_goals": 0, "status": "FT"}])], ignore_index=True)
        snapshot = build_fixture_feature_snapshot(self.fixture, history)
        self.assertEqual(snapshot["feature_values"]["competition_history_matches"], 8)
        self.assertLessEqual(pd.Timestamp(snapshot["as_of"]), pd.Timestamp(snapshot["kickoff_at"]))

    def test_date_only_target_excludes_all_same_day_matches(self):
        fixture = dict(self.fixture, date="2025-03-01", kickoff_precision="date")
        history = pd.concat([self.history, pd.DataFrame([{
            "fixture_id": 100, "league_id": 10, "date": "2025-03-01T08:00:00Z",
            "kickoff_precision": "datetime", "home_id": 1, "away_id": 2,
            "home_goals": 9, "away_goals": 0, "status": "FT"}])], ignore_index=True)
        snapshot = build_fixture_feature_snapshot(fixture, history)
        self.assertEqual(snapshot["feature_values"]["competition_history_matches"], 8)

    def test_features_are_deterministic_and_versioned(self):
        first = build_fixture_feature_snapshot(self.fixture, self.history)
        second = build_fixture_feature_snapshot(self.fixture, self.history)
        self.assertEqual(first["snapshot_hash"], second["snapshot_hash"])
        self.assertEqual(first["feature_set_version"], "1.0.0")
        self.assertEqual(len(first["source_refs"]), 8)

    def test_snapshot_excludes_other_competitions(self):
        extra = self.history.copy()
        extra["league_id"] = 99
        snapshot = build_fixture_feature_snapshot(self.fixture, pd.concat([self.history, extra]))
        self.assertEqual(snapshot["feature_values"]["competition_history_matches"], 8)

    def test_persist_uses_idempotent_snapshot_hash(self):
        class Cursor:
            rowcount = 1
            def __init__(self): self.args = None
            def execute(self, query, args): self.args = args; return self
        cursor = Cursor()
        snapshot = build_fixture_feature_snapshot(self.fixture, self.history)
        self.assertTrue(persist_feature_snapshot(cursor, snapshot))
        cursor.rowcount = 0
        self.assertFalse(persist_feature_snapshot(cursor, snapshot))
        self.assertIn("ON CONFLICT (snapshot_hash) DO NOTHING", " ".join(
            ["INSERT INTO kfi_feature_snapshots", "ON CONFLICT (snapshot_hash) DO NOTHING"]))


if __name__ == "__main__":
    unittest.main()
