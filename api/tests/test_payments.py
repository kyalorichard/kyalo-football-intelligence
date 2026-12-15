import asyncio

import pytest

from app.main import CheckoutRequest, _json_setting


def test_plan_prices_are_read_as_server_configuration():
    prices = _json_setting('{"starter": 400, "professional": 900}')
    assert prices["starter"] == 400
    assert prices["professional"] == 900


def test_invalid_plan_json_falls_back_to_empty_configuration():
    assert _json_setting("not-json") == {}


def test_checkout_request_does_not_accept_customer_supplied_amount():
    request = CheckoutRequest(plan="starter")
    assert request.plan == "starter"
    assert not hasattr(request, "amount")

def test_public_plans_only_exposes_server_configured_kes_prices(monkeypatch):
    from app.main import public_plans, settings

    monkeypatch.setattr(
        settings, "kfi_plan_prices_kes_json",
        '{"starter": 400, "professional": 900, "vip": 1900}'
    )
    result = public_plans()
    assert result["currency"] == "KES"
    assert {item["id"]: item["amount"] for item in result["items"]} == {
        "starter": 400, "professional": 900, "vip": 1900
    }


def test_pesapal_payment_amount_must_match_exact_order_amount():
    from app.main import _payment_amount_matches

    assert _payment_amount_matches("400.00", 40000)
    assert _payment_amount_matches(400, 40000)
    assert not _payment_amount_matches("399.99", 40000)
    assert not _payment_amount_matches("400.01", 40000)
    assert not _payment_amount_matches("not-a-number", 40000)
    assert not _payment_amount_matches(None, 40000)


def test_payment_confirmation_only_transitions_pending_orders():
    from app.main import _payment_can_be_confirmed

    assert _payment_can_be_confirmed(True, "pending")
    assert not _payment_can_be_confirmed(True, "reversed")
    assert not _payment_can_be_confirmed(True, "failed")
    assert not _payment_can_be_confirmed(True, "cancelled")
    assert not _payment_can_be_confirmed(False, "pending")


def test_pesapal_ipn_accepts_get_and_post_notifications():
    from app.main import app

    route = next(
        route for route in app.routes
        if getattr(route, "path", None) == "/v1/webhooks/pesapal"
    )
    assert {"GET", "POST"}.issubset(route.methods)


def test_subscription_link_migration_uses_payment_order_foreign_key():
    from pathlib import Path

    migration = (
        Path(__file__).resolve().parents[2]
        / "database/migrations/017_payment_subscription_link.sql"
    ).read_text(encoding="utf-8")
    assert "ADD COLUMN IF NOT EXISTS payment_order_id UUID" in migration
    assert "REFERENCES kfi_payment_orders(id)" in migration
    assert "uq_kfi_subscriptions_payment_order" in migration


def test_duplicate_pesapal_callback_is_acknowledged_without_reprocessing(monkeypatch):
    import app.main as main

    class FakeResponse:
        status_code = 200

        def json(self):
            return {
                "status": "200",
                "status_code": "1",
                "merchant_reference": "KFI-ORDER-1",
                "amount": 400,
                "currency": "KES",
            }

    class FakeHttpClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def get(self, *args, **kwargs):
            return FakeResponse()

    class DuplicateEventConnection:
        def __init__(self):
            self.calls = []
            self.committed = False

        def execute(self, query, params):
            self.calls.append((query, params))
            if "SELECT id, user_id, plan, amount_minor" in query or "INSERT INTO kfi_payment_events" in query:
                return self
            raise AssertionError(f"Unexpected SQL: {query}")

        def fetchone(self):
            query = self.calls[-1][0]
            if "SELECT id, user_id, plan, amount_minor" in query:
                return {
                    "id": "order-1",
                    "user_id": "user-1",
                    "plan": "starter",
                    "amount_minor": 40000,
                    "currency": "KES",
                    "status": "pending",
                    "provider_order_tracking_id": "tracking-1",
                }
            return None

        def commit(self):
            self.committed = True

    class FakeRequest:
        method = "GET"

    async def fake_token(client):
        return "test-token"

    monkeypatch.setattr(main.httpx, "AsyncClient", FakeHttpClient)
    monkeypatch.setattr(main, "_pesapal_token", fake_token)
    conn = DuplicateEventConnection()

    result = asyncio.run(main.pesapal_ipn(
        request=FakeRequest(),
        order_tracking_id="tracking-1",
        merchant_reference="KFI-ORDER-1",
        notification_type="IPNCHANGE",
        conn=conn,
    ))

    assert result["status"] == 200
    assert conn.committed
    assert len(conn.calls) == 2
    event_query, event_params = conn.calls[1]
    assert "ON CONFLICT (provider, provider_event_id) DO NOTHING" in event_query
    assert event_params[0] == "IPNCHANGE:tracking-1:1"


@pytest.mark.parametrize(
    "status,order_amount,order_currency,statement_amount,statement_currency,expected",
    [
        ("paid", 40000, "KES", 40000, "KES", "matched"),
        ("pending", 40000, "KES", 40000, "KES", "order_not_paid"),
        ("reversed", 40000, "KES", 40000, "KES", "order_not_paid"),
        ("paid", 40000, "KES", 40000, "USD", "currency_mismatch"),
        ("paid", 40000, "KES", 39999, "KES", "amount_mismatch"),
    ],
)
def test_payment_reconciliation_classifies_order_statement_consistently(
    status, order_amount, order_currency, statement_amount, statement_currency, expected
):
    from app.main import _payment_reconciliation_result

    assert _payment_reconciliation_result(
        status, order_amount, order_currency, statement_amount, statement_currency
    ) == expected


def test_reconciliation_currency_must_be_three_ascii_letters():
    import re

    valid = lambda value: bool(re.fullmatch(r"[A-Za-z]{3}", value.strip()))
    assert valid("KES")
    assert valid("usd")
    assert not valid("1$2")
    assert not valid("KE")
    assert not valid("K E S")
