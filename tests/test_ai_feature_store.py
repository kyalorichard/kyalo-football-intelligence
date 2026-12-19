import sys
import unittest
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from kfi.ai_intelligence import (
    build_feature_dataset_hash,
    build_feature_snapshot_records,
)


class FeatureSnapshotGenerationTests(unittest.TestCase):
    def setUp(self):
        self.fixtures = pd.DataFrame([
            {"fixture_id": 1, "date": "2026-01-01T12:00:00Z",
             "home_id": 10, "away_id": 20, "home_goals": 2, "away_goals": 0},
            {"fixture_id": 2, "date": "2026-01-02T12:00:00Z",
             "home_id": 20, "away_id": 30, "home_goals": 1, "away_goals": 1},
            {"fixture_id": 3, "date": "2026-01-03T12:00:00Z",
             "home_id": 10, "away_id": 30, "home_goals": 0, "away_goals": 0},
        ])

    def test_snapshots_use_only_prior_completed_fixtures(self):
        snapshots = build_feature_snapshot_records(
            self.fixtures, minimum_history=2,
            computed_at="2026-01-03T11:00:00Z",
        )
        self.assertEqual(len(snapshots), 1)
        snapshot = snapshots[0]
        self.assertEqual(snapshot["entity_id"], "3")
        self.assertEqual(snapshot["feature_set"], "team-form-pre-match")
        self.assertEqual(snapshot["values"]["home_scored_avg"], 2.0)
        self.assertEqual(snapshot["values"]["away_scored_avg"], 1.0)
        self.assertEqual(snapshot["as_of"], snapshot["kickoff_at"])
        self.assertEqual(snapshot["source_refs"], [])
        self.assertEqual(len(snapshot["snapshot_hash"]), 64)

    def test_snapshot_hash_is_reproducible_with_fixed_computation_time(self):
        first = build_feature_snapshot_records(
            self.fixtures, minimum_history=2,
            computed_at="2026-01-03T11:00:00Z",
        )
        second = build_feature_snapshot_records(
            self.fixtures, minimum_history=2,
            computed_at="2026-01-03T11:00:00Z",
        )
        self.assertEqual(first[0]["snapshot_hash"], second[0]["snapshot_hash"])

    def test_feature_dataset_hash_is_order_independent(self):
        first = build_feature_dataset_hash(self.fixtures)
        second = build_feature_dataset_hash(self.fixtures.sample(frac=1, random_state=7))
        self.assertEqual(first, second)

    def test_empty_or_incomplete_data_returns_no_snapshots(self):
        self.assertEqual(build_feature_snapshot_records(pd.DataFrame()), [])
        self.assertEqual(
            build_feature_snapshot_records(self.fixtures.drop(columns=["fixture_id"])), []
        )


if __name__ == "__main__":
    unittest.main()
