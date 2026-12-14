from app.main import public_prediction_summary


def test_public_prediction_summary_exposes_supported_markets_and_availability():
    payload = {
        "prediction_id": "prediction-1",
        "fixture_id": "9007199254740993",
        "home_team": "Home FC",
        "away_team": "Away FC",
        "p_home": 0.55,
        "p_draw": 0.25,
        "p_away": 0.20,
        "p_over_1_5": 0.82,
        "p_under_2_5": 0.41,
        "p_btts_no": 0.62,
        "p_home_or_draw": 0.80,
        "top_score": "1-0",
        "top_score_candidates": [{"score": "1-0", "probability": 0.16}],
        "market_availability": {
            "1x2": True, "goals": True, "btts": True, "double_chance": True,
            "correct_score": True, "corners": False, "yellow_cards": False,
            "red_cards": False,
        },
        "expected_corners": None,
        "expected_yellow_cards": None,
        "expected_red_cards": None,
        "score_matrix": [[0.1, 0.2]],
        "private_training_rows": [{"id": "must-not-leak"}],
    }

    result = public_prediction_summary(payload)

    assert result["prediction_1x2"] == "Home"
    assert result["market_availability"]["corners"] is False
    assert result["market_availability"]["yellow_cards"] is False
    assert result["p_over_1_5"] == 0.82
    assert result["p_under_2_5"] == 0.41
    assert result["p_btts_no"] == 0.62
    assert result["p_home_or_draw"] == 0.80
    assert result["top_score"] == "1-0"
    assert result["top_score_candidates"][0]["score"] == "1-0"
    assert "score_matrix" not in result
    assert "private_training_rows" not in result
    assert "expected_corners" not in result


def test_public_prediction_summary_omits_unavailable_market_probabilities():
    result = public_prediction_summary({
        "p_home": 0.4, "p_draw": 0.3, "p_away": 0.3,
        "market_availability": {"corners": False, "yellow_cards": False},
        "corners_over_9_5": None,
        "yellow_over_2_5": None,
    })

    assert result["market_availability"]["corners"] is False
    assert "corners_over_9_5" not in result
    assert "yellow_over_2_5" not in result
