import pandas as pd

from kfi.ai_intelligence import (
    build_match_features, build_training_frame, extract_match_context, source_registry,
    evaluate_market_three_way_calibration,
)


def sample_history():
    return pd.DataFrame([
        {"date": "2025-01-01", "home_id": 1, "away_id": 2, "home_goals": 2, "away_goals": 0},
        {"date": "2025-01-08", "home_id": 3, "away_id": 1, "home_goals": 1, "away_goals": 1},
        {"date": "2025-01-15", "home_id": 2, "away_id": 3, "home_goals": 0, "away_goals": 1},
    ])


def test_features_use_only_prior_fixtures():
    history = sample_history()
    target = {"date": "2025-01-15", "home_id": 1, "away_id": 2}
    features = build_match_features(history, target)
    assert features["home_games"] == 2
    assert features["away_games"] == 1
    # The target-date date-only row is excluded to prevent same-day leakage.
    assert features["home_scored_avg"] == 1.5


def test_training_frame_is_ordered_and_has_market_labels():
    data = pd.DataFrame([
        {"date": f"2025-01-{day:02d}", "home_id": 1 + day % 3,
         "away_id": 4 + day % 3, "home_goals": day % 3, "away_goals": (day + 1) % 2}
        for day in range(1, 35)
    ])
    frame = build_training_frame(data, minimum_history=5)
    assert not frame.empty
    assert frame.date.is_monotonic_increasing
    assert set(frame.target.unique()).issubset({0, 1, 2})


def test_source_registry_does_not_expose_credentials(monkeypatch):
    monkeypatch.setenv("FOOTBALL_DATA_TOKEN", "do-not-return-this")
    registry = source_registry()
    assert any(item["key"] == "football_data_org" and item["configured"] for item in registry)
    assert "do-not-return-this" not in str(registry)


def test_gpt_enrichment_is_optional_without_key(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    assert extract_match_context("Team X are missing a player")["status"] == "disabled"


def test_source_registry_exposes_operator_configured_sla_and_quota_without_secrets(monkeypatch):
    monkeypatch.setenv(
        "KFI_SOURCE_FRESHNESS_SLA_HOURS_JSON",
        '{"openfootball": 24, "football_data_org": "12"}',
    )
    monkeypatch.setenv(
        "KFI_SOURCE_QUOTAS_JSON",
        '{"football_data_org": {"requests_per_minute": 10, "plan": "free"}}',
    )
    registry = {item["key"]: item for item in source_registry()}
    assert registry["openfootball"]["freshness_sla_hours"] == 24.0
    assert registry["football_data_org"]["freshness_sla_hours"] == 12.0
    assert registry["football_data_org"]["quota"]["configured"] is True
    assert registry["football_data_org"]["quota"]["limits"]["requests_per_minute"] == 10
    assert registry["api_football"]["quota"]["configured"] is False


def test_source_registry_ignores_invalid_quota_and_sla_configuration(monkeypatch):
    monkeypatch.setenv("KFI_SOURCE_FRESHNESS_SLA_HOURS_JSON", "not-json")
    monkeypatch.setenv("KFI_SOURCE_QUOTAS_JSON", '["not", "an", "object"]')
    registry = {item["key"]: item for item in source_registry()}
    assert registry["openfootball"]["freshness_sla_hours"] is None
    assert registry["openfootball"]["quota"]["configured"] is False


def test_three_window_calibration_evaluation_fails_closed_on_insufficient_history():
    result = evaluate_market_three_way_calibration(
        sample_history(),
        minimum_train_rows=20,
        minimum_calibration_rows=20,
        minimum_test_rows=10,
    )
    assert result["status"] == "insufficient_data"
    assert result["promotion_eligible"] is False
    assert result["evaluation"] == "train_calibrate_test"
