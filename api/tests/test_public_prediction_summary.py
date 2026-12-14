from app.main import public_prediction_summary


def test_public_prediction_summary_exposes_only_public_market_contract():
    ledger = {
        "prediction_id": "prediction-1",
        "fixture_id": "9007199254740993",
        "home_team": "Home FC",
        "away_team": "Away FC",
        "competition": "Test League",
        "p_home": 0.55,
        "p_draw": 0.25,
        "p_away": 0.20,
        "p_over_2_5": 0.61,
        "p_btts_yes": 0.57,
        "expected_corners": 10.2,
        "top_score_candidates": [{"score": "1-0", "probability": 0.16}],
        "score_matrix": [[0.1, 0.2]],
        "training_cutoff": "2026-12-01",
        "calibration_status": "uncalibrated_research_baseline",
        "private_training_rows": [{"id": "must-not-leak"}],
    }

    result = public_prediction_summary(ledger)

    assert result["prediction_1x2"] == "Home"
    assert result["p_home"] == 0.55
    assert result["p_over_2_5"] == 0.61
    assert result["p_btts_yes"] == 0.57
    assert isinstance(result["fixture_id"], str)
    assert "expected_corners" not in result
    assert "top_score_candidates" not in result
    assert "score_matrix" not in result
    assert "training_cutoff" not in result
    assert "calibration_status" not in result
    assert "private_training_rows" not in result
