from app.main import app, readiness, settings


class ReadyConnection:
    def execute(self, query):
        assert query == "SELECT 1"
        return self

    def fetchone(self):
        return (1,)


def test_readiness_probe_checks_database_and_reports_optional_integrations(monkeypatch):
    monkeypatch.setattr(settings, "supabase_url", "https://example.supabase.co")
    monkeypatch.setattr(settings, "supabase_anon_key", "public-anon-key")
    monkeypatch.setattr(settings, "payments_enabled", False)
    monkeypatch.setattr(settings, "pesapal_consumer_key", "")
    monkeypatch.setattr(settings, "pesapal_consumer_secret", "")
    monkeypatch.setattr(settings, "pesapal_ipn_id", "")

    result = readiness(ReadyConnection())

    assert result["status"] == "ready"
    assert result["checks"] == {
        "database": "ok",
        "authentication": "configured",
        "payments": "disabled",
    }


def test_readiness_route_is_registered():
    assert any(route.path == "/ready" for route in app.routes)
