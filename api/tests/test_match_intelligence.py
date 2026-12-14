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



def test_public_match_prediction_exposes_allowlisted_team_strength_evidence():
    snapshot = {
        "status": "available",
        "feature_set_version": "1.0.0",
        "snapshot_hash": "a" * 64,
        "as_of": "2026-12-01T12:00:00+00:00",
        "source_refs": [{"provider_id": "openfootball", "source_id": "dataset-1"}],
        "values": {
            "home_elo": 1532.5,
            "away_elo": 1498.0,
            "elo_difference": 34.5,
            "home_form_points_per_match_last5": 2.2,
            "away_form_points_per_match_last5": 1.4,
            "private_training_feature": 999,
        },
    }
    result = public_match_prediction({
        "fixture_id": "fixture-3",
        "evidence_quality": {"feature_snapshot": snapshot},
        "private_training_payload": {"secret": True},
    })

    evidence = result["team_strength_evidence"]
    assert evidence["status"] == "available"
    assert evidence["values"]["home_elo"] == 1532.5
    assert evidence["source_count"] == 1
    assert "private_training_feature" not in evidence["values"]
    assert "private_training_payload" not in result


def test_public_match_prediction_marks_unavailable_team_strength_evidence():
    result = public_match_prediction({
        "fixture_id": "fixture-4",
        "evidence_quality": {"feature_snapshot": {"status": "unavailable"}},
    })

    assert result["team_strength_evidence"] == {"status": "unavailable"}
