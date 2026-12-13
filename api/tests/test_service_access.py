import pytest
from fastapi import HTTPException

from app.main import UserContext, require_service_access


class FakeResult:
    def __init__(self, row):
        self.row = row

    def fetchone(self):
        return self.row


class FakeConnection:
    def __init__(self, service, subscription=None, admin=None):
        self.service = service
        self.subscription = subscription
        self.admin = admin

    def execute(self, query, params=None):
        if "SELECT access_level, status FROM kfi_service_catalog" in query:
            return FakeResult(self.service)
        if "SELECT role FROM kfi_admin_users" in query:
            return FakeResult(self.admin)
        if "SELECT plan FROM kfi_subscriptions" in query:
            return FakeResult(self.subscription)
        raise AssertionError(f"Unexpected SQL in service-access test: {query}")


def test_advanced_analysis_rejects_lower_subscription_tier():
    dependency = require_service_access("advanced_analysis")
    user = UserContext(id="00000000-0000-0000-0000-000000000001")
    conn = FakeConnection(
        {"access_level": "professional", "status": "active"},
        {"plan": "starter"},
    )

    with pytest.raises(HTTPException) as exc:
        dependency(user=user, conn=conn)

    assert exc.value.status_code == 403
    assert "professional" in exc.value.detail


def test_advanced_analysis_accepts_configured_subscription_tier():
    dependency = require_service_access("advanced_analysis")
    user = UserContext(id="00000000-0000-0000-0000-000000000001")
    conn = FakeConnection(
        {"access_level": "professional", "status": "active"},
        {"plan": "professional"},
    )

    result = dependency(user=user, conn=conn)

    assert result.plan == "professional"


def test_advanced_analysis_rejects_disabled_service():
    dependency = require_service_access("advanced_analysis")
    user = UserContext(id="00000000-0000-0000-0000-000000000001")
    conn = FakeConnection({"access_level": "professional", "status": "paused"})

    with pytest.raises(HTTPException) as exc:
        dependency(user=user, conn=conn)

    assert exc.value.status_code == 503
