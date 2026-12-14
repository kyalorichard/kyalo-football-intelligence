from app.main import public_match_prediction


def test_public_match_prediction_exposes_distribution_uncertainty():
    uncertainty = {
        "normalized_entropy": 0.82,
        "maximum_outcome_probability": 0.46,
        "top_two_probability_gap": 0.08,
        "level": "moderate",
        "interpretation": "Distribution dispersion only; not a confidence interval.",
    }
    result = public_match_prediction({
        "fixture_id": "fixture-1",
        "p_home": 0.46,
        "p_draw": 0.30,
        "p_away": 0.24,
        "probability_uncertainty": uncertainty,
        "private_training_payload": {"sensitive": "not public"},
    })

    assert result["probability_uncertainty"] == uncertainty
    assert "private_training_payload" not in result


def test_public_match_prediction_remains_backward_compatible_without_uncertainty():
    result = public_match_prediction({
        "fixture_id": "fixture-2",
        "p_home": 0.40,
        "p_draw": 0.30,
        "p_away": 0.30,
    })

    assert result["fixture_id"] == "fixture-2"
    assert "probability_uncertainty" not in result
