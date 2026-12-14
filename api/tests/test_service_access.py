import pytest
from fastapi import HTTPException

from app.main import (
    UserContext, require_service_access,
    public_prediction_summary, public_match_prediction,
)


class FakeResult:
    def __init__(self, row):
        self.row = row

    def fetchone(self):
        return self.row


class FakeConnection:
    def __init__(self, service, subscription=None, admin=None):
        self.service = service
        self.subscription = subscription
        self.admin = admin

    def execute(self, query, params=None):
        if "SELECT access_level, status FROM kfi_service_catalog" in query:
            return FakeResult(self.service)
        if "SELECT role FROM kfi_admin_users" in query:
            return FakeResult(self.admin)
        if "SELECT plan FROM kfi_subscriptions" in query:
            return FakeResult(self.subscription)
        raise AssertionError(f"Unexpected SQL in service-access test: {query}")


def test_advanced_analysis_rejects_lower_subscription_tier():
    dependency = require_service_access("advanced_analysis")
    user = UserContext(id="00000000-0000-0000-0000-000000000001")
    conn = FakeConnection(
        {"access_level": "professional", "status": "active"},
        {"plan": "starter"},
    )

    with pytest.raises(HTTPException) as exc:
        dependency(user=user, conn=conn)

    assert exc.value.status_code == 403
    assert "professional" in exc.value.detail


def test_advanced_analysis_accepts_configured_subscription_tier():
    dependency = require_service_access("advanced_analysis")
    user = UserContext(id="00000000-0000-0000-0000-000000000001")
    conn = FakeConnection(
        {"access_level": "professional", "status": "active"},
        {"plan": "professional"},
    )

    result = dependency(user=user, conn=conn)

    assert result.plan == "professional"


def test_advanced_analysis_rejects_disabled_service():
    dependency = require_service_access("advanced_analysis")
    user = UserContext(id="00000000-0000-0000-0000-000000000001")
    conn = FakeConnection({"access_level": "professional", "status": "paused"})

    with pytest.raises(HTTPException) as exc:
        dependency(user=user, conn=conn)

    assert exc.value.status_code == 503



def test_public_prediction_summary_excludes_premium_model_and_market_fields():
    ledger = {
        "prediction_id": "pred-1",
        "fixture_id": "fixture-1",
        "home_team": "Home FC",
        "away_team": "Away FC",
        "p_home": 0.6,
        "p_draw": 0.25,
        "p_away": 0.15,
        "p_over_2_5": 0.55,
        "p_btts_yes": 0.51,
        "expected_corners": 10.2,
        "top_score_candidates": [{"home_goals": 2, "away_goals": 1}],
        "score_matrix": [[0.1, 0.2]],
        "training_cutoff": "2026-12-01",
        "calibration_status": "uncalibrated_research_baseline",
        "private_feature_vector": {"team_form": 0.8},
    }

    public = public_prediction_summary(ledger)

    assert public["prediction_1x2"] == "Home"
    assert public["p_home"] == 0.6
    assert "expected_corners" not in public
    assert "top_score_candidates" not in public
    assert "score_matrix" not in public
    assert "training_cutoff" not in public
    assert "calibration_status" not in public
    assert "private_feature_vector" not in public


def test_public_match_prediction_uses_explicit_field_allowlist():
    ledger = {
        "fixture_id": "fixture-2",
        "p_home": 0.5,
        "p_draw": 0.3,
        "p_away": 0.2,
        "model_version": "kfi-test-v1",
        "calibration_status": "uncalibrated_research_baseline",
        "training_cutoff": "2026-12-01",
        "top_score_candidates": [{"home_goals": 1, "away_goals": 0}],
        "score_matrix": [[0.2, 0.3]],
        "expected_yellow_cards": 3.4,
        "feature_importance": {"elo": 0.4},
    }

    public = public_match_prediction(ledger)

    assert public["model_version"] == "kfi-test-v1"
    assert public["calibration_status"] == "uncalibrated_research_baseline"
    assert public["training_cutoff"] == "2026-12-01"
    assert "top_score_candidates" not in public
    assert "score_matrix" not in public
    assert "expected_yellow_cards" not in public
    assert "feature_importance" not in public
