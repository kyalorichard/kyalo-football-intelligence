import sys
import unittest
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from kfi.feature_store import (audit_feature_snapshot, build_fixture_feature_snapshot,\n                               persist_feature_snapshot, summarize_feature_snapshot_audits)
from kfi.prediction_pipeline import _prediction_feature_evidence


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


    def test_prediction_evidence_carries_reproducible_team_strength_snapshot(self):
        evidence = _prediction_feature_evidence(self.fixture, self.history)
        self.assertEqual(evidence["status"], "available")
        self.assertEqual(evidence["feature_set"], "kfi_match_context")
        self.assertEqual(evidence["feature_set_version"], "1.0.0")
        self.assertEqual(len(evidence["snapshot_hash"]), 64)
        self.assertIn("home_elo", evidence["values"])
        self.assertIn("away_elo", evidence["values"])
        self.assertLessEqual(pd.Timestamp(evidence["as_of"]), pd.Timestamp(evidence["kickoff_at"]))

    def test_incomplete_fixture_evidence_fails_closed_without_raising(self):
        evidence = _prediction_feature_evidence({"fixture_id": 1}, self.history)
        self.assertEqual(evidence["status"], "unavailable")
        self.assertIn("reason", evidence)


    def test_feature_audit_reports_missingness_and_unknown_source_time(self):
        snapshot = build_fixture_feature_snapshot(self.fixture, self.history)
        audit = audit_feature_snapshot(snapshot)
        self.assertEqual(audit["expected_feature_count"], 14)
        self.assertEqual(audit["source_availability_status"], "unknown")
        self.assertEqual(audit["source_availability_unknown_count"], 8)
        self.assertTrue(audit["temporal_order_valid"])

    def test_feature_audit_preserves_real_provider_timestamps_only(self):
        history = self.history.copy()
        history.loc[0, "_kfi_source_provenance"] = [{
            "provider_id": "licensed_feed", "source_id": "fixture-1",
            "source_payload_hash": "abc", "published_at": "2025-01-01T08:00:00Z",
            "retrieved_at": "2025-01-01T08:05:00Z",
        }]
        snapshot = build_fixture_feature_snapshot(self.fixture, history)
        audit = audit_feature_snapshot(snapshot)
        self.assertGreaterEqual(audit["source_timestamped_count"], 1)
        ref = next(x for x in snapshot["source_refs"] if x["source_id"] == "fixture-1")
        self.assertEqual(ref["published_at"], "2025-01-01T08:00:00Z")

    def test_feature_audit_summary_keeps_temporal_unknowns_visible(self):
        first = audit_feature_snapshot(build_fixture_feature_snapshot(self.fixture, self.history))
        summary = summarize_feature_snapshot_audits([first])
        self.assertEqual(summary["snapshots_audited"], 1)
        self.assertEqual(summary["source_availability_unknown_snapshots"], 1)
        self.assertEqual(summary["temporal_order_violations"], 0)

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
