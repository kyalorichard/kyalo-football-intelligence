import unittest
import sys
from pathlib import Path
import numpy as np
import pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from kfi.models import (
    predict_match, team_goal_rates, walk_forward_backtest,
    calculate_elo_ratings, apply_dixon_coles, walk_forward_model_comparison,
    reliability_table, fit_binary_calibrator, apply_binary_calibrator,
    paired_model_comparison,
    calibrate_multiclass_holdout, prior_fixture_mask
)


class KickoffPrecisionTests(unittest.TestCase):
    def test_date_only_target_excludes_all_same_day_history(self):
        history = pd.DataFrame([
            {"date": "2026-12-13T09:00:00Z", "kickoff_precision": "datetime"},
            {"date": "2026-12-13", "kickoff_precision": "date"},
            {"date": "2026-12-12", "kickoff_precision": "date"},
        ])
        mask = prior_fixture_mask(history, {
            "date": pd.Timestamp("2026-12-13T00:00:00Z"),
            "kickoff_precision": "date",
        })
        self.assertEqual(mask.tolist(), [False, False, True])

    def test_exact_target_allows_only_verified_earlier_same_day_kickoffs(self):
        history = pd.DataFrame([
            {"date": "2026-12-13T09:00:00Z", "kickoff_precision": "datetime"},
            {"date": "2026-12-13T16:00:00Z", "kickoff_precision": "datetime"},
            {"date": "2026-12-13", "kickoff_precision": "local_time_timezone_unknown"},
            {"date": "2026-12-12", "kickoff_precision": "date"},
        ])
        mask = prior_fixture_mask(history, {
            "date": pd.Timestamp("2026-12-13T12:00:00Z"),
            "kickoff_precision": "datetime",
        })
        self.assertEqual(mask.tolist(), [True, False, False, True])


class ModelTests(unittest.TestCase):
    def setUp(self):
        dates = pd.date_range("2025-01-01", periods=80, freq="7D", tz="UTC")
        self.history = pd.DataFrame([
            {"fixture_id": i, "league_id": 1, "date": dates[i-1],
             "home_id": 10 if i % 2 else 20, "away_id": 20 if i % 2 else 10,
             "home_goals": 2 if i % 3 else 1,
             "away_goals": 1 if i % 4 else 0, "status": "FT"}
            for i in range(1, 81)
        ])
        self.fixture = {"fixture_id": 999, "home_id": 10, "away_id": 20,
                        "date": pd.Timestamp("2027-01-01", tz="UTC")}

    def test_goal_rates_positive(self):
        home, away = team_goal_rates(self.history, 10, 20, as_of=self.fixture["date"])
        self.assertGreater(home, 0)
        self.assertGreater(away, 0)

    def test_outcome_probabilities_sum_to_one(self):
        result = predict_match(self.fixture, self.history)
        self.assertAlmostEqual(result["home_win"] + result["draw"] + result["away_win"], 1.0, places=7)

    def test_double_chance_consistency(self):
        result = predict_match(self.fixture, self.history)
        self.assertAlmostEqual(result["home_or_draw"], result["home_win"] + result["draw"])
        self.assertAlmostEqual(result["home_or_away"], result["home_win"] + result["away_win"])

    def test_count_markets_are_withheld_without_data(self):
        result = predict_match(self.fixture, self.history, pd.DataFrame())
        self.assertIsNone(result["expected_corners"])
        self.assertIsNone(result["yellow_over_3_5"])


    def test_expanded_goal_lines_are_monotonic_and_complementary(self):
        result = predict_match(self.fixture, self.history)
        self.assertAlmostEqual(result["over_0_5"] + result["under_0_5"], 1.0, places=10)
        self.assertAlmostEqual(result["over_5_5"] + result["under_5_5"], 1.0, places=10)
        values = [result[f"over_{line}_5"] for line in range(6)]
        self.assertEqual(values, sorted(values, reverse=True))

    def test_correct_score_candidates_are_structured_and_ranked(self):
        result = predict_match(self.fixture, self.history)
        candidates = result["top_score_candidates"]
        self.assertEqual(len(candidates), 5)
        self.assertEqual(candidates[0]["score"], result["top_score"])
        self.assertEqual(candidates, sorted(candidates, key=lambda item: item["probability"], reverse=True))
        self.assertTrue(all(0 <= item["probability"] <= 1 for item in candidates))

    def test_expanded_corners_and_card_markets_require_observation_history(self):
        result = predict_match(self.fixture, self.history, pd.DataFrame())
        self.assertIsNone(result["corners_over_7_5"])
        self.assertIsNone(result["corners_over_11_5"])
        self.assertIsNone(result["yellow_over_1_5"])
        self.assertIsNone(result["red_over_0_5"])

    def test_expanded_count_markets_return_probabilities_with_sufficient_history(self):
        stats = pd.DataFrame([
            {"fixture_id": i, "corners": 8 + (i % 5),
             "yellow_cards": 2 + (i % 4), "red_cards": i % 2}
            for i in range(1, 31)
        ])
        result = predict_match(self.fixture, self.history, stats)
        for key in ("corners_over_7_5", "corners_over_11_5",
                    "yellow_over_1_5", "yellow_over_5_5",
                    "red_over_0_5", "red_over_1_5"):
            self.assertIsNotNone(result[key])
            self.assertGreaterEqual(result[key], 0.0)
            self.assertLessEqual(result[key], 1.0)

    def test_elo_ratings_are_created_for_observed_teams(self):
        ratings = calculate_elo_ratings(self.history)
        self.assertIn(10, ratings)
        self.assertIn(20, ratings)
        self.assertTrue(all(1000 < value < 2000 for value in ratings.values()))

    def test_elo_ratings_are_independent_of_input_row_order(self):
        ratings = calculate_elo_ratings(self.history)
        shuffled_ratings = calculate_elo_ratings(self.history.iloc[::-1])
        self.assertEqual(ratings, shuffled_ratings)

    def test_stronger_team_strength_prior_is_supported(self):
        weak_prior = team_goal_rates(
            self.history, 10, 20, as_of=self.fixture["date"], strength_prior=1.0
        )
        strong_prior = team_goal_rates(
            self.history, 10, 20, as_of=self.fixture["date"], strength_prior=20.0
        )
        self.assertTrue(all(value > 0 for value in weak_prior + strong_prior))
        self.assertNotEqual(weak_prior, strong_prior)

    def test_time_decay_changes_rates_when_recent_form_changes(self):
        changed = self.history.copy()
        changed.loc[changed.index[-5:], "home_goals"] = 5
        recent = team_goal_rates(changed, 10, 20, as_of=self.fixture["date"], half_life_days=60)
        long_term = team_goal_rates(changed, 10, 20, as_of=self.fixture["date"], half_life_days=5000)
        self.assertNotEqual(recent, long_term)

    def test_dixon_coles_adjustment_normalises_matrix(self):
        base = np.outer([0.4, 0.3, 0.2], [0.5, 0.25, 0.15])
        adjusted = apply_dixon_coles(base, 1.4, 1.1, rho=-0.05)
        self.assertAlmostEqual(float(adjusted.sum()), 1.0, places=12)
        self.assertTrue(np.all(adjusted >= 0))

    def test_dixon_coles_changes_low_score_cells(self):
        base = np.outer([0.4, 0.3, 0.2], [0.5, 0.25, 0.15])
        adjusted = apply_dixon_coles(base, 1.4, 1.1, rho=-0.05)
        self.assertNotAlmostEqual(float(adjusted[0, 0]), float(base[0, 0]))
        self.assertNotAlmostEqual(float(adjusted[1, 1]), float(base[1, 1]))

    def test_prediction_records_dixon_coles_parameter(self):
        result = predict_match(self.fixture, self.history)
        self.assertAlmostEqual(result["dixon_coles_rho"], -0.05)
        self.assertIn("Dixon-Coles", result["model_status"])


    def test_model_comparison_runs_three_variants(self):
        summary, forecasts, error = walk_forward_model_comparison(
            self.history, max_test=20, minimum_train=20
        )
        self.assertIsNone(error)
        self.assertEqual(summary["model"].nunique(), 4)
        self.assertEqual(forecasts["model"].nunique(), 4)
        self.assertIn("Elo + stronger team-strength shrinkage", set(summary["model"]))

    def test_reliability_table_has_one_vs_rest_rows(self):
        _, forecasts, _ = walk_forward_model_comparison(
            self.history, max_test=20, minimum_train=20
        )
        reliability = reliability_table(forecasts[forecasts.model == forecasts.model.iloc[0]])
        self.assertTrue(set(reliability["outcome"]).issubset({"Home", "Draw", "Away"}))
        self.assertTrue({"ci_low", "ci_high", "n"}.issubset(reliability.columns))
        self.assertTrue((reliability["ci_low"] <= reliability["observed_rate"]).all())
        self.assertTrue((reliability["observed_rate"] <= reliability["ci_high"]).all())
        self.assertTrue((reliability["ci_low"] >= 0).all())
        self.assertTrue((reliability["ci_high"] <= 1).all())

    def test_platt_and_isotonic_calibrators_return_probabilities(self):
        y = np.array([0, 1] * 30)
        p = np.linspace(0.1, 0.9, 60)
        for method in ("platt", "isotonic"):
            calibrator = fit_binary_calibrator(y, p, method)
            calibrated = apply_binary_calibrator(p, calibrator)
            self.assertTrue(np.all((calibrated >= 0) & (calibrated <= 1)))

    def test_multiclass_calibration_uses_later_holdout(self):
        n = 90
        actual = np.arange(n) % 3
        raw = np.full((n, 3), 0.25)
        raw[np.arange(n), actual] = 0.5
        frame = pd.DataFrame({
            "date": pd.date_range("2025-01-01", periods=n, freq="D", tz="UTC"),
            "actual": actual, "p_home": raw[:, 0], "p_draw": raw[:, 1], "p_away": raw[:, 2]
        })
        report, holdout, _ = calibrate_multiclass_holdout(frame, method="platt")
        self.assertEqual(report["calibration_n"], 63)
        self.assertEqual(report["holdout_n"], 27)
        self.assertTrue({"cal_p_home", "cal_p_draw", "cal_p_away"}.issubset(holdout.columns))


if __name__ == "__main__":
    unittest.main()
