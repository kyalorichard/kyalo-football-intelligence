import tempfile
import unittest
from pathlib import Path
import sys

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from kfi import storage


class PredictionLedgerTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.original_path = storage.PREDICTIONS
        storage.PREDICTIONS = Path(self.temp_dir.name) / "prediction_ledger.csv"

    def tearDown(self):
        storage.PREDICTIONS = self.original_path
        self.temp_dir.cleanup()

    def record(self, prediction_id, fixture_id):
        return {
            "prediction_id": prediction_id,
            "fixture_id": fixture_id,
            "generated_at_utc": "2026-12-13T10:00:00+00:00",
            "model_version": "kfi-test-v1",
            "p_home": 0.55,
            "p_draw": 0.25,
            "p_away": 0.20,
            "p_over_2_5": 0.60,
            "p_btts_yes": 0.52,
        }

    def test_save_ledger_deduplicates_prediction_ids(self):
        storage.save_prediction_records([self.record("pred-1", 101)])
        storage.save_prediction_records([self.record("pred-1", 101), self.record("pred-2", 102)])
        ledger = storage.load_prediction_records()
        self.assertEqual(len(ledger), 2)
        self.assertEqual(set(ledger["prediction_id"]), {"pred-1", "pred-2"})

    def test_reconcile_only_settles_completed_fixtures(self):
        storage.save_prediction_records([
            self.record("pred-ft", 101),
            self.record("pred-ns", 102),
        ])
        fixtures = pd.DataFrame([
            {"fixture_id": 101, "status": "FT", "home_goals": 2, "away_goals": 1},
            {"fixture_id": 102, "status": "NS", "home_goals": None, "away_goals": None},
        ])
        newly_settled = storage.reconcile_prediction_records(fixtures)
        ledger = storage.load_prediction_records().set_index("prediction_id")
        self.assertEqual(newly_settled, 1)
        self.assertEqual(ledger.loc["pred-ft", "actual_1x2"], "Home")
        self.assertTrue(bool(ledger.loc["pred-ft", "actual_over_2_5"]))
        self.assertTrue(bool(ledger.loc["pred-ft", "actual_btts_yes"]))
        self.assertTrue(bool(ledger.loc["pred-ft", "actual_over_1_5"]))
        self.assertFalse(bool(ledger.loc["pred-ft", "actual_under_1_5"]))
        self.assertTrue(bool(ledger.loc["pred-ft", "actual_double_chance_1x"]))
        self.assertEqual(ledger.loc["pred-ft", "actual_correct_score"], "2-1")
        self.assertTrue(pd.isna(ledger.loc["pred-ns", "actual_1x2"]))

    def test_settles_optional_corner_and_card_totals_only_when_present(self):
        storage.save_prediction_records([self.record("pred-stats", 103)])
        fixtures = pd.DataFrame([{
            "fixture_id": 103, "status": "FT", "home_goals": 1, "away_goals": 0,
            "home_corners": 4, "away_corners": 7,
            "home_yellow_cards": 2, "away_yellow_cards": 1,
        }])
        self.assertEqual(storage.reconcile_prediction_records(fixtures), 1)
        ledger = storage.load_prediction_records().set_index("prediction_id")
        self.assertEqual(ledger.loc["pred-stats", "actual_total_corners"], 11)
        self.assertEqual(ledger.loc["pred-stats", "actual_total_yellow_cards"], 3)

    def test_reconciliation_updates_actuals_when_provider_corrects_a_result(self):
        storage.save_prediction_records([self.record("pred-corrected", 104)])
        initial = pd.DataFrame([{
            "fixture_id": 104, "status": "FT", "home_goals": 1, "away_goals": 0,
        }])
        corrected = pd.DataFrame([{
            "fixture_id": 104, "status": "FT", "home_goals": 1, "away_goals": 2,
        }])

        self.assertEqual(storage.reconcile_prediction_records(initial), 1)
        self.assertEqual(storage.reconcile_prediction_records(corrected), 0)
        ledger = storage.load_prediction_records().set_index("prediction_id")
        self.assertEqual(ledger.loc["pred-corrected", "actual_1x2"], "Away")
        self.assertEqual(ledger.loc["pred-corrected", "actual_correct_score"], "1-2")
        self.assertTrue(bool(ledger.loc["pred-corrected", "actual_btts_yes"]))

    def test_duplicate_completed_fixture_rows_use_last_provider_record(self):
        storage.save_prediction_records([self.record("pred-duplicate", 105)])
        fixtures = pd.DataFrame([
            {"fixture_id": 105, "status": "FT", "home_goals": 2, "away_goals": 0},
            {"fixture_id": 105, "status": "FT", "home_goals": 0, "away_goals": 3},
        ])

        self.assertEqual(storage.reconcile_prediction_records(fixtures), 1)
        ledger = storage.load_prediction_records().set_index("prediction_id")
        self.assertEqual(ledger.loc["pred-duplicate", "actual_1x2"], "Away")
        self.assertEqual(ledger.loc["pred-duplicate", "actual_correct_score"], "0-3")

    def test_reconciliation_is_idempotent(self):
        storage.save_prediction_records([self.record("pred-1", 101)])
        fixtures = pd.DataFrame([
            {"fixture_id": 101, "status": "FT", "home_goals": 0, "away_goals": 0},
        ])
        self.assertEqual(storage.reconcile_prediction_records(fixtures), 1)
        self.assertEqual(storage.reconcile_prediction_records(fixtures), 0)
        ledger = storage.load_prediction_records()
        self.assertEqual(ledger.loc[0, "actual_1x2"], "Draw")
        self.assertFalse(bool(ledger.loc[0, "actual_over_2_5"]))
        self.assertFalse(bool(ledger.loc[0, "actual_btts_yes"]))


if __name__ == "__main__":
    unittest.main()
