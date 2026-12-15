import sys
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from kfi.market_evaluation import walk_forward_specialist_market_backtest


class SpecialistMarketEvaluationTests(unittest.TestCase):
    def setUp(self):
        dates = pd.date_range("2025-01-01", periods=90, freq="7D", tz="UTC")
        self.history = pd.DataFrame([
            {
                "fixture_id": i, "league_id": 1, "date": dates[i - 1],
                "home_id": 10 if i % 2 else 20,
                "away_id": 20 if i % 2 else 10,
                "home_goals": 2 if i % 3 else 1,
                "away_goals": 1 if i % 4 else 0,
                "status": "FT",
            }
            for i in range(1, 91)
        ])

    def test_all_requested_markets_are_evaluated_and_gated(self):
        summary, forecasts, error = walk_forward_specialist_market_backtest(
            self.history, max_test=25, minimum_train=30, minimum_evaluation_n=20
        )
        self.assertIsNone(error)
        expected = {
            "1X2", "Over 1.5 goals", "Over 2.5 goals", "Over 3.5 goals",
            "BTTS Yes", "Double Chance 1X", "Double Chance X2",
            "Double Chance 12", "Correct Score",
        }
        self.assertEqual(set(summary.market), expected)
        self.assertTrue((summary.n_test == 25).all())
        self.assertTrue((summary.evidence_gate == "pass").all())
        self.assertTrue((summary.calibration_status == "not_calibrated_evaluation_only").all())
        self.assertTrue(summary.calibration_error_ece.notna().all())
        self.assertTrue(forecasts.brier.ge(0).all())
        self.assertTrue(forecasts[forecasts.market_type == "binary"].brier.le(1).all())
        self.assertTrue(forecasts[forecasts.market_type == "multiclass"].brier.le(2).all())
        self.assertTrue(forecasts.log_loss.ge(0).all())

    def test_temporal_training_cutoff_is_strictly_before_test_fixture(self):
        _, forecasts, error = walk_forward_specialist_market_backtest(
            self.history, max_test=20, minimum_train=30
        )
        self.assertIsNone(error)
        cutoffs = pd.to_datetime(forecasts.training_cutoff, utc=True)
        dates = pd.to_datetime(forecasts.date, utc=True)
        self.assertTrue((cutoffs < dates).all())

    def test_insufficient_market_sample_is_not_promoted(self):
        summary, _, error = walk_forward_specialist_market_backtest(
            self.history, max_test=12, minimum_train=30, minimum_evaluation_n=100
        )
        self.assertIsNone(error)
        self.assertTrue((summary.evidence_gate == "insufficient_sample").all())

    def test_simultaneous_test_kickoffs_remain_together(self):
        frame = self.history.copy()
        frame.loc[frame.index[-5:], "date"] = frame.loc[frame.index[-1], "date"]
        summary, forecasts, error = walk_forward_specialist_market_backtest(
            frame, max_test=2, minimum_train=30, minimum_evaluation_n=1
        )
        self.assertIsNone(error)
        self.assertTrue((summary.n_test == 5).all())
        self.assertTrue((forecasts.groupby("market").fixture_id.nunique() == 5).all())

    def test_missing_required_fields_fail_closed(self):
        summary, forecasts, error = walk_forward_specialist_market_backtest(
            self.history.drop(columns=["league_id"])
        )
        self.assertIsNotNone(error)
        self.assertTrue(summary.empty)
        self.assertTrue(forecasts.empty)


    def test_event_count_markets_use_prior_statistics_and_report_errors(self):
        frame = self.history.copy()
        frame["home_corners"] = [4 + (i % 3) for i in range(len(frame))]
        frame["away_corners"] = [3 + (i % 2) for i in range(len(frame))]
        frame["home_yellow_cards"] = [1 + (i % 2) for i in range(len(frame))]
        frame["away_yellow_cards"] = [1 for _ in range(len(frame))]
        frame["home_red_cards"] = [1 for _ in range(len(frame))]
        frame["away_red_cards"] = [0 for _ in range(len(frame))]
        summary, forecasts, error = walk_forward_specialist_market_backtest(
            frame, max_test=25, minimum_train=30, minimum_evaluation_n=20
        )
        self.assertIsNone(error)
        count_rows = summary[summary.market_type == "count"]
        self.assertEqual(
            set(count_rows.market),
            {"Total corners", "Total yellow cards", "Total red cards"},
        )
        self.assertTrue((count_rows.n_test == 25).all())
        self.assertTrue(count_rows.mae.ge(0).all())
        self.assertTrue(count_rows.rmse.ge(0).all())
        self.assertTrue(count_rows.log_loss.notna().all())
        count_forecasts = forecasts[forecasts.market_type == "count"]
        self.assertTrue((pd.to_datetime(count_forecasts.training_cutoff, utc=True)
                         < pd.to_datetime(count_forecasts.date, utc=True)).all())

    def test_target_event_statistics_do_not_leak_into_count_forecasts(self):
        frame = self.history.copy()
        for column, value in (
            ("home_corners", 4), ("away_corners", 3),
            ("home_yellow_cards", 1), ("away_yellow_cards", 1),
            ("home_red_cards", 1), ("away_red_cards", 0),
        ):
            frame[column] = value
        baseline_summary, baseline, error = walk_forward_specialist_market_backtest(
            frame, max_test=20, minimum_train=30, minimum_evaluation_n=10
        )
        self.assertIsNone(error)
        altered = frame.copy()
        altered.loc[altered.index[-20:], [
            "home_corners", "away_corners", "home_yellow_cards",
            "away_yellow_cards", "home_red_cards", "away_red_cards",
        ]] = 100
        _, changed, changed_error = walk_forward_specialist_market_backtest(
            altered, max_test=20, minimum_train=30, minimum_evaluation_n=10
        )
        self.assertIsNone(changed_error)
        left = baseline[baseline.market_type == "count"].sort_values(["market", "fixture_id"])
        right = changed[changed.market_type == "count"].sort_values(["market", "fixture_id"])
        self.assertEqual(left[["market", "fixture_id", "predicted_mean"]].to_dict("records"),
                         right[["market", "fixture_id", "predicted_mean"]].to_dict("records"))


if __name__ == "__main__":
    unittest.main()
