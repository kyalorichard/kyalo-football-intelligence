from __future__ import annotations

from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import json
import uuid
from typing import Any

import httpx
import psycopg
from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from pydantic_settings import BaseSettings, SettingsConfigDict
from psycopg.rows import dict_row


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    database_url: str = ""
    supabase_url: str = ""
    supabase_anon_key: str = ""
    allowed_origins: str = "http://localhost:3000"
    app_version: str = "0.2.0"
    flutterwave_secret_key: str = ""
    flutterwave_secret_hash: str = ""
    flutterwave_base_url: str = "https://api.flutterwave.com/v3"
    web_base_url: str = "http://localhost:3000"
    kfi_plan_prices_kes_json: str = "{}"


settings = Settings()
app = FastAPI(title="Kyalo Football Intelligence API", version=settings.app_version)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip() for origin in settings.allowed_origins.split(",") if origin.strip()],
    allow_credentials=True,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "apikey"],
)


class UserContext(BaseModel):
    id: str
    email: str | None = None
    plan: str = "free"


def db_connection():
    if not settings.database_url:
        raise HTTPException(status_code=503, detail="Database is not configured.")
    try:
        with psycopg.connect(settings.database_url, connect_timeout=8, row_factory=dict_row) as conn:
            yield conn
    except psycopg.Error as exc:
        raise HTTPException(status_code=503, detail="Database temporarily unavailable.") from exc


async def current_user(authorization: str | None = Header(default=None)) -> UserContext:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="Sign in is required.")
    if not settings.supabase_url or not settings.supabase_anon_key:
        raise HTTPException(status_code=503, detail="Authentication is not configured.")
    token = authorization.split(" ", 1)[1].strip()
    async with httpx.AsyncClient(timeout=8) as client:
        response = await client.get(
            f"{settings.supabase_url.rstrip('/')}/auth/v1/user",
            headers={"Authorization": f"Bearer {token}", "apikey": settings.supabase_anon_key},
        )
    if response.status_code != 200:
        raise HTTPException(status_code=401, detail="Your session is invalid or expired.")
    user = response.json()
    return UserContext(id=user["id"], email=user.get("email"))


def require_paid_user(user: UserContext = Depends(current_user),
                      conn=Depends(db_connection)) -> UserContext:
    row = conn.execute(
        """SELECT plan FROM kfi_subscriptions
           WHERE user_id = %s AND status = 'active'
             AND (current_period_end IS NULL OR current_period_end > NOW())
           ORDER BY created_at DESC LIMIT 1""",
        (user.id,),
    ).fetchone()
    if not row:
        raise HTTPException(status_code=403, detail="An active subscription is required.")
    user.plan = row["plan"]
    return user


@app.get("/health")
def health():
    return {"status": "ok", "service": "kfi-api", "version": settings.app_version,
            "timestamp_utc": datetime.now(timezone.utc).isoformat()}


@app.get("/v1/fixtures")
def fixtures(
    days: int = Query(default=7, ge=1, le=30),
    limit: int = Query(default=100, ge=1, le=500),
    conn=Depends(db_connection),
):
    today = datetime.now(timezone.utc).date()
    upper = today + timedelta(days=days)
    rows = conn.execute(
        """SELECT payload FROM kfi_fixtures
           WHERE COALESCE(payload->>'date', '') >= %s
             AND COALESCE(payload->>'date', '') < %s
           ORDER BY payload->>'date' ASC LIMIT %s""",
        (today.isoformat(), upper.isoformat(), limit),
    ).fetchall()
    return {"items": [row["payload"] for row in rows], "count": len(rows), "window_days": days}


@app.get("/v1/predictions")
def predictions(
    limit: int = Query(default=50, ge=1, le=200),
    conn=Depends(db_connection),
):
    rows = conn.execute(
        """SELECT payload FROM kfi_prediction_ledger
           ORDER BY payload->>'generated_at_utc' DESC LIMIT %s""",
        (limit,),
    ).fetchall()
    # Public feed exposes only the basic market summary. Detailed model fields
    # remain available to active subscribers through /v1/premium/predictions.
    items = []
    for row in rows:
        p = row["payload"]
        probabilities = {
            "Home": p.get("p_home", 0),
            "Draw": p.get("p_draw", 0),
            "Away": p.get("p_away", 0),
        }
        prediction = max(probabilities, key=probabilities.get) if any(probabilities.values()) else None
        item = {k: p.get(k) for k in (
            "prediction_id", "fixture_id", "generated_at_utc", "model_version",
            "home_team", "away_team", "competition", "fixture_date",
            "p_home", "p_draw", "p_away", "p_over_2_5", "p_btts_yes"
        ) if p.get(k) is not None}
        if prediction:
            item["prediction_1x2"] = prediction
        items.append(item)
    return {"items": items, "count": len(items)}


@app.get("/v1/premium/predictions")
def premium_predictions(
    limit: int = Query(default=100, ge=1, le=500),
    user: UserContext = Depends(require_paid_user),
    conn=Depends(db_connection),
):
    rows = conn.execute(
        """SELECT payload FROM kfi_prediction_ledger
           ORDER BY payload->>'generated_at_utc' DESC LIMIT %s""",
        (limit,),
    ).fetchall()
    return {"items": [row["payload"] for row in rows], "count": len(rows),
            "subscriber_plan": user.plan}


@app.get("/v1/account")
def account(user: UserContext = Depends(current_user), conn=Depends(db_connection)):
    row = conn.execute(
        """SELECT plan, status, current_period_end
           FROM kfi_subscriptions WHERE user_id = %s
           ORDER BY created_at DESC LIMIT 1""",
        (user.id,),
    ).fetchone()
    return {"user_id": user.id, "email": user.email,
            "subscription": dict(row) if row else {"plan": "free", "status": "inactive"}}



@app.get("/v1/plans")
def public_plans():
    prices = _json_setting(settings.kfi_plan_prices_kes_json)
    labels = {
        "starter": "Starter",
        "professional": "Professional",
        "vip": "VIP",
    }
    return {"currency": "KES", "items": [
        {"id": key, "name": labels[key], "amount": int(prices[key])}
        for key in labels if key in prices and str(prices[key]).isdigit()
    ]}


class CheckoutRequest(BaseModel):
    plan: str
    customer_name: str | None = None


def _json_setting(raw: str) -> dict:
    try:
        value = json.loads(raw or "{}")
        return value if isinstance(value, dict) else {}
    except (TypeError, ValueError):
        return {}


def _flutterwave_headers() -> dict[str, str]:
    if not settings.flutterwave_secret_key:
        raise HTTPException(status_code=503, detail="Flutterwave is not configured.")
    return {"Authorization": f"Bearer {settings.flutterwave_secret_key}",
            "Content-Type": "application/json"}


@app.post("/v1/payments/checkout")
async def create_checkout(
    request: CheckoutRequest,
    user: UserContext = Depends(current_user),
    conn=Depends(db_connection),
):
    """Create a server-priced KES checkout. The browser never supplies the amount."""
    plan = request.plan.strip().lower()
    prices = _json_setting(settings.kfi_plan_prices_kes_json)
    if plan not in {"starter", "professional", "vip"} or plan not in prices:
        raise HTTPException(status_code=503, detail="This subscription plan is not configured for checkout.")
    try:
        amount = int(prices[plan])
    except (TypeError, ValueError):
        raise HTTPException(status_code=503, detail="The configured subscription price is invalid.")
    if amount <= 0:
        raise HTTPException(status_code=503, detail="The configured subscription price is invalid.")

    tx_ref = f"KFI-{uuid.uuid4().hex}"
    order_id = str(uuid.uuid4())
    if not user.email:
        raise HTTPException(status_code=400, detail="Your account needs a verified email before checkout.")
    payload = {
        "tx_ref": tx_ref,
        "amount": amount,
        "currency": "KES",
        "redirect_url": f"{settings.web_base_url.rstrip('/')}/payment/return",
        "customer": {"email": user.email, "name": request.customer_name or user.email or "KFI customer"},
        "customizations": {"title": "Kyalo Football Intelligence", "description": f"{plan.title()} membership"},
        "payment_options": "card, mpesa",
        "configuration": {"session_duration": 30, "max_retry_attempt": 3},
        "meta": {"kfi_order_id": order_id, "kfi_user_id": user.id, "kfi_plan": plan},
    }
    # KES recurring plan support is not assumed. Initial memberships are
    # one-month terms with manual renewal until the merchant account is
    # approved for KES-denominated card recurring plans.

    conn.execute(
        """INSERT INTO kfi_payment_orders
           (id, user_id, provider, tx_ref, plan, amount_minor, currency, status, created_at, updated_at)
           VALUES (%s, %s, 'flutterwave', %s, %s, %s, 'KES', 'pending', NOW(), NOW())""",
        (order_id, user.id, tx_ref, plan, amount * 100),
    )
    conn.commit()

    try:
        async with httpx.AsyncClient(timeout=20) as client:
            response = await client.post(
                f"{settings.flutterwave_base_url.rstrip('/')}/payments",
                headers=_flutterwave_headers(),
                json=payload,
            )
        data = response.json()
        if response.status_code >= 400 or data.get("status") != "success":
            raise HTTPException(status_code=502, detail="Payment provider could not create checkout.")
        checkout_url = data.get("data", {}).get("link")
        if not checkout_url:
            raise HTTPException(status_code=502, detail="Payment provider did not return a checkout link.")
        conn.execute(
            "UPDATE kfi_payment_orders SET checkout_url = %s, updated_at = NOW() WHERE id = %s",
            (checkout_url, order_id),
        )
        conn.commit()
        return {"tx_ref": tx_ref, "checkout_url": checkout_url, "currency": "KES",
                "amount": amount, "plan": plan, "provider": "flutterwave"}
    except HTTPException:
        conn.rollback()
        conn.execute(
            "UPDATE kfi_payment_orders SET status = 'failed', updated_at = NOW() WHERE id = %s",
            (order_id,),
        )
        conn.commit()
        raise
    except (httpx.HTTPError, ValueError):
        conn.rollback()
        conn.execute(
            "UPDATE kfi_payment_orders SET status = 'failed', updated_at = NOW() WHERE id = %s",
            (order_id,),
        )
        conn.commit()
        raise HTTPException(status_code=502, detail="Unable to reach the payment provider.")


@app.get("/v1/payments/{tx_ref}")
def get_payment_status(
    tx_ref: str,
    user: UserContext = Depends(current_user),
    conn=Depends(db_connection),
):
    row = conn.execute(
        """SELECT tx_ref, plan, amount_minor, currency, status, provider,
                  created_at, paid_at
           FROM kfi_payment_orders WHERE tx_ref = %s AND user_id = %s""",
        (tx_ref, user.id),
    ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Payment order not found.")
    return dict(row)


@app.post("/v1/webhooks/flutterwave")
async def flutterwave_webhook(request: Request, conn=Depends(db_connection)):
    """Verify signed webhook and transaction server-to-server before activating access."""
    signature = request.headers.get("verif-hash", "")
    if not settings.flutterwave_secret_hash or not hmac.compare_digest(
        signature, settings.flutterwave_secret_hash
    ):
        raise HTTPException(status_code=401, detail="Invalid webhook signature.")

    raw = await request.body()
    try:
        event = json.loads(raw or b"{}")
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid webhook payload.")

    data = event.get("data") or {}
    event_type = str(event.get("event") or event.get("type") or "unknown")
    transaction_id = data.get("id")
    event_id = f"{event_type}:{transaction_id}" if transaction_id else hashlib.sha256(raw).hexdigest()

    inserted = conn.execute(
        """INSERT INTO kfi_payment_events
           (provider, provider_event_id, event_type, payload, processing_status)
           VALUES ('flutterwave', %s, %s, %s::jsonb, 'received')
           ON CONFLICT (provider, provider_event_id) DO NOTHING
           RETURNING id""",
        (event_id, event_type, json.dumps(event)),
    ).fetchone()
    if not inserted:
        conn.commit()
        return {"received": True, "duplicate": True}

    if event_type != "charge.completed" or not transaction_id:
        conn.execute(
            """UPDATE kfi_payment_events SET processing_status = 'ignored',
               processed_at = NOW() WHERE provider = 'flutterwave' AND provider_event_id = %s""",
            (event_id,),
        )
        conn.commit()
        return {"received": True, "processed": False}

    try:
        async with httpx.AsyncClient(timeout=15) as client:
            verification = await client.get(
                f"{settings.flutterwave_base_url.rstrip('/')}/transactions/{transaction_id}/verify",
                headers=_flutterwave_headers(),
            )
        verified = verification.json().get("data") or {}
    except (httpx.HTTPError, ValueError):
        conn.rollback()
        raise HTTPException(status_code=503, detail="Unable to verify payment with provider.")

    tx_ref = str(verified.get("tx_ref") or "")
    order = conn.execute(
        """SELECT id, user_id, plan, amount_minor, currency, status
           FROM kfi_payment_orders WHERE tx_ref = %s FOR UPDATE""",
        (tx_ref,),
    ).fetchone()
    if not order:
        conn.execute(
            """UPDATE kfi_payment_events SET processing_status = 'failed',
               processed_at = NOW() WHERE provider = 'flutterwave' AND provider_event_id = %s""",
            (event_id,),
        )
        conn.commit()
        return {"received": True, "processed": False}

    expected_amount = int(order["amount_minor"]) / 100
    valid = (
        verified.get("status") == "successful"
        and str(verified.get("currency", "")).upper() == order["currency"]
        and str(verified.get("tx_ref", "")) == tx_ref
        and float(verified.get("amount", 0)) >= expected_amount
    )
    if not valid:
        if tx_ref and verified.get("status") in {"failed", "cancelled"}:
            conn.execute(
                "UPDATE kfi_payment_orders SET status = 'failed', updated_at = NOW() WHERE tx_ref = %s AND status = 'pending'",
                (tx_ref,),
            )
        conn.execute(
            """UPDATE kfi_payment_events SET processing_status = 'failed',
               processed_at = NOW() WHERE provider = 'flutterwave' AND provider_event_id = %s""",
            (event_id,),
        )
        conn.commit()
        return {"received": True, "processed": False}

    if order["status"] != "paid":
        now = datetime.now(timezone.utc)
        period_end = now + timedelta(days=30)
        conn.execute(
            """UPDATE kfi_payment_orders SET status = 'paid', provider_transaction_id = %s,
               payment_method = %s, paid_at = NOW(), updated_at = NOW() WHERE id = %s""",
            (str(transaction_id), str(verified.get("payment_type") or "unknown"), order["id"]),
        )
        # M-Pesa and card checkout both activate an initial 30-day access period.
        # Automatic recurring renewal is enabled only for a verified KES card plan
        # configured by the merchant in Flutterwave.
        conn.execute(
            """UPDATE kfi_subscriptions SET status = 'inactive', updated_at = NOW()
               WHERE user_id = %s AND status = 'active'""",
            (order["user_id"],),
        )
        conn.execute(
            """INSERT INTO kfi_subscriptions
               (user_id, provider, provider_customer_id, plan, status, currency, amount_minor,
                current_period_start, current_period_end, created_at, updated_at)
               VALUES (%s, 'flutterwave', %s, %s, 'active', %s, %s, %s, %s, NOW(), NOW())""",
            (order["user_id"], str((verified.get("customer") or {}).get("id") or ""),
             order["plan"], order["currency"], order["amount_minor"], now, period_end),
        )

    conn.execute(
        """UPDATE kfi_payment_events SET processing_status = 'processed',
           processed_at = NOW() WHERE provider = 'flutterwave' AND provider_event_id = %s""",
        (event_id,),
    )
    conn.commit()
    return {"received": True, "processed": True}


