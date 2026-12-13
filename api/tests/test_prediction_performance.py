from app.main import prediction_performance


class FakeConnection:
    def __init__(self, items):
        self.items = items

    def execute(self, query):
        return self

    def fetchall(self):
        return [{"payload": item} for item in self.items]


def forecast(index, actual="Home"):
    return {
        "generated_at_utc": f"2026-01-{index:02d}T12:00:00+00:00",
        "actual_1x2": actual,
        "p_home": 0.7, "p_draw": 0.2, "p_away": 0.1,
        "actual_over_2_5": True, "p_over_2_5": 0.8,
        "actual_btts_yes": False, "p_btts_yes": 0.3,
    }


def test_performance_includes_probability_metrics_and_chronological_holdout():
    rows = [forecast(i) for i in range(1, 11)]
    result = prediction_performance(conn=FakeConnection(rows))

    assert result["available"] is True
    assert result["evaluated_1x2"] == 10
    assert result["accuracy_1x2"] == 1.0
    assert result["log_loss_1x2"] > 0
    assert result["chronological_evaluation"]["development_count"] == 7
    assert result["chronological_evaluation"]["holdout_count"] == 3
    assert result["chronological_evaluation"]["holdout"]["evaluated"] == 3
    assert result["calibration"]["status"] == "diagnostic_only"
    assert len(result["chronological_evaluation"]["holdout"]["reliability"]) == 5


def test_performance_does_not_report_metrics_without_valid_probabilities():
    result = prediction_performance(conn=FakeConnection([{
        "actual_1x2": "Home", "p_home": None, "p_draw": None, "p_away": None
    }]))
    assert result["available"] is False
    assert result["accuracy_1x2"] is None
    assert result["chronological_evaluation"]["holdout_count"] == 0


def test_performance_handles_empty_ledger():
    result = prediction_performance(conn=FakeConnection([]))
    assert result["available"] is False
    assert result["settled_predictions"] == 0
    assert result["calibration"]["status"] == "diagnostic_only"


def test_performance_groups_competitions_and_model_versions():
    rows = [
        {**forecast(i), "competition": "League A", "model_version": "model-v1"}
        for i in range(1, 5)
    ] + [
        {**forecast(i + 4, actual="Away"), "competition": "League B", "model_version": "model-v2",
         "p_home": 0.1, "p_draw": 0.2, "p_away": 0.7}
        for i in range(1, 5)
    ]
    result = prediction_performance(conn=FakeConnection(rows))
    assert {row["name"] for row in result["competition_comparison_1x2"]} == {"League A", "League B"}
    assert {row["name"] for row in result["model_comparison_1x2"]} == {"model-v1", "model-v2"}
    assert all(row["sample_status"] == "descriptive_only"
               for row in result["competition_comparison_1x2"])
    assert "not a controlled head-to-head test" in result["comparison_note"]


class FakeFixtureConnection:
    def __init__(self, items):
        self.items = items
        self.query = None
        self.params = None

    def execute(self, query, params):
        self.query = query
        self.params = params
        return self

    def fetchall(self):
        return [{"payload": item} for item in self.items]


def completed_fixture(index):
    return {
        "date": f"2025-01-{index:02d}",
        "league_id": 39,
        "competition": "Test League",
        "fixture_id": index,
        "home_id": 100 + index,
        "away_id": 200 + index,
        "home_team": f"Home {index}",
        "away_team": f"Away {index}",
        "home_goals": 2,
        "away_goals": 1,
        "status": "FT",
    }


def test_backtest_endpoint_returns_walk_forward_and_paired_model_results(monkeypatch):
    import pandas as pd
    import src.kfi.models as models
    from app.main import prediction_backtest

    def fake_walk_forward(frame, max_test, minimum_train):
        assert len(frame) == 2
        assert max_test == 50
        assert minimum_train == 20
        summary = pd.DataFrame([{
            "model": "Model A", "n_test": 2, "accuracy": 0.5,
            "brier": 0.2, "log_loss": 0.6,
            "period_start": pd.Timestamp("2025-01-01", tz="UTC"),
            "period_end": pd.Timestamp("2025-01-02", tz="UTC"),
        }])
        forecasts = pd.DataFrame([
            {"model": "Model A", "fixture_id": 1, "date": pd.Timestamp("2025-01-01", tz="UTC"),
             "brier": 0.2, "log_loss": 0.6, "correct": 1},
            {"model": "Model B", "fixture_id": 1, "date": pd.Timestamp("2025-01-01", tz="UTC"),
             "brier": 0.3, "log_loss": 0.7, "correct": 0},
        ])
        return summary, forecasts, None

    monkeypatch.setattr(models, "walk_forward_model_comparison", fake_walk_forward)
    monkeypatch.setattr(models, "paired_model_comparison", lambda frame: pd.DataFrame([
        {"model_a": "Model A", "model_b": "Model B", "n_paired": 1,
         "mean_delta_brier_a_minus_b": -0.1}
    ]))
    result = prediction_backtest(
        competition="Test", max_test=50, minimum_train=20,
        conn=FakeFixtureConnection([completed_fixture(1), completed_fixture(2)]),
    )

    assert result["available"] is True
    assert result["evaluated_fixtures"] == 2
    assert result["models"][0]["model"] == "Model A"
    assert result["paired_comparisons"][0]["n_paired"] == 1
    assert len(result["sample_forecasts"]) == 2


def test_backtest_endpoint_handles_empty_or_unusable_completed_catalogue():
    from app.main import prediction_backtest

    result = prediction_backtest(
        competition=None, max_test=100, minimum_train=30,
        conn=FakeFixtureConnection([{"fixture_id": 1, "status": "FT"}]),
    )

    assert result["available"] is False
    assert result["usable_completed_fixtures"] == 0
    assert "identifiers required" in result["message"]
