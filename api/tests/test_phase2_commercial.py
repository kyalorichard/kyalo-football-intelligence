from app.main import app, _create_notification
from scripts.email_outbox_worker import _html


class CaptureConnection:
    def __init__(self):
        self.calls = []

    def execute(self, query, params):
        self.calls.append((query, params))
        return self


def test_phase_two_customer_and_admin_routes_are_registered():
    routes = {(route.path, tuple(sorted(route.methods or []))) for route in app.routes}
    expected = {
        ("/v1/account/cancellation-requests", ("POST",)),
        ("/v1/account/refund-requests", ("POST",)),
        ("/v1/account/requests", ("GET",)),
        ("/v1/admin/analytics", ("GET",)),
        ("/v1/admin/cancellation-requests", ("GET",)),
        ("/v1/admin/refund-requests", ("GET",)),
        ("/v1/admin/reconciliation", ("GET",)),
        ("/v1/admin/reconciliation", ("POST",)),
        ("/v1/admin/announcements", ("POST",)),
        ("/v1/account/marketing-preferences", ("GET",)),
        ("/v1/account/marketing-preferences", ("PATCH",)),
        ("/v1/marketing/unsubscribe", ("POST",)),
        ("/v1/referrals/me", ("GET",)),
        ("/v1/admin/referrals", ("GET",)),
        ("/v1/admin/referrals/{referral_code_id}", ("PATCH",)),
        ("/v1/admin/referral-redemptions", ("GET",)),
        ("/v1/admin/referral-redemptions/{redemption_id}", ("PATCH",)),
        ("/v1/admin/marketing/campaigns/{campaign_id}/publish", ("POST",)),
    }
    assert expected.issubset(routes)


def test_payment_and_support_notifications_queue_idempotent_email():
    conn = CaptureConnection()
    _create_notification(
        conn, "00000000-0000-0000-0000-000000000001",
        "payment_confirmed", "Payment confirmed", "Your payment is confirmed.",
        "/account", "payment-event-1",
    )
    assert len(conn.calls) == 2
    assert "INSERT INTO kfi_notifications" in conn.calls[0][0]
    assert "INSERT INTO kfi_email_outbox" in conn.calls[1][0]
    assert conn.calls[1][1][-1] == "email:payment-event-1"


def test_admin_announcement_can_opt_in_to_email_outbox():
    conn = CaptureConnection()
    _create_notification(
        conn, "00000000-0000-0000-0000-000000000002",
        "system", "Service update", "Scheduled maintenance notice.",
        "/account", "announcement-1", send_email=True,
    )
    assert len(conn.calls) == 2
    assert conn.calls[1][1][1] == "system"


def test_email_template_escapes_untrusted_content_and_limits_action_url():
    html = _html("Welcome <script>", {
        "message": "<img src=x onerror=alert(1)>",
        "action_url": "javascript:alert(1)",
    })
    assert "<script>" not in html
    assert "<img" not in html
    assert "javascript:" not in html
    assert "https://kfi.example/account" in html


def test_marketing_email_includes_escaped_unsubscribe_link():
    html = _html("KFI update", {
        "message": "Latest analysis and membership updates.",
        "action_url": "https://example.com/kfi",
        "unsubscribe_url": "https://example.com/unsubscribe?token=abc&next=x",
    }, marketing=True)
    assert "unsubscribe here" in html
    assert "https://example.com/unsubscribe?token=abc&amp;next=x" in html
    assert "opted in to KFI updates" in html


def test_transactional_email_does_not_claim_marketing_consent():
    html = _html("Payment confirmed", {"message": "Payment received."})
    assert "activity on your KFI account" in html
    assert "unsubscribe here" not in html
    assert "marketing email" not in html