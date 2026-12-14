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
