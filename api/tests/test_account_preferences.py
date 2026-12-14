import pytest
from fastapi import HTTPException

from app.main import (
    UserContext, WatchlistItemRequest, AlertPreferencesRequest,
    get_watchlist, save_watchlist_item, delete_watchlist_item,
    get_alert_preferences, update_alert_preferences,
)


class FakeConnection:
    def __init__(self, one=None, many=None):
        self.one = list(one or [])
        self.many = list(many or [])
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


def test_watchlist_is_scoped_to_signed_in_user():
    user = UserContext(id="00000000-0000-0000-0000-000000000101")
    conn = FakeConnection(many=[{"entity_type": "team", "entity_key": "42"}])
    result = get_watchlist(user=user, conn=conn)
    assert result["count"] == 1
    assert "WHERE user_id = %s" in conn.calls[0][0]
    assert conn.calls[0][1] == (user.id,)


def test_watchlist_upsert_is_owned_by_user_and_idempotent_key():
    user = UserContext(id="00000000-0000-0000-0000-000000000102")
    saved = {"entity_type": "team", "entity_key": "42", "entity_label": "Arsenal"}
    conn = FakeConnection(one=[saved])
    result = save_watchlist_item(
        WatchlistItemRequest(entity_type="team", entity_key="42", entity_label="Arsenal"),
        user=user, conn=conn,
    )
    query, params = conn.calls[0]
    assert "ON CONFLICT (user_id, entity_type, entity_key)" in query
    assert params[0] == user.id
    assert result["entity_key"] == "42"
    assert conn.committed


def test_watchlist_rejects_unsupported_entity_type():
    user = UserContext(id="00000000-0000-0000-0000-000000000103")
    with pytest.raises(HTTPException) as exc:
        save_watchlist_item(
            WatchlistItemRequest(entity_type="player", entity_key="7", entity_label="Player"),
            user=user, conn=FakeConnection(),
        )
    assert exc.value.status_code == 422


def test_watchlist_delete_is_scoped_and_returns_not_found():
    user = UserContext(id="00000000-0000-0000-0000-000000000104")
    conn = FakeConnection(one=[{"id": "watch-1"}])
    result = delete_watchlist_item("team", "42", user=user, conn=conn)
    assert result == {"deleted": True}
    assert "user_id = %s" in conn.calls[0][0]
    assert conn.calls[0][1] == (user.id, "team", "42")
    assert conn.committed


def test_alert_preferences_return_safe_defaults_without_row():
    user = UserContext(id="00000000-0000-0000-0000-000000000105")
    result = get_alert_preferences(user=user, conn=FakeConnection())
    assert result["match_kickoff"] is True
    assert result["email_enabled"] is False
    assert result["timezone"] == "UTC"


def test_alert_preferences_require_quiet_hour_bounds():
    user = UserContext(id="00000000-0000-0000-0000-000000000106")
    conn = FakeConnection(one=[None])
    with pytest.raises(HTTPException) as exc:
        update_alert_preferences(
            AlertPreferencesRequest(quiet_hours_enabled=True),
            user=user, conn=conn,
        )
    assert exc.value.status_code == 422
    assert not conn.committed


def test_alert_preferences_upsert_merges_existing_values():
    user = UserContext(id="00000000-0000-0000-0000-000000000107")
    returned = {
        "match_kickoff": False, "match_status": True, "prediction_updates": True,
        "settlement_updates": True, "in_app_enabled": True, "email_enabled": False,
        "quiet_hours_enabled": False, "quiet_hours_start": None,
        "quiet_hours_end": None, "timezone": "Africa/Nairobi",
    }
    conn = FakeConnection(one=[None, returned])
    result = update_alert_preferences(
        AlertPreferencesRequest(match_kickoff=False, timezone="Africa/Nairobi"),
        user=user, conn=conn,
    )
    assert result["match_kickoff"] is False
    assert result["timezone"] == "Africa/Nairobi"
    assert conn.committed
    assert "ON CONFLICT (user_id)" in conn.calls[1][0]


def test_alert_preferences_reject_zero_length_quiet_hours():
    user = UserContext(id="00000000-0000-0000-0000-000000000108")
    conn = FakeConnection(one=[None])
    with pytest.raises(HTTPException) as exc:
        update_alert_preferences(
            AlertPreferencesRequest(
                quiet_hours_enabled=True,
                quiet_hours_start="22:00",
                quiet_hours_end="22:00",
            ),
            user=user, conn=conn,
        )
    assert exc.value.status_code == 422


def test_alert_preferences_accept_postgres_time_format_on_round_trip():
    user = UserContext(id="00000000-0000-0000-0000-000000000109")
    returned = {
        "match_kickoff": True, "match_status": True, "prediction_updates": True,
        "settlement_updates": True, "in_app_enabled": True, "email_enabled": False,
        "quiet_hours_enabled": True, "quiet_hours_start": "22:00:00",
        "quiet_hours_end": "07:00:00", "timezone": "Africa/Nairobi",
    }
    conn = FakeConnection(one=[None, returned])
    update_alert_preferences(
        AlertPreferencesRequest(
            quiet_hours_enabled=True,
            quiet_hours_start="22:00:00",
            quiet_hours_end="07:00:00",
        ),
        user=user, conn=conn,
    )
    assert conn.calls[1][1][8] == "22:00"
    assert conn.calls[1][1][9] == "07:00"
