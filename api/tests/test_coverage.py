from datetime import datetime, timezone

from app.main import coverage


class FakeConnection:
    def __init__(self):
        self.calls = 0

    def execute(self, query):
        self.calls += 1
        if self.calls == 1:
            return self
        if self.calls == 2:
            return self
        if self.calls == 3:
            return self
        if self.calls == 4:
            return self
        return self

    def fetchone(self):
        return {
            "fixtures": 125,
            "countries": 4,
            "competitions": 9,
            "seasons": 3,
            "last_database_update": datetime(2026, 12, 13, tzinfo=timezone.utc),
            "last_provider_retrieval": "2026-12-13T02:15:00+00:00",
        }

    def fetchall(self):
        if self.calls == 2:
            return [{"country": "Kenya", "fixtures": 50, "competitions": 3, "seasons": 2}]
        if self.calls == 3:
            return [{"country": "Kenya", "competition": "Premier League", "fixtures": 50,
                     "seasons": 2, "last_retrieval": "2026-12-13T02:15:00+00:00"}]
        if self.calls == 4:
            return [
                {"country": "Kenya", "competition": "Premier League", "season": "2024-25", "fixtures": 25},
                {"country": "Kenya", "competition": "Premier League", "season": "2025-26", "fixtures": 25},
            ]
        return [{"source": "openfootball", "fixtures": 125}]


def test_coverage_reports_only_stored_catalogue_dimensions():
    result = coverage(conn=FakeConnection())

    assert result["summary"]["fixtures"] == 125
    assert result["summary"]["countries"] == 4
    assert result["countries"][0]["country"] == "Kenya"
    assert result["competitions"][0]["competition"] == "Premier League"
    assert result["sources"][0] == {"source": "openfootball", "fixtures": 125}
    assert [row["season"] for row in result["season_coverage"]] == ["2024-25", "2025-26"]
    assert sum(row["fixtures"] for row in result["season_coverage"]) == 50
    assert "do not represent all competitions available worldwide" in result["coverage_note"]
