from app.main import public_match_prediction, public_match_intelligence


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



class FakeMatchIntelligenceConnection:
    def __init__(self, table_available=True, events=None):
        self.table_available = table_available
        self.events = events or []
        self.calls = 0

    def execute(self, query, params=None):
        self.calls += 1
        self.query = query
        return self

    def fetchone(self):
        if "FROM kfi_fixtures" in self.query:
            return {"payload": {"fixture_id": "fixture-1", "home_team": "Team A", "away_team": "Team B"}}
        return {"available": self.table_available}

    def fetchall(self):
        return [{"payload": item} for item in self.events]


def test_match_intelligence_returns_only_matching_source_linked_events():
    conn = FakeMatchIntelligenceConnection(events=[
        {"event_type": "injury", "team": "Team A", "person": "Player A",
         "evidence": "Source reports player unavailable.", "source_url": "https://news.example.org/a",
         "confidence": 0.8, "evidence_key": "abc",
         "published_at_source": "Sun, 14 Dec 2026 08:00:00 GMT",
         "published_at_utc": "2026-12-14T08:00:00+00:00"},
        {"event_type": "injury", "team": "Other FC", "evidence": "Unrelated report.",
         "source_url": "https://news.example.org/b"},
        {"event_type": "suspension", "team": "Team B", "evidence": "Second source report.",
         "source_url": "http://unsafe.example.org/c"},
        {"event_type": "injury", "team": "Team A", "evidence": "Unresolved entity must not be shown.",
         "source_url": "https://news.example.org/d", "entity_resolution_status": "needs_review"},
        {"event_type": "injury", "team": "Team B", "evidence": "Malformed port must be rejected.",
         "source_url": "https://news.example.org:invalid/e"},
    ])
    result = public_match_intelligence("fixture-1", conn)
    assert result["status"] == "available"
    assert result["count"] == 3
    assert result["items"][0]["source_url"] == "https://news.example.org/a"
    assert result["items"][1]["source_url"] is None
    assert result["items"][2]["source_url"] is None
    assert all(item["team"] in {"Team A", "Team B"} for item in result["items"])


def test_match_intelligence_fails_closed_when_evidence_store_is_missing():
    result = public_match_intelligence(
        "fixture-1", FakeMatchIntelligenceConnection(table_available=False)
    )
    assert result["status"] == "not_configured"
    assert result["items"] == []
