import uuid

from app.main import _record_ad_event


class FakeResult:
    def __init__(self, row):
        self.row = row

    def fetchone(self):
        return self.row


class FakeConnection:
    def __init__(self, insert_result):
        self.insert_result = insert_result
        self.calls = []
        self.committed = False

    def execute(self, query, params=None):
        self.calls.append((query, params))
        if "SELECT id, placement FROM kfi_ad_campaigns" in query:
            return FakeResult({"id": params[0], "placement": "homepage"})
        if "INSERT INTO kfi_ad_events" in query:
            return FakeResult(self.insert_result)
        if "UPDATE kfi_ad_campaigns SET impressions" in query:
            return FakeResult(None)
        raise AssertionError(f"Unexpected SQL in advertising event test: {query}")

    def commit(self):
        self.committed = True


def test_ad_impression_increments_only_for_a_new_event():
    campaign_id = uuid.uuid4()
    conn = FakeConnection({"campaign_id": campaign_id})

    recorded = _record_ad_event(campaign_id, "impression", "impression:1234567890abcdef", conn)

    assert recorded is True
    assert any("UPDATE kfi_ad_campaigns SET impressions" in query for query, _ in conn.calls)
    assert conn.committed is True


def test_duplicate_ad_event_does_not_increment_counter():
    campaign_id = uuid.uuid4()
    conn = FakeConnection(None)

    recorded = _record_ad_event(campaign_id, "click", "click:1234567890abcdef", conn)

    assert recorded is False
    assert not any("UPDATE kfi_ad_campaigns SET clicks" in query for query, _ in conn.calls)
    assert conn.committed is True
