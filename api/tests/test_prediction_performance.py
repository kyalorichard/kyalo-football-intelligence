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
