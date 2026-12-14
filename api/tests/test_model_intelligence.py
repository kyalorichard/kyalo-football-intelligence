from app.main import UserContext, admin_model_intelligence


class FakeConnection:
    def __init__(self):
        self.calls = 0

    def execute(self, query):
        self.calls += 1
        return self

    def fetchall(self):
        if self.calls == 1:
            return [
                {"country": "England", "competition": "Premier League",
                 "fixture_count": 380, "season_count": 1,
                 "season_labels": ["2026"], "missing_season": 0},
                {"country": "Spain", "competition": "La Liga",
                 "fixture_count": 760, "season_count": 2,
                 "season_labels": ["2025", "2026"], "missing_season": 0},
                {"country": "Unknown", "competition": "Unspecified",
                 "fixture_count": 12, "season_count": 0,
                 "season_labels": [], "missing_season": 12},
            ]
        return []


def test_admin_model_intelligence_reports_season_depth_and_metadata_gaps():
    result = admin_model_intelligence(
        admin=UserContext(id="admin", plan="super_admin"),
        conn=FakeConnection(),
    )

    assert result["summary"]["seasons"] == 2
    assert result["summary"]["competitions"] == 3
    assert result["summary"]["single_season_competitions"] == 1
    assert result["summary"]["multi_season_competitions"] == 1
    assert result["summary"]["missing_season_competitions"] == 1
    coverage = {row["competition"]: row for row in result["competition_coverage"]}
    assert coverage["Premier League"]["coverage_status"] == "single_season"
    assert coverage["La Liga"]["seasons"] == ["2025", "2026"]
    assert coverage["Unspecified"]["missing_season"] == 12
