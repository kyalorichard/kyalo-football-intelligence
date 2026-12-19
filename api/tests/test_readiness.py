from fastapi import HTTPException
import pytest

from app.main import app, readiness, settings


REQUIRED_TABLES = {
    "kfi_fixtures", "kfi_prediction_ledger", "kfi_fixture_adjudications",
    "kfi_subscriptions", "kfi_payment_orders", "kfi_payment_events",
    "kfi_payment_reconciliations", "kfi_api_keys",
    "kfi_subscription_cancellation_requests", "kfi_refund_requests",
    "kfi_admin_users", "kfi_admin_audit_log", "kfi_service_catalog",
    "kfi_ad_campaigns", "kfi_ad_events", "kfi_advertiser_invoices",
    "kfi_support_tickets", "kfi_support_messages", "kfi_platform_settings",
    "kfi_notifications", "kfi_email_outbox",
    "kfi_marketing_campaigns", "kfi_marketing_events",
    "kfi_marketing_preferences", "kfi_marketing_unsubscribe_tokens",
    "kfi_marketing_consent_events", "kfi_referral_codes",
    "kfi_user_watchlist", "kfi_user_alert_preferences",
    "kfi_fixture_alert_state", "kfi_user_prediction_alert_state",
    "kfi_pending_alerts", "kfi_user_kickoff_alert_state",
    "kfi_user_saved_predictions", "kfi_referral_redemptions",
    "kfi_data_provenance", "kfi_feature_snapshots", "kfi_model_experiments",
    "kfi_model_registry", "kfi_model_registry_audit", "kfi_model_comparisons",
    "kfi_model_artifacts", "kfi_model_serving_audit", "kfi_model_serving_pointers",
    "kfi_ai_team_aliases",
}


class ReadyConnection:
    def __init__(self, tables=None):
        self.tables = REQUIRED_TABLES if tables is None else set(tables)
        self.queries = []

    def execute(self, query, params=None):
        self.queries.append((query, params))
        return self

    def fetchone(self):
        return (1,)

    def fetchall(self):
        return [{"table_name": name} for name in self.tables]


def test_readiness_probe_checks_database_schema_and_optional_integrations(monkeypatch):
    monkeypatch.setattr(settings, "supabase_url", "https://example.supabase.co")
    monkeypatch.setattr(settings, "supabase_anon_key", "public-anon-key")
    monkeypatch.setattr(settings, "payments_enabled", False)
    monkeypatch.setattr(settings, "pesapal_consumer_key", "")
    monkeypatch.setattr(settings, "pesapal_consumer_secret", "")
    monkeypatch.setattr(settings, "pesapal_ipn_id", "")

    result = readiness(ReadyConnection())

    assert result["status"] == "ready"
    assert result["required_tables"] == len(REQUIRED_TABLES)
    assert result["checks"] == {
        "database": "ok",
        "database_schema": "ok",
        "authentication": "configured",
        "payments": "disabled",
    }


def test_readiness_fails_when_required_tables_are_missing():
    with pytest.raises(HTTPException) as exc:
        readiness(ReadyConnection({"kfi_fixtures"}))
    assert exc.value.status_code == 503
    assert "kfi_prediction_ledger" in exc.value.detail["missing_tables"]


def test_readiness_fails_when_saved_prediction_migration_is_missing():
    incomplete = REQUIRED_TABLES - {"kfi_user_saved_predictions"}
    with pytest.raises(HTTPException) as exc:
        readiness(ReadyConnection(incomplete))
    assert exc.value.status_code == 503
    assert exc.value.detail["missing_tables"] == ["kfi_user_saved_predictions"]


def test_readiness_route_is_registered():
    assert any(route.path == "/ready" for route in app.routes)


def test_readiness_fails_when_model_artifact_migration_is_missing():
    incomplete = REQUIRED_TABLES - {"kfi_model_artifacts"}
    with pytest.raises(HTTPException) as exc:
        readiness(ReadyConnection(incomplete))
    assert exc.value.status_code == 503
    assert "kfi_model_artifacts" in exc.value.detail["missing_tables"]


def test_readiness_fails_when_model_serving_pointer_migration_is_missing():
    incomplete = REQUIRED_TABLES - {"kfi_model_serving_pointers"}
    with pytest.raises(HTTPException) as exc:
        readiness(ReadyConnection(incomplete))
    assert exc.value.status_code == 503
    assert "kfi_model_serving_pointers" in exc.value.detail["missing_tables"]


def test_readiness_fails_when_ai_team_alias_migration_is_missing():
    incomplete = REQUIRED_TABLES - {"kfi_ai_team_aliases"}
    with pytest.raises(HTTPException) as exc:
        readiness(ReadyConnection(incomplete))
    assert exc.value.status_code == 503
    assert exc.value.detail["missing_tables"] == ["kfi_ai_team_aliases"]


def test_readiness_fails_when_supabase_authentication_is_not_configured(monkeypatch):
    monkeypatch.setattr(settings, "supabase_url", "")
    monkeypatch.setattr(settings, "supabase_anon_key", "")
    with pytest.raises(HTTPException) as exc:
        readiness(ReadyConnection())
    assert exc.value.status_code == 503
    assert "Authentication is not configured" in exc.value.detail
