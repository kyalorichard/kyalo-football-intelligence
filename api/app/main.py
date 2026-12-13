from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from pathlib import Path
import json
import sys
import uuid
from urllib.parse import urlsplit

import httpx
import psycopg
from fastapi import Depends, FastAPI, Header, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from pydantic_settings import BaseSettings, SettingsConfigDict
from psycopg.rows import dict_row

# Resolve the repository root so the API can reuse the shared src/kfi model code.
PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    database_url: str = ""
    supabase_url: str = ""
    supabase_anon_key: str = ""
    allowed_origins: str = "http://localhost:3000"
    app_version: str = "0.3.0"
    payments_enabled: bool = False
    pesapal_consumer_key: str = ""
    pesapal_consumer_secret: str = ""
    pesapal_base_url: str = "https://cybqa.pesapal.com/pesapalv3"
    pesapal_ipn_id: str = ""
    web_base_url: str = "http://localhost:3000"
    kfi_plan_prices_kes_json: str = "{}"


settings = Settings()
app = FastAPI(title="Kyalo Football Intelligence API", version=settings.app_version)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip() for origin in settings.allowed_origins.split(",") if origin.strip()],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "apikey"],
)


class UserContext(BaseModel):
    id: str
    email: str | None = None
    plan: str = "free"


def _create_notification(conn, user_id: str, notification_type: str, title: str, message: str, href: str, event_key: str, send_email: bool = False):
    """Create one durable in-app notification; event_key makes webhook/retry delivery idempotent."""
    conn.execute(
        """INSERT INTO kfi_notifications
           (user_id, notification_type, title, message, href, event_key)
           VALUES (%s, %s, %s, %s, %s, %s)
           ON CONFLICT (event_key) DO NOTHING""",
        (user_id, notification_type, title, message, href, event_key),
    )

    # Queue email for transactional events; delivery is handled asynchronously.
    if send_email or notification_type in {"payment_confirmed", "support_reply", "subscription_expiry"}:
        conn.execute(
            """INSERT INTO kfi_email_outbox
               (user_id, template_key, subject, payload, event_key)
               VALUES (%s, %s, %s, %s::jsonb, %s)
               ON CONFLICT (event_key) DO NOTHING""",
            (user_id, notification_type, title,
             json.dumps({"message": message, "action_url": settings.web_base_url.rstrip("/") + href}),
             f"email:{event_key}"),
        )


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


def require_service_access(service_key: str):
    """Resolve service status and minimum membership tier from the admin catalogue."""
    rank = {"free": 0, "starter": 1, "professional": 2, "vip": 3, "enterprise": 4}
    def dependency(user: UserContext = Depends(current_user), conn=Depends(db_connection)) -> UserContext:
        service = conn.execute(
            "SELECT access_level, status FROM kfi_service_catalog WHERE service_key = %s",
            (service_key,),
        ).fetchone()
        if not service or service["status"] != "active":
            raise HTTPException(status_code=503, detail="This KFI service is currently unavailable.")
        access = service["access_level"]
        if access == "public":
            return user
        if access == "admin":
            admin = conn.execute(
                "SELECT role FROM kfi_admin_users WHERE user_id = %s AND status = 'active'",
                (user.id,),
            ).fetchone()
            if not admin:
                raise HTTPException(status_code=403, detail="Administrator access is required for this service.")
            user.plan = admin["role"]
            return user
        subscription = conn.execute(
            """SELECT plan FROM kfi_subscriptions
               WHERE user_id = %s AND status = 'active'
                 AND (current_period_end IS NULL OR current_period_end > NOW())
               ORDER BY created_at DESC LIMIT 1""",
            (user.id,),
        ).fetchone()
        if not subscription:
            raise HTTPException(status_code=403, detail="An active KFI membership is required.")
        user.plan = subscription["plan"]
        if rank.get(user.plan, -1) < rank.get(access, 99):
            raise HTTPException(status_code=403, detail=f"The {access} membership tier is required for this service.")
        return user
    return dependency


@app.get("/health")
def health():
    """Liveness probe: confirms the API process is running without checking dependencies."""
    return {"status": "ok", "service": "kfi-api", "version": settings.app_version,
            "timestamp_utc": datetime.now(timezone.utc).isoformat()}


@app.get("/ready")
def readiness(conn=Depends(db_connection)):
    """Readiness probe: checks database connectivity and reports optional integrations safely."""
    conn.execute("SELECT 1").fetchone()
    auth_configured = bool(settings.supabase_url and settings.supabase_anon_key)
    pesapal_configured = bool(
        settings.pesapal_consumer_key and settings.pesapal_consumer_secret and settings.pesapal_ipn_id
    )
    return {
        "status": "ready",
        "service": "kfi-api",
        "version": settings.app_version,
        "checks": {
            "database": "ok",
            "authentication": "configured" if auth_configured else "not_configured",
            "payments": (
                "configured" if pesapal_configured else "not_configured"
            ) if settings.payments_enabled else "disabled",
        },
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
    }
