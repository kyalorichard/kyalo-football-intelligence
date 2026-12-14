from app.main import UserContext, admin_ai_entity_review


class AIEntityReviewConnection:
    def __init__(self, available=True, rows=None):
        self.available = available
        self.rows = rows or []
        self.query = ""
        self.params = None

    def execute(self, query, params=None):
        self.query = query
        self.params = params
        return self

    def fetchone(self):
        return {"available": self.available}

    def fetchall(self):
        return self.rows


def test_admin_ai_entity_review_returns_only_unresolved_events_and_safe_links():
    conn = AIEntityReviewConnection(rows=[
        {"payload": {
            "event_type": "injury", "team": "United", "person": "Player A",
            "entity_resolution_status": "ambiguous",
            "evidence": "Publisher source evidence.",
            "source_url": "https://news.example.org/story/1",
            "evidence_key": "evidence-1",
            "published_at_utc": "2026-12-14T08:00:00+00:00",
        }},
        {"payload": {
            "event_type": "suspension", "team": "Unknown FC",
            "entity_resolution_status": "needs_review",
            "source_url": "http://unsafe.example.org/story/2",
        }},
        {"payload": {
            "event_type": "injury", "team": "Bad URL FC",
            "entity_resolution_status": "needs_review",
            "source_url": "https://news.example.org:invalid/story/3",
        }},
    ])

    result = admin_ai_entity_review(
        limit=25,
        admin=UserContext(id="ops-review", plan="operations_admin"),
        conn=conn,
    )

    assert conn.params == (25,)
    assert result["configured"] is True
    assert result["count"] == 3
    assert result["items"][0]["source_url"] == "https://news.example.org/story/1"
    assert result["items"][0]["published_at_utc"] == "2026-12-14T08:00:00+00:00"
    assert result["items"][1]["source_url"] is None
    assert result["items"][2]["source_url"] is None


def test_admin_ai_entity_review_handles_missing_event_table():
    result = admin_ai_entity_review(
        limit=50,
        admin=UserContext(id="ops-review", plan="operations_admin"),
        conn=AIEntityReviewConnection(available=False),
    )

    assert result == {"configured": False, "count": 0, "items": []}
