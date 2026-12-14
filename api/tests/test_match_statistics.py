from app.main import fixture_statistics


class FakeStatsConnection:
    def __init__(self, table, rows=None):
        self.table = table
        self.rows = rows or []
        self.calls = []

    def execute(self, query, params=None):
        self.calls.append((query, params))
        return self

    def fetchone(self):
        return {"table_name": self.table}

    def fetchall(self):
        return [{"payload": row} for row in self.rows]


def test_match_statistics_are_returned_when_table_exists():
    rows = [
        {"fixture_id": "123", "team_id": "1", "shots": 10, "corners": 4},
        {"fixture_id": "123", "team_id": "2", "shots": 7, "corners": 2},
    ]
    conn = FakeStatsConnection("kfi_team_match_stats", rows)
    result = fixture_statistics(conn, "123", {"home_id": "2", "away_id": "1"})
    assert result == list(reversed(rows))
    assert "payload->>'fixture_id' = %s" in conn.calls[1][0]
    assert conn.calls[1][1] == ("123",)


def test_match_statistics_gracefully_handle_missing_optional_table():
    conn = FakeStatsConnection(None)
    assert fixture_statistics(conn, "123") == []
    assert len(conn.calls) == 1
