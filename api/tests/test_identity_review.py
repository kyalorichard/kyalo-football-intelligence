from app.main import UserContext, admin_identity_review


class FakeIdentityReviewConnection:
    def __init__(self, row):
        self.row = row
        self.query = ""

    def execute(self, query):
        self.query = query
        return self

    def fetchone(self):
        return self.row


def test_identity_review_reports_duplicate_candidates_and_provider_conflicts():
    conn = FakeIdentityReviewConnection({
        "duplicate_group_count": 2,
        "provider_conflict_count": 1,
        "unresolved_record_count": 3,
        "score_conflict_record_count": 1,
        "score_conflict_samples": [{"fixture_id": "f-1", "conflicts": [{"type": "completed_score_mismatch", "observed_scores": [{"home_goals": 2, "away_goals": 1}]}], "evidence": [{"provider": "a", "source_id": "a:1"}]}],
        "unresolved_team_count": 2,
        "unresolved_competition_count": 1,
        "duplicate_groups": [{"home_team": "Alpha", "away_team": "Beta", "record_count": 2}],
        "provider_conflicts": [{"observed_results": ["FT 1-0", "FT 0-1"]}],
        "unresolved_samples": [{"fixture_id": "x", "reason": "Missing team or competition identity fields"}],
    })

    result = admin_identity_review(
        admin=UserContext(id="ops-1", plan="operations_admin"), conn=conn
    )

    assert result["status"] == "attention_required"
    assert result["duplicate_group_count"] == 2
    assert result["provider_conflict_count"] == 1
    assert result["unresolved_team_count"] == 2
    assert result["score_conflict_record_count"] == 1
    assert result["score_conflict_samples"][0]["fixture_id"] == "f-1"
    assert "reconciliation_status" in conn.query
    assert "jsonb_array_elements" in conn.query
    assert result["duplicate_groups"][0]["record_count"] == 2
    assert "HAVING COUNT(*) > 1" in conn.query
    assert "No records are automatically merged" in result["note"]


def test_identity_review_returns_empty_queue_when_catalogue_is_consistent():
    conn = FakeIdentityReviewConnection({
        "duplicate_group_count": 0,
        "provider_conflict_count": 0,
        "unresolved_record_count": 0,
        "score_conflict_record_count": 0,
        "score_conflict_samples": [],
        "unresolved_team_count": 0,
        "unresolved_competition_count": 0,
        "duplicate_groups": [],
        "provider_conflicts": [],
        "unresolved_samples": [],
    })

    result = admin_identity_review(
        admin=UserContext(id="ops-2", plan="operations_admin"), conn=conn
    )

    assert result["status"] == "ok"
    assert result["duplicate_groups"] == []
    assert result["unresolved_samples"] == []
