from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

import httpx
import psycopg
from fastapi import Depends, FastAPI, Header, HTTPException, Query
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
    app_version: str = "0.1.0"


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
