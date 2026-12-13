from datetime import datetime, timedelta, timezone

from scripts.subscription_reminders import create_expiry_reminders


class FakeResult:
    def __init__(self, rowcount=0, rows=None):
        self.rowcount = rowcount
        self.rows = rows or []

    def fetchall(self):
        return self.rows


class FakeConnection:
    def __init__(self, rows, insert_rowcounts=None):
        self.rows = rows
        self.insert_rowcounts = list(insert_rowcounts or [])
        self.calls = []
        self.committed = False

    def execute(self, query, params):
        self.calls.append((query, params))
        if "UPDATE kfi_subscriptions" in query:
            return FakeResult(rows=[])
        if "SELECT id, user_id, plan" in query:
            return self
        return FakeResult(self.insert_rowcounts.pop(0) if self.insert_rowcounts else 1)

    def fetchall(self):
        return self.rows

    def commit(self):
        self.committed = True


def test_creates_due_reminders_for_one_three_and_seven_day_windows():
    now = datetime(2026, 12, 13, 9, tzinfo=timezone.utc)
    rows = [
        {"id": "sub-7", "user_id": "user-7", "plan": "starter",
         "current_period_end": now + timedelta(days=7)},
        {"id": "sub-3", "user_id": "user-3", "plan": "vip",
         "current_period_end": now + timedelta(days=3)},
        {"id": "sub-1", "user_id": "user-1", "plan": "professional",
         "current_period_end": now + timedelta(days=1)},
    ]
    conn = FakeConnection(rows)
    assert create_expiry_reminders(conn, now) == 3
    assert len(conn.calls) == 8
    assert "UPDATE kfi_subscriptions" in conn.calls[0][0]\n    assert all("ON CONFLICT (event_key) DO NOTHING" in call[0] for call in conn.calls[2:])
    assert conn.committed


def test_retries_are_safe_when_event_keys_already_exist():
    now = datetime(2026, 12, 13, 9, tzinfo=timezone.utc)
    row = {"id": "sub-1", "user_id": "user-1", "plan": "starter",
           "current_period_end": now + timedelta(days=1)}
    conn = FakeConnection([row], insert_rowcounts=[0])
    assert create_expiry_reminders(conn, now) == 0
    assert conn.committed


def test_naive_datetime_is_rejected():
    conn = FakeConnection([])
    try:
        create_expiry_reminders(conn, datetime(2026, 12, 13))
    except ValueError as exc:
        assert "timezone-aware" in str(exc)
    else:
        raise AssertionError("Expected naive datetime to be rejected")

class ExpiryConnection(FakeConnection):
    def execute(self, query, params):
        self.calls.append((query, params))
        if "UPDATE kfi_subscriptions" in query:
            return FakeResult(rows=[{
                "id": "expired-sub", "user_id": "expired-user", "plan": "starter",
                "current_period_end": datetime(2026, 12, 12, 9, tzinfo=timezone.utc),
            }])
        if "SELECT id, user_id, plan" in query:
            return FakeResult(rows=[])
        return FakeResult(1)


def test_expired_subscription_is_deactivated_and_email_is_queued():
    now = datetime(2026, 12, 13, 9, tzinfo=timezone.utc)
    conn = ExpiryConnection([])
    assert create_expiry_reminders(conn, now) == 0
    assert "UPDATE kfi_subscriptions" in conn.calls[0][0]
    assert any("INSERT INTO kfi_notifications" in query for query, _ in conn.calls)
    assert any("INSERT INTO kfi_email_outbox" in query for query, _ in conn.calls)
    assert conn.committed
