import pandas as pd

from kfi.ai_intelligence import (
    build_match_features, build_training_frame, extract_match_context, source_registry,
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
