from app.main import UserContext, admin_ai_intelligence


class FakeAIAdminConnection:
    def __init__(self):
        self.query = ""

    def execute(self, query, params=None):
        self.query = query
        return self

    def fetchone(self):
        if "to_regclass" in self.query:
            return {"available": False}
        return {"total": 0}


def test_admin_ai_intelligence_reports_registry_without_secrets(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "secret-openai-key")
    monkeypatch.setenv("FOOTBALL_DATA_TOKEN", "secret-provider-key")
    result = admin_ai_intelligence(
        admin=UserContext(id="ops-1", plan="operations_admin"),
        conn=FakeAIAdminConnection(),
    )
    assert result["openai"]["configured"] is True
    assert result["experimental_models"][0]["promotion_eligible"] is False
    assert any(source["key"] == "openfootball" and source["enabled"] for source in result["sources"])
    assert "secret-openai-key" not in str(result)
    assert "secret-provider-key" not in str(result)
    assert result["persistence"]["news_evidence_records"] == 0
    assert "Read-only diagnostics" in result["note"]


def test_admin_ai_intelligence_marks_optional_services_unconfigured(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("FOOTBALL_DATA_TOKEN", raising=False)
    result = admin_ai_intelligence(
        admin=UserContext(id="ops-2", plan="operations_admin"),
        conn=FakeAIAdminConnection(),
    )
    assert result["openai"]["configured"] is False
    football_data = next(source for source in result["sources"] if source["key"] == "football_data_org")
    assert football_data["configured"] is False
    assert football_data["enabled"] is False
