from datetime import datetime, timezone

from app.main import UserContext, admin_capabilities, admin_football_integrity


class FakeIntegrityConnection:
    def __init__(self, row):
        self.row = row
        self.query = ""

    def execute(self, query):
        self.query = query
        return self

    def fetchone(self):
        return self.row


def test_football_integrity_reports_missing_and_orphaned_records():
    conn = FakeIntegrityConnection({
        "upcoming_fixtures": 12,
        "upcoming_without_prediction": 2,
        "completed_not_settled": 1,
        "orphan_predictions": 3,
        "duplicate_prediction_fixtures": 0,
        "latest_prediction_at": datetime(2026, 12, 14, tzinfo=timezone.utc),
    })
    result = admin_football_integrity(
        admin=UserContext(id="admin-1", plan="operations_admin"), conn=conn
    )
    assert result["status"] == "attention_required"
    assert result["upcoming_without_prediction"] == 2
    assert result["completed_not_settled"] == 1
    assert "kfi_prediction_ledger" in conn.query
    assert "GROUP BY fixture_id, model_version" in conn.query


def test_football_integrity_returns_ok_when_ledgers_are_consistent():
    conn = FakeIntegrityConnection({
        "upcoming_fixtures": 8,
        "upcoming_without_prediction": 0,
        "completed_not_settled": 0,
        "orphan_predictions": 0,
        "duplicate_prediction_fixtures": 0,
        "latest_prediction_at": None,
    })
    result = admin_football_integrity(
        admin=UserContext(id="admin-2", plan="operations_admin"), conn=conn
    )
    assert result["status"] == "ok"


def test_admin_capabilities_are_scoped_to_role():
    result = admin_capabilities(admin=UserContext(id="admin-3", plan="finance_admin"))
    assert "payments" in result["capabilities"]
    assert "advertising" not in result["capabilities"]

def test_unknown_admin_role_has_no_capabilities():
    result = admin_capabilities(admin=UserContext(id="admin-4", plan="unknown_role"))
    assert result["capabilities"] == []
