from datetime import date

import pytest
from fastapi import HTTPException

from app.main import fixtures


class FixtureSearchConnection:
    def __init__(self):
        self.calls = []

    def execute(self, query, params):
        self.calls.append((query, params))
        return self

    def fetchone(self):
        return {"total": 63}

    def fetchall(self):
        return [
            {"payload": {"fixture_id": "101", "season": "2025-26", "home_team": "Manchester United"}},
            {"payload": {"fixture_id": "102", "season": "2025-26", "home_team": "United FC"}},
        ]


def test_fixture_search_filters_season_and_preserves_pagination():
    conn = FixtureSearchConnection()

    result = fixtures(
        days=7,
        limit=25,
        offset=50,
        date_from=date(2026, 1, 1),
        date_to=date(2026, 12, 31),
        competition="Premier League",
        country="England",
        season="2025-26",
        status="NS",
        q="United",
        conn=conn,
    )

    assert len(conn.calls) == 2
    count_sql, count_params = conn.calls[0]
    page_sql, page_params = conn.calls[1]
    assert "COALESCE(payload->>'season', '') ILIKE %s" in count_sql
    assert "COALESCE(payload->>'season', '') ILIKE %s" in page_sql
    assert count_params == page_params[:13]
    assert count_params[6:8] == ("%2025-26%", "%2025-26%")
    assert page_params[-2:] == (25, 50)
    assert result["count"] == 63
    assert result["limit"] == 25
    assert result["offset"] == 50
    assert result["items"][0]["fixture_id"] == "101"


def test_fixture_search_rejects_reversed_date_range_before_database_access():
    conn = FixtureSearchConnection()

    with pytest.raises(HTTPException) as exc:
        fixtures(
            date_from=date(2026, 12, 31),
            date_to=date(2026, 1, 1),
            conn=conn,
        )

    assert exc.value.status_code == 422
    assert conn.calls == []
