import pytest
from fastapi import HTTPException

from app.main import (
    UserContext, SavedPredictionRequest, get_saved_prediction_history,
    save_prediction_to_history, remove_saved_prediction,
)


class FakeConnection:
    def __init__(self, one=None, many=None):
        self.one = list(one or [])
        self.many = many or []
        self.calls = []
        self.committed = False

    def execute(self, query, params=None):
        self.calls.append((query, params))
        return self

    def fetchone(self):
        return self.one.pop(0) if self.one else None

    def fetchall(self):
        return self.many

    def commit(self):
        self.committed = True


def test_saved_prediction_history_is_user_scoped_and_returns_ledger_payload():
    user = UserContext(id="00000000-0000-0000-0000-000000000201")
    payload = {"prediction_id": "p-1", "fixture_id": "f-1", "p_home": 0.6}
    conn = FakeConnection(many=[{
        "prediction_id": "p-1", "fixture_id": "f-1",
        "saved_at": "2026-12-14T10:00:00Z", "payload": payload,
    }])
    result = get_saved_prediction_history(user=user, conn=conn)
    assert result["count"] == 1
    assert result["items"][0]["p_home"] == 0.6
    assert "s.user_id = %s" in conn.calls[0][0]
    assert conn.calls[0][1][0] == user.id


def test_save_prediction_validates_ledger_record_then_upserts_user_bookmark():
    user = UserContext(id="00000000-0000-0000-0000-000000000202")
    conn = FakeConnection(one=[
        {"payload": {"prediction_id": "p-1", "fixture_id": "f-1"}},
        {"prediction_id": "p-1", "fixture_id": "f-1", "saved_at": "now"},
    ])
    result = save_prediction_to_history(
        SavedPredictionRequest(prediction_id="p-1", fixture_id="f-1"),
        user=user, conn=conn,
    )
    assert result["prediction_id"] == "p-1"
    assert "ON CONFLICT (user_id,prediction_id)" in conn.calls[1][0]
    assert conn.calls[1][1][0] == user.id
    assert conn.committed


def test_save_prediction_rejects_unknown_prediction():
    user = UserContext(id="00000000-0000-0000-0000-000000000203")
    with pytest.raises(HTTPException) as exc:
        save_prediction_to_history(
            SavedPredictionRequest(prediction_id="missing", fixture_id="f-1"),
            user=user, conn=FakeConnection(one=[None]),
        )
    assert exc.value.status_code == 404


def test_remove_saved_prediction_is_scoped_to_owner():
    user = UserContext(id="00000000-0000-0000-0000-000000000204")
    conn = FakeConnection(one=[{"prediction_id": "p-1"}])
    assert remove_saved_prediction("p-1", user=user, conn=conn) == {"deleted": True}
    assert "user_id=%s AND prediction_id=%s" in conn.calls[0][0]
    assert conn.calls[0][1] == (user.id, "p-1")
    assert conn.committed
