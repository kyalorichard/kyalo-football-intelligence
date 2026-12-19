from fastapi import HTTPException
import pytest

from app.main import AITeamAliasCreate, UserContext, admin_ai_entity_review, admin_create_ai_team_alias


class AIEntityReviewConnection:
    def __init__(self, available=True, rows=None):
        self.available = available
        self.rows = rows or []
        self.query = ""
        self.params = None
        self.calls = []

    def execute(self, query, params=None):
        self.query = query
        self.params = params
        self.calls.append((query, params))
        return self

    def fetchone(self):
        return {"available": self.available}

    def fetchall(self):
        if "FROM kfi_ai_events" in self.query:
            return self.rows
        return [{"team_name": "Manchester United", "identity_key": "team-1"}]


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

    assert any("LIMIT %s" in query and params == (25,) for query, params in conn.calls)
    assert result["configured"] is True
    assert result["count"] == 3
    assert result["canonical_teams"][0]["team_identity_key"] == "team-1"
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


class AITeamAliasConnection:
    def __init__(self, existing_alias=None, alias_table=True, event_table=True):
        self.existing_alias = existing_alias
        self.alias_table = alias_table
        self.event_table = event_table
        self.query = ""
        self.params = None
        self.calls = []
        self.committed = False

    def execute(self, query, params=None):
        self.query = query
        self.params = params
        self.calls.append((query, params))
        return self

    def fetchone(self):
        if "to_regclass" in self.query:
            return {"available": self.alias_table if "kfi_ai_team_aliases" in str(self.params) else self.event_table}
        if "SELECT team_identity_key FROM kfi_ai_team_aliases" in self.query:
            return self.existing_alias
        if "UPDATE kfi_ai_events" in self.query:
            return {"record_key": "event-updated"}
        return None

    def fetchall(self):
        if "SELECT DISTINCT team_name" in self.query:
            if "identity_key" in self.query:
                return [{"team_name": "Manchester United", "identity_key": "team-1"}]
            return [{"team_name": "Manchester United"}]
        if "SELECT record_key, payload FROM kfi_ai_events" in self.query:
            return [
                {"record_key": "event-1", "payload": {"team": "Man Utd"}},
                {"record_key": "event-2", "payload": {"team": "Man Utd"}},
            ]
        return []

    def commit(self):
        self.committed = True


def test_admin_can_create_alias_and_resolve_existing_evidence():
    conn = AITeamAliasConnection()

    result = admin_create_ai_team_alias(
        AITeamAliasCreate(alias_name="Man Utd", team_identity_key="team-1"),
        admin=UserContext(id="ops-alias", plan="operations_admin"),
        conn=conn,
    )

    assert result["alias_key"] == "man utd"
    assert result["canonical_team_name"] == "Manchester United"
    assert result["events_resolved"] == 2
    assert result["idempotent"] is False
    assert conn.committed is True
    assert any("INSERT INTO kfi_ai_team_aliases" in query for query, _ in conn.calls)
    assert any("UPDATE kfi_ai_events" in query for query, _ in conn.calls)


def test_admin_alias_create_is_idempotent_for_same_canonical_identity():
    conn = AITeamAliasConnection(existing_alias={"team_identity_key": "team-1"})

    result = admin_create_ai_team_alias(
        AITeamAliasCreate(alias_name="Man Utd", team_identity_key="team-1"),
        admin=UserContext(id="ops-alias", plan="operations_admin"),
        conn=conn,
    )

    assert result["idempotent"] is True
    assert result["events_resolved"] == 0
    assert conn.committed is False


def test_admin_alias_create_requires_migration_025():
    conn = AITeamAliasConnection(alias_table=False)

    with pytest.raises(HTTPException) as exc:
        admin_create_ai_team_alias(
            AITeamAliasCreate(alias_name="Man Utd", team_identity_key="team-1"),
            admin=UserContext(id="ops-alias", plan="operations_admin"),
            conn=conn,
        )

    assert exc.value.status_code == 503
