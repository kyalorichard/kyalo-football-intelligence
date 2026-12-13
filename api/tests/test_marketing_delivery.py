from datetime import datetime, timezone

from scripts.email_outbox_worker import deliver_batch


class Result:
    def __init__(self, rows=None, row=None):
        self.rows = rows or []
        self.row = row

    def fetchall(self):
        return self.rows

    def fetchone(self):
        return self.row


class FakeConnection:
    def __init__(self, consent=True):
        self.consent = consent
        self.calls = []
        self.committed = False
        self.item = {
            "id": "outbox-1",
            "user_id": "user-1",
            "recipient_email": "member@example.com",
            "subject": "KFI update",
            "payload": {"message": "A product update", "unsubscribe_url": "https://kfi.example/unsubscribe?token=x"},
            "attempts": 0,
            "template_key": "marketing_campaign",
            "marketing_campaign_id": "campaign-1",
        }

    def execute(self, query, params):
        self.calls.append((query, params))
        if "SELECT o.id" in query:
            return Result(rows=[self.item])
        if "SELECT email_marketing_opt_in" in query:
            return Result(row={"email_marketing_opt_in": self.consent})
        if "SELECT status,starts_at,ends_at" in query:
            return Result(row={"status": "active", "starts_at": None, "ends_at": None})
        return Result()

    def commit(self):
        self.committed = True


class Response:
    status_code = 200


class FakeClient:
    def __init__(self):
        self.sent = []

    def post(self, *args, **kwargs):
        self.sent.append(kwargs["json"])
        return Response()


def test_marketing_message_is_suppressed_after_consent_is_withdrawn():
    conn = FakeConnection(consent=False)
    client = FakeClient()
    result = deliver_batch(
        conn, client, api_key="key", sender="KFI <mail@example.com>",
        supabase_url="https://auth.example", service_role_key="service",
    )
    assert result["skipped"] == 1
    assert result["sent"] == 0
    assert client.sent == []
    assert any("Marketing consent withdrawn before delivery" in query for query, _ in conn.calls)
    assert conn.committed
    assert any("SET status='sending', updated_at=NOW()" in query for query, _ in conn.calls)


def test_marketing_message_is_sent_only_after_live_consent_check():
    conn = FakeConnection(consent=True)
    client = FakeClient()
    result = deliver_batch(
        conn, client, api_key="key", sender="KFI <mail@example.com>",
        supabase_url="https://auth.example", service_role_key="service",
    )
    assert result["sent"] == 1
    assert len(client.sent) == 1
    assert conn.committed
    assert any("SET status='sending', updated_at=NOW()" in query for query, _ in conn.calls)
    assert any("INSERT INTO kfi_marketing_events" in query for query, _ in conn.calls)
