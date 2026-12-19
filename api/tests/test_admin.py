import pytest
from fastapi import HTTPException

from app.main import UserContext, require_admin, _admin_audit


class FakeAdminConnection:
    def __init__(self, row=None):
        self.row = row
        self.calls = []
        self.committed = False

    def execute(self, query, params):
        self.calls.append((query, params))
        return self

    def fetchone(self):
        return self.row

    def commit(self):
        self.committed = True


def test_active_admin_is_authorized_and_role_is_returned():
    conn = FakeAdminConnection({"role": "finance_admin"})
    user = UserContext(id="00000000-0000-0000-0000-000000000001", email="admin@example.test")
    result = require_admin(user=user, conn=conn)
    assert result.id == user.id
    assert result.plan == "finance_admin"


def test_non_admin_is_denied():
    conn = FakeAdminConnection(None)
    user = UserContext(id="00000000-0000-0000-0000-000000000002")
    with pytest.raises(HTTPException) as exc:
        require_admin(user=user, conn=conn)
    assert exc.value.status_code == 403


def test_admin_audit_writes_actor_action_and_details():
    conn = FakeAdminConnection()
    user = UserContext(id="00000000-0000-0000-0000-000000000003", plan="super_admin")
    _admin_audit(conn, user, "service.updated", "service", "service-1", {"status": "inactive"})
    query, params = conn.calls[0]
    assert "INSERT INTO kfi_admin_audit_log" in query
    assert params[0] == user.id
    assert params[1] == "service.updated"
    assert params[2] == "service"
    assert '"status": "inactive"' in params[4]


def test_admin_role_dependency_restricts_finance_operations():
    from app.main import require_admin_roles

    finance_only = require_admin_roles("finance_admin")
    finance_user = UserContext(id="00000000-0000-0000-0000-000000000004", plan="finance_admin")
    assert finance_only(admin=finance_user).id == finance_user.id

    content_user = UserContext(id="00000000-0000-0000-0000-000000000005", plan="content_admin")
    with pytest.raises(HTTPException) as exc:
        finance_only(admin=content_user)
    assert exc.value.status_code == 403


def test_super_admin_bypasses_scoped_role_list():
    from app.main import require_admin_roles

    dependency = require_admin_roles("finance_admin")
    user = UserContext(id="00000000-0000-0000-0000-000000000006", plan="super_admin")
    assert dependency(admin=user).id == user.id


class SequencedConnection:
    def __init__(self, rows):
        self.rows = list(rows)

    def execute(self, query, params):
        return self

    def fetchone(self):
        return self.rows.pop(0)


def test_public_service_access_does_not_require_subscription():
    from app.main import require_service_access

    dependency = require_service_access("fixtures")
    user = UserContext(id="00000000-0000-0000-0000-000000000007")
    conn = SequencedConnection([{"access_level": "public", "status": "active"}])
    assert dependency(user=user, conn=conn).id == user.id


def test_service_access_obeys_admin_managed_minimum_membership_tier():
    from app.main import require_service_access

    dependency = require_service_access("advanced_analysis")
    user = UserContext(id="00000000-0000-0000-0000-000000000008")
    conn = SequencedConnection([
        {"access_level": "professional", "status": "active"},
        {"plan": "starter"},
    ])
    with pytest.raises(HTTPException) as exc:
        dependency(user=user, conn=conn)
    assert exc.value.status_code == 403


def test_service_in_maintenance_is_blocked_before_subscription_lookup():
    from app.main import require_service_access

    dependency = require_service_access("advanced_analysis")
    user = UserContext(id="00000000-0000-0000-0000-000000000009")
    conn = SequencedConnection([{"access_level": "professional", "status": "maintenance"}])
    with pytest.raises(HTTPException) as exc:
        dependency(user=user, conn=conn)
    assert exc.value.status_code == 503


def test_data_freshness_classifies_missing_fresh_and_stale_timestamps():
    from datetime import datetime, timedelta, timezone
    from app.main import _data_freshness

    now = datetime(2026, 12, 14, 12, 0, tzinfo=timezone.utc)
    fresh = _data_freshness(now - timedelta(hours=3), now)
    stale = _data_freshness(now - timedelta(hours=10), now)
    unknown = _data_freshness(None, now)

    assert fresh["status"] == "fresh"
    assert fresh["age_hours"] == 3.0
    assert stale["status"] == "stale"
    assert stale["age_hours"] == 10.0
    assert unknown["status"] == "unknown"
    assert unknown["last_updated"] is None


def test_data_freshness_does_not_report_future_timestamp_as_negative_age():
    from datetime import datetime, timedelta, timezone
    from app.main import _data_freshness

    now = datetime(2026, 12, 14, 12, 0, tzinfo=timezone.utc)
    result = _data_freshness(now + timedelta(minutes=5), now)
    assert result["status"] == "fresh"
    assert result["age_hours"] == 0.0


def test_super_admin_cannot_suspend_own_account():
    import uuid
    from app.main import AdminUserUpdate, update_admin_user

    user_id = uuid.UUID("00000000-0000-0000-0000-000000000010")
    admin = UserContext(id=str(user_id), plan="super_admin")
    conn = FakeAdminConnection()
    with pytest.raises(HTTPException) as exc:
        update_admin_user(user_id, AdminUserUpdate(status="suspended"), admin, conn)
    assert exc.value.status_code == 409
    assert not conn.calls
    assert not conn.committed


def test_super_admin_cannot_promote_scoped_admin_to_super_admin():
    import uuid
    from app.main import AdminUserUpdate, update_admin_user

    user_id = uuid.UUID("00000000-0000-0000-0000-000000000011")
    admin = UserContext(id="00000000-0000-0000-0000-000000000012", plan="super_admin")
    conn = FakeAdminConnection()
    with pytest.raises(HTTPException) as exc:
        update_admin_user(user_id, AdminUserUpdate(role="super_admin"), admin, conn)
    assert exc.value.status_code == 422
    assert not conn.calls
    assert not conn.committed


def test_super_admin_cannot_change_admin_to_unsupported_status():
    import uuid
    from app.main import AdminUserUpdate, update_admin_user

    user_id = uuid.UUID("00000000-0000-0000-0000-000000000013")
    admin = UserContext(id="00000000-0000-0000-0000-000000000014", plan="super_admin")
    conn = FakeAdminConnection()
    with pytest.raises(HTTPException) as exc:
        update_admin_user(user_id, AdminUserUpdate(status="deleted"), admin, conn)
    assert exc.value.status_code == 422
    assert not conn.calls
    assert not conn.committed


@pytest.mark.parametrize(
    "allowed_role,denied_role",
    [
        ("operations_admin", "support_admin"),
        ("finance_admin", "content_admin"),
        ("content_admin", "finance_admin"),
        ("support_admin", "content_admin"),
    ],
)
def test_scoped_admin_roles_are_isolated(allowed_role, denied_role):
    from app.main import require_admin_roles

    dependency = require_admin_roles(allowed_role)
    allowed_user = UserContext(
        id="00000000-0000-0000-0000-000000000021",
        plan=allowed_role,
    )
    denied_user = UserContext(
        id="00000000-0000-0000-0000-000000000022",
        plan=denied_role,
    )
    assert dependency(admin=allowed_user).id == allowed_user.id
    with pytest.raises(HTTPException) as exc:
        dependency(admin=denied_user)
    assert exc.value.status_code == 403


@pytest.mark.parametrize(
    "role",
    ["operations_admin", "finance_admin", "content_admin", "support_admin"],
)
def test_super_admin_bypasses_each_scoped_role(role):
    from app.main import require_admin_roles

    dependency = require_admin_roles(role)
    super_user = UserContext(
        id="00000000-0000-0000-0000-000000000023",
        plan="super_admin",
    )
    assert dependency(admin=super_user).id == super_user.id


def test_advertiser_invoice_cannot_be_marked_paid_without_payment_reference():
    import uuid
    from app.main import AdvertInvoiceUpdate, update_advertiser_invoice

    admin = UserContext(id="00000000-0000-0000-0000-000000000031", plan="finance_admin")
    conn = FakeAdminConnection()
    with pytest.raises(HTTPException) as exc:
        update_advertiser_invoice(
            uuid.UUID("00000000-0000-0000-0000-000000000032"),
            AdvertInvoiceUpdate(status="paid"),
            admin,
            conn,
        )
    assert exc.value.status_code == 422
    assert not conn.calls
    assert not conn.committed


def test_platform_setting_rejects_invalid_default_currency_before_write():
    from app.main import PlatformSettingUpdate, update_platform_setting

    admin = UserContext(id="00000000-0000-0000-0000-000000000033", plan="super_admin")
    conn = FakeAdminConnection()
    with pytest.raises(HTTPException) as exc:
        update_platform_setting(
            "default_currency",
            PlatformSettingUpdate(setting_value="EUR"),
            admin,
            conn,
        )
    assert exc.value.status_code == 422
    assert not conn.calls
    assert not conn.committed


def test_platform_setting_rejects_non_boolean_advertising_toggle_before_write():
    from app.main import PlatformSettingUpdate, update_platform_setting

    admin = UserContext(id="00000000-0000-0000-0000-000000000034", plan="super_admin")
    conn = FakeAdminConnection()
    with pytest.raises(HTTPException) as exc:
        update_platform_setting(
            "advertising_enabled",
            PlatformSettingUpdate(setting_value="true"),
            admin,
            conn,
        )
    assert exc.value.status_code == 422
    assert not conn.calls
    assert not conn.committed


def test_every_mutating_admin_route_writes_audit_and_commits():
    import inspect
    from app.main import app

    mutations = {"POST", "PUT", "PATCH", "DELETE"}
    checked = []
    missing = []
    for route in app.routes:
        path = getattr(route, "path", "")
        methods = set(getattr(route, "methods", set()) or set())
        if not path.startswith("/v1/admin/") or not methods.intersection(mutations):
            continue
        source = inspect.getsource(route.endpoint)
        checked.append((sorted(methods.intersection(mutations)), path))
        if "_admin_audit(" not in source or ".commit(" not in source:
            missing.append((path, sorted(methods.intersection(mutations))))
    assert checked, "Expected to discover mutating administrator API routes."
    assert not missing, f"Mutating administrator routes must audit and commit: {missing}"


def test_admin_audit_log_supports_parameterized_filters_and_pagination():
    from app.main import admin_audit_log

    class AuditReadConnection(FakeAdminConnection):
        def fetchall(self):
            return []

    admin = UserContext(id="00000000-0000-0000-0000-000000000041", plan="finance_admin")
    conn = AuditReadConnection()
    result = admin_audit_log(
        limit=25,
        offset=50,
        action="subscription.updated",
        entity_type="subscription",
        actor_user_id="00000000-0000-0000-0000-000000000042",
        admin=admin,
        conn=conn,
    )
    query, params = conn.calls[0]
    assert "action = %s" in query
    assert "entity_type = %s" in query
    assert "actor_user_id::text = %s" in query
    assert "LIMIT %s OFFSET %s" in query
    assert params == (
        "subscription.updated", "subscription.updated",
        "subscription", "subscription",
        "00000000-0000-0000-0000-000000000042",
        "00000000-0000-0000-0000-000000000042", 25, 50,
    )
    assert result == {"items": [], "limit": 25, "offset": 50}


@pytest.mark.parametrize(
    "current,next_status,allowed",
    [
        ("draft", "issued", True),
        ("draft", "void", True),
        ("issued", "paid", True),
        ("issued", "overdue", True),
        ("overdue", "paid", True),
        ("paid", "paid", True),
        ("paid", "issued", False),
        ("paid", "void", False),
        ("void", "issued", False),
        ("void", "paid", False),
        ("draft", "paid", False),
    ],
)
def test_advertiser_invoice_lifecycle_prevents_reopening_or_reversing_terminal_states(
    current, next_status, allowed
):
    from app.main import _advertiser_invoice_transition_allowed

    assert _advertiser_invoice_transition_allowed(current, next_status) is allowed


def test_support_first_response_sla_targets_follow_priority_policy():
    from datetime import datetime, timezone, timedelta
    from app.main import _support_first_response_sla_status

    created = datetime(2026, 12, 15, 8, 0, tzinfo=timezone.utc)
    now = created + timedelta(minutes=30)
    urgent_due, urgent_status = _support_first_response_sla_status("urgent", created, None, now)
    high_due, high_status = _support_first_response_sla_status("high", created, None, now)
    normal_due, normal_status = _support_first_response_sla_status("normal", created, None, now)
    low_due, low_status = _support_first_response_sla_status("low", created, None, now)

    assert urgent_due == created + timedelta(hours=1)
    assert high_due == created + timedelta(hours=4)
    assert normal_due == created + timedelta(hours=24)
    assert low_due == created + timedelta(hours=72)
    assert [urgent_status, high_status, normal_status, low_status] == ["pending"] * 4


def test_support_first_response_sla_detects_met_and_breached_responses():
    from datetime import datetime, timezone, timedelta
    from app.main import _support_first_response_sla_status

    created = datetime(2026, 12, 15, 8, 0, tzinfo=timezone.utc)
    on_time = created + timedelta(minutes=50)
    late = created + timedelta(hours=2)
    _, met = _support_first_response_sla_status("urgent", created, on_time)
    _, breached = _support_first_response_sla_status("urgent", created, late)
    _, overdue = _support_first_response_sla_status("urgent", created, None, late)

    assert met == "met"
    assert breached == "breached"
    assert overdue == "breached"


def test_support_assignment_rejects_inactive_or_non_support_admin():
    import uuid
    from app.main import SupportTicketUpdate, admin_update_support_ticket

    class AssigneeConnection(FakeAdminConnection):
        def fetchone(self):
            return {"role": "finance_admin"}

    admin = UserContext(id="00000000-0000-0000-0000-000000000051", plan="support_admin")
    conn = AssigneeConnection()
    with pytest.raises(HTTPException) as exc:
        admin_update_support_ticket(
            uuid.UUID("00000000-0000-0000-0000-000000000052"),
            SupportTicketUpdate(assigned_to=uuid.UUID("00000000-0000-0000-0000-000000000053")),
            admin,
            conn,
        )
    assert exc.value.status_code == 422
    assert len(conn.calls) == 1
    assert not conn.committed
