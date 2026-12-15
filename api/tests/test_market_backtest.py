import json
from datetime import datetime, timedelta, timezone

from app.main import prediction_backtest


class FakeConnection:
    def __init__(self, rows):
        self.rows = rows

    def execute(self, query, params=None):
        return self

    def fetchall(self):
        return self.rows


def test_market_walk_forward_endpoint_returns_market_level_metrics():
    start = datetime(2024, 1, 1, tzinfo=timezone.utc)
    rows = []
    for index in range(75):
        rows.append({
            "payload": {
                "fixture_id": str(index + 1),
                "date": (start + timedelta(days=7 * index)).isoformat(),
                "status": "FT",
                "league_id": "league-1",
                "home_id": 10 if index % 2 == 0 else 20,
                "away_id": 20 if index % 2 == 0 else 10,
                "home_team": "Alpha" if index % 2 == 0 else "Beta",
                "away_team": "Beta" if index % 2 == 0 else "Alpha",
                "home_goals": 2 if index % 3 else 1,
                "away_goals": 1 if index % 4 else 0,
                "competition": "Test League",
            }
        })

    result = prediction_backtest(
        competition=None,
        evaluation="market_walk_forward",
        holdout_season=None,
        max_test=35,
        minimum_train=30,
        user=None,
        conn=FakeConnection(rows),
    )

    assert result["available"] is True
    assert result["evaluation"] == "market_walk_forward"
    assert {item["market"] for item in result["markets"]} == {
        "Over 1.5 goals", "Over 2.5 goals", "Over 3.5 goals", "BTTS Yes"
    }
    assert all(item["n_test"] > 0 for item in result["markets"])
    assert result["sample_forecasts"]
    assert "do not calibrate or promote" in result["message"]


def test_expanding_market_research_endpoint_is_exposed_without_promotion(monkeypatch):
    import src.kfi.ai_intelligence as intelligence

    def fake_evaluate(frame, minimum_train_rows, test_window, step_size, max_folds):
        assert minimum_train_rows == 30
        assert test_window == 35
        assert step_size == 35
        assert max_folds == 3
        return {
            "status": "research_only",
            "evaluation": "expanding_window",
            "fold_count": 1,
            "folds": [{
                "fold": 1, "status": "research_only",
                "train_rows": 40, "holdout_rows": 35,
                "markets": {"target_1x2": {"status": "research_only"}},
                "promotion_eligible": False,
            }],
            "promotion_eligible": False,
            "note": "Research only; no promotion.",
        }

    monkeypatch.setattr(intelligence, "evaluate_market_walk_forward", fake_evaluate)
    start = datetime(2024, 1, 1, tzinfo=timezone.utc)
    rows = [{
        "payload": {
            "fixture_id": str(i + 1),
            "date": (start + timedelta(days=7 * i)).isoformat(),
            "status": "FT", "league_id": "league-1",
            "home_id": 10 if i % 2 == 0 else 20,
            "away_id": 20 if i % 2 == 0 else 10,
            "home_goals": 2 if i % 3 else 1,
            "away_goals": 1 if i % 4 else 0,
        }
    } for i in range(75)]

    result = prediction_backtest(
        competition=None, evaluation="market_expanding",
        holdout_season=None, max_test=35, minimum_train=30,
        user=None, conn=FakeConnection(rows),
    )
    assert result["available"] is True
    assert result["evaluation"] == "market_expanding"
    assert result["promotion_eligible"] is False
    assert result["fold_count"] == 1


def test_market_season_holdout_endpoint_reports_missing_season_labels():
    start = datetime(2024, 1, 1, tzinfo=timezone.utc)
    rows = [{
        "payload": {
            "fixture_id": str(i + 1),
            "date": (start + timedelta(days=7 * i)).isoformat(),
            "status": "FT", "league_id": "league-1",
            "home_id": 10 if i % 2 == 0 else 20,
            "away_id": 20 if i % 2 == 0 else 10,
            "home_goals": 2 if i % 3 else 1,
            "away_goals": 1 if i % 4 else 0,
        }
    } for i in range(75)]

    result = prediction_backtest(
        competition=None, evaluation="market_season_holdout",
        holdout_season=None, max_test=35, minimum_train=30,
        user=None, conn=FakeConnection(rows),
    )
    assert result["available"] is False
    assert result["status"] == "season_column_missing"
    assert result["promotion_eligible"] is False


def test_calibrated_market_endpoint_uses_separate_middle_window(monkeypatch):
    import src.kfi.ai_intelligence as intelligence

    def fake_evaluate(frame, minimum_train_rows, minimum_calibration_rows, minimum_test_rows):
        assert minimum_train_rows == 30
        assert minimum_calibration_rows == 30
        assert minimum_test_rows == 35
        return {
            "status": "research_only",
            "evaluation": "train_calibrate_test",
            "train_rows": 40,
            "calibration_rows": 30,
            "test_rows": 35,
            "markets": {
                "target_over_2_5": {
                    "status": "research_only",
                    "raw": {"brier_score": 0.24, "log_loss": 0.68, "ece": 0.12, "n": 35},
                    "calibrated": {"brier_score": 0.21, "log_loss": 0.64, "ece": 0.08, "n": 35},
                    "promotion_eligible": False,
                }
            },
            "promotion_eligible": False,
            "note": "Calibration research only.",
        }

    monkeypatch.setattr(intelligence, "evaluate_market_three_way_calibration", fake_evaluate)
    start = datetime(2024, 1, 1, tzinfo=timezone.utc)
    rows = [{
        "payload": {
            "fixture_id": str(i + 1),
            "date": (start + timedelta(days=7 * i)).isoformat(),
            "status": "FT", "league_id": "league-1",
            "home_id": 10 if i % 2 == 0 else 20,
            "away_id": 20 if i % 2 == 0 else 10,
            "home_goals": 2 if i % 3 else 1,
            "away_goals": 1 if i % 4 else 0,
        }
    } for i in range(75)]

    result = prediction_backtest(
        competition=None, evaluation="market_calibrated_holdout",
        holdout_season=None, max_test=35, minimum_train=30,
        user=None, conn=FakeConnection(rows),
    )
    assert result["available"] is True
    assert result["evaluation"] == "market_calibrated_holdout"
    assert result["train_rows"] == 40
    assert result["calibration_rows"] == 30
    assert result["test_rows"] == 35
    assert result["promotion_eligible"] is False


def test_specialist_market_endpoint_exposes_competition_evidence_gates():
    start = datetime(2024, 1, 1, tzinfo=timezone.utc)
    rows = [{
        "payload": {
            "fixture_id": str(i + 1),
            "date": (start + timedelta(days=7 * i)).isoformat(),
            "status": "FT", "league_id": "league-1",
            "home_id": 10 if i % 2 == 0 else 20,
            "away_id": 20 if i % 2 == 0 else 10,
            "home_goals": 2 if i % 3 else 1,
            "away_goals": 1 if i % 4 else 0,
            "home_corners": 4 + (i % 3), "away_corners": 3 + (i % 2),
            "home_yellow_cards": 1 + (i % 2), "away_yellow_cards": 1,
            "home_red_cards": 1, "away_red_cards": 0,
        }
    } for i in range(90)]

    result = prediction_backtest(
        competition=None, evaluation="market_specialist_walk_forward",
        holdout_season=None, max_test=35, minimum_train=30,
        user=None, conn=FakeConnection(rows),
    )
    assert result["available"] is True
    assert result["evaluation"] == "market_specialist_walk_forward"
    assert result["promotion_eligible"] is False
    assert "Correct Score" in {item["market"] for item in result["specialist_markets"]}
    assert all(item["evidence_gate"] == "insufficient_sample" for item in result["specialist_markets"])
    assert result["sample_forecasts"]
    count_markets = {
        item["market"] for item in result["specialist_markets"]
        if item["market_type"] == "count"
    }
    assert count_markets == {"Total corners", "Total yellow cards", "Total red cards"}
    assert all(item["mae"] >= 0 and item["rmse"] >= 0 for item in result["specialist_markets"]
               if item["market_type"] == "count")
    json.dumps(result, allow_nan=False)
    assert "not a calibration" in result["message"]
