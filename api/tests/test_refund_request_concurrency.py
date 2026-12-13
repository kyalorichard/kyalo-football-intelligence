import uuid

import pytest
from fastapi import HTTPException

from app.main import RefundRequestCreate, UserContext, request_payment_refund


class Result:
    def __init__(self, row=None):
        self.row = row

    def fetchone(self):
        return self.row


class FakeConnection:
    def __init__(self, inserted=True):
        self.inserted = inserted
        self.calls = []
        self.committed = False

    def execute(self, query, params):
        self.calls.append((query, params))
        if "SELECT id, status FROM kfi_payment_orders" in query:
            return Result({"id": str(params[0]), "status": "paid"})
        if "INSERT INTO kfi_refund_requests" in query:
            return Result(
                {"id": "refund-1", "status": "requested", "created_at": "now"}
                if self.inserted else None
            )
        raise AssertionError("Unexpected query")

    def commit(self):
        self.committed = True


def test_refund_request_is_created_for_authenticated_owners_payment():
    payment_id = uuid.uuid4()
    conn = FakeConnection(inserted=True)
    result = request_payment_refund(
        RefundRequestCreate(payment_order_id=payment_id, reason="Duplicate charge"),
        user=UserContext(id="customer-1"),
        conn=conn,
    )
    insert_query, insert_params = conn.calls[1]
    assert "ON CONFLICT (payment_order_id) DO NOTHING" in insert_query
    assert insert_params == ("customer-1", payment_id, "Duplicate charge")
    assert result["status"] == "requested"
    assert conn.committed


def test_duplicate_concurrent_refund_request_returns_conflict():
    payment_id = uuid.uuid4()
    conn = FakeConnection(inserted=False)
    with pytest.raises(HTTPException) as exc:
        request_payment_refund(
            RefundRequestCreate(payment_order_id=payment_id, reason="Please review"),
            user=UserContext(id="customer-1"),
            conn=conn,
        )
    assert exc.value.status_code == 409
    assert "ON CONFLICT (payment_order_id) DO NOTHING" in conn.calls[1][0]
    assert not conn.committed
