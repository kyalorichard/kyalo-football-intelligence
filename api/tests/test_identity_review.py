from app.main import (UserContext, admin_identity_review, create_fixture_adjudication,
                      withdraw_fixture_adjudication, FixtureAdjudicationRequest,
                      FixtureAdjudicationWithdrawal)
from fastapi import HTTPException
import uuid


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


class FakeAdjudicationConnection:
    def __init__(self, fixture=None, existing=None, inserted=None, withdrawn=None):
        self.fixture = fixture
        self.existing = existing
        self.inserted = inserted
        self.withdrawn = withdrawn
        self.calls = []
        self.committed = False
        self.fetch_index = 0

    def execute(self, query, params=None):
        self.calls.append((query, params))
        return self

    def fetchone(self):
        self.fetch_index += 1
        if self.withdrawn is not None and self.fetch_index == 1:
            return self.withdrawn
        if self.fetch_index == 1:
            return self.fixture
        if self.fetch_index == 2:
            return self.existing
        if self.fetch_index == 3:
            return self.inserted
        if self.fetch_index == 4:
            return self.withdrawn
        return None

    def commit(self):
        self.committed = True


def _adjudication_request(**overrides):
    values = {"fixture_id": "fixture-42", "result_status": "FT",
              "home_goals": 2, "away_goals": 1,
              "rationale": "Official competition report and match sheet agree."}
    values.update(overrides)
    return FixtureAdjudicationRequest(**values)


def test_adjudication_is_audited_and_does_not_update_provider_fixture():
    adjudication_id = uuid.uuid4()
    conn = FakeAdjudicationConnection(
        fixture={"payload": {
            "fixture_id": "fixture-42", "reconciliation_status": "score_conflict",
            "_kfi_reconciliation_evidence": [
                {"provider": "provider_a", "source_id": "a-42", "status": "FT",
                 "home_goals": 2, "away_goals": 1, "source_url": "must-not-be-stored"}
            ],
        }},
        inserted={"id": adjudication_id, "fixture_id": "fixture-42",
                  "result_status": "FT", "home_goals": 2, "away_goals": 1,
                  "rationale": "Official report verified.", "is_current": True},
    )
    result = create_fixture_adjudication(
        _adjudication_request(), admin=UserContext(id="ops-1", plan="operations_admin"), conn=conn
    )
    assert result["fixture_id"] == "fixture-42"
    assert conn.committed is True
    sql = " ".join(query for query, _ in conn.calls)
    assert "INSERT INTO kfi_fixture_adjudications" in sql
    assert "INSERT INTO kfi_admin_audit_log" in sql
    assert "UPDATE kfi_fixtures" not in sql
    inserted_params = conn.calls[2][1]
    assert "must-not-be-stored" not in inserted_params[5]


def test_adjudication_rejects_fixture_without_score_conflict():
    conn = FakeAdjudicationConnection(
        fixture={"payload": {"fixture_id": "fixture-42", "reconciliation_status": "reconciled"}}
    )
    try:
        create_fixture_adjudication(
            _adjudication_request(), admin=UserContext(id="ops-1", plan="operations_admin"), conn=conn
        )
        assert False, "Expected conflict guard."
    except HTTPException as exc:
        assert exc.status_code == 409


def test_adjudication_prevents_second_current_decision():
    conn = FakeAdjudicationConnection(
        fixture={"payload": {"fixture_id": "fixture-42", "reconciliation_status": "score_conflict"}},
        existing={"id": "already-current"},
    )
    try:
        create_fixture_adjudication(
            _adjudication_request(), admin=UserContext(id="ops-1", plan="operations_admin"), conn=conn
        )
        assert False, "Expected current-adjudication guard."
    except HTTPException as exc:
        assert exc.status_code == 409


def test_adjudication_requires_documented_rationale_and_valid_score():
    for overrides in ({"rationale": " "}, {"home_goals": 31}, {"result_status": "NS"}):
        try:
            request = _adjudication_request(**overrides)
            create_fixture_adjudication(
                request, admin=UserContext(id="ops-1", plan="operations_admin"),
                conn=FakeAdjudicationConnection()
            )
            assert False, "Expected validation guard."
        except HTTPException as exc:
            assert exc.status_code in {404, 422}


def test_withdrawal_is_audited_and_retains_adjudication_record():
    adjudication_id = uuid.uuid4()
    conn = FakeAdjudicationConnection(
        withdrawn={"id": adjudication_id, "fixture_id": "fixture-42",
                   "result_status": "FT", "home_goals": 2, "away_goals": 1}
    )
    result = withdraw_fixture_adjudication(
        adjudication_id,
        FixtureAdjudicationWithdrawal(rationale="A later official ruling superseded this decision."),
        admin=UserContext(id="ops-1", plan="operations_admin"), conn=conn
    )
    assert result["withdrawn"] is True
    assert conn.committed is True
    sql = " ".join(query for query, _ in conn.calls)
    assert "UPDATE kfi_fixture_adjudications" in sql
    assert "INSERT INTO kfi_admin_audit_log" in sql
