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
    calibrate_multiclass_holdout, prior_fixture_mask, walk_forward_market_backtest,
    season_holdout_backtest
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

    def test_prediction_reports_bounded_distribution_uncertainty(self):
        forecast = predict_match(self.fixture, self.history)
        diagnostic = forecast["probability_uncertainty"]
        self.assertGreaterEqual(diagnostic["normalized_entropy"], 0.0)
        self.assertLessEqual(diagnostic["normalized_entropy"], 1.0)
        self.assertIn(diagnostic["level"], {"low", "moderate", "high"})
        self.assertGreaterEqual(diagnostic["maximum_outcome_probability"], 0.0)
        self.assertLessEqual(diagnostic["maximum_outcome_probability"], 1.0)
        self.assertGreaterEqual(diagnostic["top_two_probability_gap"], 0.0)
        self.assertIn("not a confidence interval", diagnostic["interpretation"])

    def test_venue_specific_strengths_affect_fixture_rates(self):
        dates = pd.date_range("2025-01-01", periods=20, freq="14D", tz="UTC")
        venue_history = pd.DataFrame([
            {"fixture_id": i + 1, "date": day, "home_id": 10, "away_id": 20,
             "home_goals": 3, "away_goals": 0}
            for i, day in enumerate(dates)
        ])
        home_rate, away_rate = team_goal_rates(
            venue_history, 10, 20, as_of="2026-01-01T00:00:00Z", use_elo=False
        )
        self.assertGreater(home_rate, away_rate)
        self.assertTrue(np.isfinite([home_rate, away_rate]).all())

    def test_outcome_probabilities_sum_to_one(self):
        result = predict_match(self.fixture, self.history)
        self.assertAlmostEqual(result["home_win"] + result["draw"] + result["away_win"], 1.0, places=7)

    def test_double_chance_consistency(self):
        result = predict_match(self.fixture, self.history)
        self.assertAlmostEqual(result["home_or_draw"], result["home_win"] + result["draw"])
        self.assertAlmostEqual(result["home_or_away"], result["home_win"] + result["away_win"])

    def test_count_distribution_parameters_are_exposed_for_research_evaluation(self):
        stat_history = pd.DataFrame([
            {"fixture_id": i, "corners": 6 + (i % 5),
             "yellow_cards": 2 + (i % 3), "red_cards": 1}
            for i in range(1, 31)
        ])
        result = predict_match(self.fixture, self.history, stat_history)
        self.assertTrue(result["market_availability"]["corners"])
        self.assertTrue(result["market_availability"]["yellow_cards"])
        self.assertTrue(result["market_availability"]["red_cards"])
        self.assertAlmostEqual(result["expected_corners"], result["corners_distribution"]["mean"])
        self.assertAlmostEqual(result["expected_yellow_cards"], result["yellow_cards_distribution"]["mean"])
        self.assertAlmostEqual(result["expected_red_cards"], result["red_cards_distribution"]["mean"])
    def test_count_markets_are_withheld_without_data(self):
        result = predict_match(self.fixture, self.history, pd.DataFrame())
        self.assertIsNone(result["expected_corners"])
        self.assertIsNone(result["corners_distribution"])
        self.assertIsNone(result["yellow_cards_distribution"])
        self.assertIsNone(result["red_cards_distribution"])
        self.assertIsNone(result["yellow_over_3_5"])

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

    def test_prediction_exposes_version_and_evidence_metadata(self):
        result = predict_match(self.fixture, self.history)
        self.assertEqual(result["model_version"], "kfi-poisson-elo-dc-v2-venue")
        self.assertIn("Elo", result["model_family"])
        self.assertEqual(result["calibration_status"], "uncalibrated_research_baseline")
        self.assertIsNotNone(result["training_cutoff"])
        self.assertEqual(result["market_availability"]["1x2"], True)
        self.assertEqual(result["market_availability"]["corners"], False)
        self.assertIn(result["evidence_quality"]["level"], {"limited", "moderate", "strong"})
        self.assertEqual(result["evidence_quality"]["competition_matches"], len(self.history))
        self.assertIn("not a calibrated probability", result["evidence_quality"]["interpretation"])

    def test_prediction_records_dixon_coles_parameter(self):
        result = predict_match(self.fixture, self.history)
        self.assertAlmostEqual(result["dixon_coles_rho"], -0.05)
        self.assertIn("Dixon-Coles", result["model_status"])


    def test_market_walk_forward_evaluates_each_goal_and_btts_market(self):
        summary, forecasts, error = walk_forward_market_backtest(
            self.history, max_test=15, minimum_train=30
        )
        self.assertIsNone(error)
        self.assertEqual(set(summary["market"]), {
            "Over 1.5 goals", "Over 2.5 goals", "Over 3.5 goals", "BTTS Yes"
        })
        self.assertEqual(forecasts["market"].nunique(), 4)
        self.assertTrue(forecasts["brier"].between(0, 1).all())
        self.assertTrue(forecasts["log_loss"].ge(0).all())
        self.assertTrue((summary["n_test"] == 15).all())

    def test_model_comparison_runs_three_variants(self):
        summary, forecasts, error = walk_forward_model_comparison(
            self.history, max_test=20, minimum_train=20
        )
        self.assertIsNone(error)
        self.assertEqual(summary["model"].nunique(), 4)
        self.assertEqual(forecasts["model"].nunique(), 4)
        self.assertIn("Elo + stronger team-strength shrinkage", set(summary["model"]))

    def test_market_backtest_evaluates_goal_and_btts_markets(self):
        summary, forecasts, error = walk_forward_market_backtest(
            self.history, max_test=20, minimum_train=20
        )
        self.assertIsNone(error)
        self.assertEqual(
            set(summary["market"]),
            {"Over 1.5 goals", "Over 2.5 goals", "Over 3.5 goals", "BTTS Yes"},
        )
        self.assertTrue({"probability", "actual", "brier", "log_loss"}.issubset(forecasts.columns))
        self.assertTrue(forecasts["probability"].between(0, 1).all())
        self.assertTrue(forecasts["brier"].ge(0).all())
        self.assertTrue(forecasts["log_loss"].ge(0).all())

    def test_season_holdout_uses_only_earlier_season_training(self):
        frame = self.history.copy()
        frame["season"] = ["2024-25"] * 60 + ["2025-26"] * 20
        report, forecasts, by_competition = season_holdout_backtest(
            frame, holdout_season="2025-26", minimum_train=30
        )
        self.assertEqual(report["holdout_season"], "2025-26")
        self.assertEqual(report["training_seasons"], ["2024-25"])
        self.assertEqual(report["n_test"], 20)
        self.assertTrue((forecasts["training_n"] == 60).all())
        self.assertEqual(len(by_competition), 1)
        self.assertLess(pd.Timestamp(report["period_start"]), pd.Timestamp(report["period_end"]))

    def test_season_holdout_rejects_missing_season_history(self):
        frame = self.history.drop(columns=["season"], errors="ignore")
        report, forecasts, by_competition = season_holdout_backtest(frame)
        self.assertEqual(report["n_test"], 0)
        self.assertTrue(forecasts.empty)
        self.assertTrue(by_competition.empty)

    def test_market_backtest_requires_prior_training_history(self):
        summary, forecasts, error = walk_forward_market_backtest(
            self.history.head(10), max_test=10, minimum_train=20
        )
        self.assertIsNotNone(error)
        self.assertTrue(summary.empty)
        self.assertTrue(forecasts.empty)

    def test_walk_forward_windows_keep_simultaneous_kickoff_cohorts_intact(self):
        frame = self.history.copy()
        frame.loc[frame.index[-4:], "date"] = frame.loc[frame.index[-1], "date"]

        summary, forecasts, error = walk_forward_model_comparison(
            frame, max_test=2, minimum_train=30
        )
        self.assertIsNone(error)
        self.assertEqual(forecasts["fixture_id"].nunique(), 4)
        self.assertTrue((summary["n_test"] == 4).all())
        self.assertEqual(forecasts.groupby("model")["fixture_id"].nunique().nunique(), 1)

        market_summary, market_forecasts, market_error = walk_forward_market_backtest(
            frame, max_test=2, minimum_train=30
        )
        self.assertIsNone(market_error)
        self.assertTrue((market_summary["n_test"] == 4).all())
        self.assertTrue((market_forecasts.groupby("market")["fixture_id"].nunique() == 4).all())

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


    def test_multiclass_calibration_keeps_equal_timestamps_together(self):
        dates = pd.date_range("2025-01-01", periods=30, freq="D", tz="UTC").repeat(3)
        n = len(dates)
        actual = np.arange(n) % 3
        raw = np.full((n, 3), 0.25)
        raw[np.arange(n), actual] = 0.5
        frame = pd.DataFrame({
            "date": dates, "actual": actual,
            "p_home": raw[:, 0], "p_draw": raw[:, 1], "p_away": raw[:, 2],
        })
        report, holdout, _ = calibrate_multiclass_holdout(frame, method="platt")
        self.assertEqual(report["calibration_n"], 63)
        self.assertEqual(report["holdout_n"], 27)
        self.assertLess(pd.Timestamp(report["calibration_end"]),
                        pd.Timestamp(report["holdout_start"]))
        self.assertGreater(holdout["date"].min(), pd.Timestamp(report["calibration_end"]))

    def test_multiclass_calibration_rejects_overlapping_timestamp_boundary(self):
        n = 90
        dates = pd.to_datetime(["2025-01-01"] * 85 + ["2025-01-02"] * 5, utc=True)
        actual = np.arange(n) % 3
        raw = np.full((n, 3), 0.25)
        raw[np.arange(n), actual] = 0.5
        frame = pd.DataFrame({
            "date": dates, "actual": actual,
            "p_home": raw[:, 0], "p_draw": raw[:, 1], "p_away": raw[:, 2],
        })
        with self.assertRaisesRegex(ValueError, "timestamp boundary"):
            calibrate_multiclass_holdout(frame, method="platt")

    def test_multiclass_calibration_rejects_invalid_fraction(self):
        frame = pd.DataFrame({
            "date": pd.date_range("2025-01-01", periods=90, freq="D", tz="UTC"),
            "actual": np.arange(90) % 3,
            "p_home": 0.4, "p_draw": 0.3, "p_away": 0.3,
        })
        with self.assertRaisesRegex(ValueError, "calibration_fraction"):
            calibrate_multiclass_holdout(frame, calibration_fraction=1.0)


if __name__ == "__main__":
    unittest.main()
