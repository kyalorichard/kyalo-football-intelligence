import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from kfi import prediction_pipeline


class AutomatedPredictionPipelineTests(unittest.TestCase):
    def setUp(self):
        dates = pd.date_range("2025-01-01", periods=36, freq="7D", tz="UTC")
        rows = []
        for index, day in enumerate(dates):
            rows.append({
                "fixture_id": 1000 + index, "date": day.isoformat(), "status": "FT",
                "league_id": 10, "league": "Test League", "country": "Test",
                "home_id": 1 if index % 2 == 0 else 2,
                "away_id": 2 if index % 2 == 0 else 1,
                "home_team": "Alpha" if index % 2 == 0 else "Beta",
                "away_team": "Beta" if index % 2 == 0 else "Alpha",
                "home_goals": 2 if index % 3 else 1,
                "away_goals": 1 if index % 4 else 0,
            })
        rows.append({
            "fixture_id": 9999, "date": "2026-12-20T15:00:00+00:00", "status": "NS",
            "league_id": 10, "league": "Test League", "country": "Test",
            "home_id": 1, "away_id": 2, "home_team": "Alpha", "away_team": "Beta",
            "home_goals": None, "away_goals": None,
        })
        self.fixtures = pd.DataFrame(rows)

    def test_generates_probability_complete_record_with_sufficient_history(self):
        with patch.object(prediction_pipeline, "load_prediction_records", return_value=pd.DataFrame()), \
             patch.object(prediction_pipeline, "save_prediction_records", side_effect=lambda rows: len(rows)) as save:
            report = prediction_pipeline.generate_fixture_predictions(
                self.fixtures, pd.DataFrame(),
                now="2026-12-13T00:00:00Z", minimum_history=30
            )
        self.assertEqual(report["generated"], 1)
        record = save.call_args.args[0][0]
        self.assertAlmostEqual(record["p_home"] + record["p_draw"] + record["p_away"], 1.0, places=7)
        self.assertEqual(record["fixture_id"], "9999")
        self.assertEqual(record["model_version"], prediction_pipeline.MODEL_VERSION)
        self.assertEqual(record["model_version"], "kfi-poisson-elo-dc-v1")
        self.assertTrue(record["model_family"])
        self.assertEqual(record["calibration_status"], "uncalibrated_research_baseline")
        self.assertIsNotNone(record["training_cutoff"])
        self.assertTrue(record["market_availability"]["1x2"])
        self.assertIn("provisional", record["model_status"].lower())
        self.assertIsNone(record["expected_corners"])
        self.assertAlmostEqual(record["p_over_0_5"] + record["p_under_0_5"], 1.0, places=8)
        self.assertEqual(len(record["top_score_candidates"]), 5)
        self.assertIsNone(record["corners_over_7_5"])
        self.assertIsNone(record["red_over_0_5"])

    def test_skips_fixtures_without_sufficient_same_competition_history(self):
        limited = self.fixtures[self.fixtures.status.eq("FT")].tail(10)
        upcoming = self.fixtures[self.fixtures.status.eq("NS")]
        data = pd.concat([limited, upcoming], ignore_index=True)
        with patch.object(prediction_pipeline, "load_prediction_records", return_value=pd.DataFrame()), \
             patch.object(prediction_pipeline, "save_prediction_records") as save:
            report = prediction_pipeline.generate_fixture_predictions(
                data, now="2026-12-13T00:00:00Z", minimum_history=30
            )
        self.assertEqual(report["generated"], 0)
        self.assertEqual(report["skipped_history"], 1)
        save.assert_not_called()


    def test_date_only_upcoming_fixture_is_not_dropped_after_midnight(self):
        data = self.fixtures.copy()
        data.loc[data.status.eq("NS"), "date"] = "2026-12-20"
        data.loc[data.status.eq("NS"), "kickoff_precision"] = "date"
        with patch.object(prediction_pipeline, "load_prediction_records", return_value=pd.DataFrame()), \
             patch.object(prediction_pipeline, "save_prediction_records", side_effect=lambda rows: len(rows)):
            report = prediction_pipeline.generate_fixture_predictions(
                data, now="2026-12-20T15:00:00Z", minimum_history=30
            )
        self.assertEqual(report["fixtures_considered"], 1, report)
        self.assertEqual(report["generated"], 1, report)

    def test_same_day_date_only_result_is_not_used_as_prior_history(self):
        data = self.fixtures.copy()
        history_index = data.index[data.status.eq("FT")][-1]
        data.loc[history_index, "date"] = "2026-12-20"
        data.loc[history_index, "kickoff_precision"] = "date"
        data.loc[data.status.eq("NS"), "date"] = "2026-12-20T15:00:00+00:00"
        with patch.object(prediction_pipeline, "load_prediction_records", return_value=pd.DataFrame()), \
             patch.object(prediction_pipeline, "save_prediction_records") as save:
            report = prediction_pipeline.generate_fixture_predictions(
                data, now="2026-12-13T00:00:00Z", minimum_history=36
            )
        self.assertEqual(report["generated"], 0)
        self.assertEqual(report["skipped_history"], 1)
        save.assert_not_called()

    def test_does_not_regenerate_existing_fixture_for_same_model_version(self):
        existing = pd.DataFrame([{
            "fixture_id": "9999", "model_version": prediction_pipeline.MODEL_VERSION
        }])
        with patch.object(prediction_pipeline, "load_prediction_records", return_value=existing), \
             patch.object(prediction_pipeline, "save_prediction_records") as save:
            report = prediction_pipeline.generate_fixture_predictions(
                self.fixtures, now="2026-12-13T00:00:00Z", minimum_history=30
            )
        self.assertEqual(report["generated"], 0)
        self.assertEqual(report["skipped_existing"], 1)
        save.assert_not_called()


if __name__ == "__main__":
    unittest.main()
