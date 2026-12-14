from datetime import datetime, timezone

from scripts.match_alert_worker import _entity_keys, _notify, _quiet_until, _kickoff_datetime


def test_alert_matching_uses_team_and_competition_identifiers():
    teams, competitions = _entity_keys({
        "home_id": 10, "away_id": 20, "home_team": "Home FC",
        "away_team": "Away FC", "league_id": 39, "league": "Premier League",
    })
    assert teams == {"10", "20", "Home FC", "Away FC"}
    assert competitions == {"39", "Premier League"}


class FakeConnection:
    def __init__(self):
        self.calls = []

    def execute(self, query, params):
        self.calls.append((query, params))
        return self

    def fetchone(self):
        return {"id": "notification-1"}


def test_notification_dispatch_is_idempotent_and_respects_in_app_channel():
    conn = FakeConnection()
    user = {"user_id": "user-1", "in_app_enabled": True, "email_enabled": False}
    created = _notify(
        conn, user, kind="match_alert", title="Match update",
        message="Match status changed.", event_key="event-1",
    )
    assert created is True
    assert len(conn.calls) == 1
    assert "ON CONFLICT (event_key) DO NOTHING" in conn.calls[0][0]


def test_notification_dispatch_does_not_write_when_all_channels_disabled():
    conn = FakeConnection()
    user = {"user_id": "user-1", "in_app_enabled": False, "email_enabled": False}
    created = _notify(
        conn, user, kind="match_alert", title="Match update",
        message="Match status changed.", event_key="event-2",
    )
    assert created is False
    assert conn.calls == []


def test_quiet_hours_defer_overnight_alert_until_local_morning():
    user = {
        "quiet_hours_enabled": True,
        "quiet_hours_start": "22:00",
        "quiet_hours_end": "07:00",
        "timezone": "Africa/Nairobi",
    }
    now = datetime(2026, 12, 14, 20, 0, tzinfo=timezone.utc)
    assert _quiet_until(user, now) == datetime(2026, 12, 15, 4, 0, tzinfo=timezone.utc)


def test_quiet_hours_do_not_defer_during_allowed_local_period():
    user = {
        "quiet_hours_enabled": True,
        "quiet_hours_start": "22:00",
        "quiet_hours_end": "07:00",
        "timezone": "Africa/Nairobi",
    }
    now = datetime(2026, 12, 14, 7, 0, tzinfo=timezone.utc)
    assert _quiet_until(user, now) is None


def test_kickoff_parser_requires_timezone_or_explicit_local_timezone():
    aware = _kickoff_datetime({"date": "2026-12-15T12:00:00Z"})
    assert aware == datetime(2026, 12, 15, 12, 0, tzinfo=timezone.utc)
    local = _kickoff_datetime({
        "date": "2026-12-15",
        "kickoff_time_local": "15:00",
        "kickoff_timezone": "Africa/Nairobi",
    })
    assert local == datetime(2026, 12, 15, 12, 0, tzinfo=timezone.utc)
    assert _kickoff_datetime({"date": "2026-12-15"}) is None
