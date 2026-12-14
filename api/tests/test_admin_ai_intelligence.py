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


class ConfiguredAIAdminConnection:
    def __init__(self):
        self.query = ""

    def execute(self, query, params=None):
        self.query = query
        return self

    def fetchone(self):
        if "to_regclass" in self.query:
            return {"available": True}
        if "SELECT COUNT(*) AS total" in self.query:
            return {"total": 4}
        if "FROM kfi_ai_news_evidence" in self.query:
            return {
                "extraction_succeeded": 12, "extraction_failed": 2,
                "input_tokens": 1800, "output_tokens": 500, "total_tokens": 2300,
                "average_latency_ms": 412.5,
            }
        if "FROM kfi_ai_events" in self.query:
            return {"events_total": 10, "events_with_source_evidence": 9,\n                    "exact_entity_matches": 7, "ambiguous_entities": 1, "entities_needing_review": 2}
        if "FROM kfi_ml_experiment_runs" in self.query and "SELECT payload" in self.query:
            return {"payload": {"status": "research_only"}}
        return {"total": 4}


def test_admin_ai_intelligence_reports_token_latency_and_source_coverage():
    result = admin_ai_intelligence(
        admin=UserContext(id="ops-observability", plan="operations_admin"),
        conn=ConfiguredAIAdminConnection(),
    )

    assert result["news_observability"]["extraction_succeeded"] == 12
    assert result["news_observability"]["extraction_failed"] == 2
    assert result["news_observability"]["total_tokens"] == 2300
    assert result["news_observability"]["average_latency_ms"] == 412.5
    assert result["news_observability"]["events_total"] == 10
    assert result["news_observability"]["source_link_coverage_pct"] == 90.0
    assert result["news_observability"]["exact_entity_matches"] == 7
    assert result["news_observability"]["ambiguous_entities"] == 1
    assert result["news_observability"]["entities_needing_review"] == 2
