from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
import asyncio
import logging
from contextlib import asynccontextmanager
from decimal import Decimal, InvalidOperation
from pathlib import Path
import os
import base64
import hashlib
import importlib.util
import json
import math
import re
import unicodedata
import secrets
import sys
import uuid
from urllib.parse import urlsplit

import httpx
import psycopg
from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from pydantic_settings import BaseSettings, SettingsConfigDict
from psycopg.rows import dict_row

# Resolve the repository root so the API can reuse the shared src/kfi model code.
PROJECT_ROOT = Path(__file__).resolve().parents[2]
SHARED_SRC = str(PROJECT_ROOT / "src")
if SHARED_SRC not in sys.path:
    sys.path.insert(0, SHARED_SRC)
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

LOG = logging.getLogger("kfi.api.live_scores")


async def _sportmonks_live_score_loop():
    """Poll Sportmonks from the existing API process; no separate worker is needed."""
    from kfi.ingest import sync_live_scores

    interval = max(30, int(os.getenv("KFI_LIVE_POLL_SECONDS", "60")))
    LOG.info("Sportmonks live-score polling enabled; interval=%s seconds", interval)
    while True:
        try:
            report = await asyncio.to_thread(sync_live_scores)
            LOG.info(
                "Sportmonks sync completed: received=%s saved_or_merged=%s",
                report.get("fixtures_received", 0),
                report.get("fixtures_saved_or_merged", 0),
            )
        except Exception:
            LOG.exception("Sportmonks live-score sync failed; retrying after interval")
        await asyncio.sleep(interval)


@asynccontextmanager
async def lifespan(_app):
    """Start live polling inside the existing API service when a token is configured."""
    task = None
    if os.getenv("SPORTMONKS_API_TOKEN", "").strip():
        task = asyncio.create_task(_sportmonks_live_score_loop())
    else:
        LOG.warning("Sportmonks live-score polling is disabled: SPORTMONKS_API_TOKEN is not set")
    try:
        yield
    finally:
        if task:
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass


app = FastAPI(title="Kyalo Football Intelligence API", version=settings.app_version, lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip() for origin in settings.allowed_origins.split(",") if origin.strip()],
    # Permit only this project's HTTPS Vercel preview deployments in addition
    # to the explicitly configured production/local origins.
    allow_origin_regex=r"^https://kyalo-football-intelligence-[a-z0-9-]+\.vercel\.app$",
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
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


def serialize_fixture_payload(payload: dict) -> dict:
    """Return fixture data with provider IDs preserved exactly for browser clients."""
    result = dict(payload)
    if result.get("fixture_id") is not None:
        result["fixture_id"] = str(result["fixture_id"])
    return result


PUBLIC_PREDICTION_FIELDS = (
    "prediction_id", "fixture_id", "generated_at_utc", "model_version",
    "model_status", "history_n", "home_team", "away_team", "competition",
    "fixture_date", "p_home", "p_draw", "p_away", "p_over_2_5", "p_btts_yes",
)

PUBLIC_MATCH_PREDICTION_FIELDS = (
    "prediction_id", "fixture_id", "generated_at_utc", "model_version",
    "model_status", "model_family", "dixon_coles_rho", "calibration_status",
    "training_cutoff", "history_n", "home_team", "away_team", "competition",
    "fixture_date", "p_home", "p_draw", "p_away", "p_over_2_5", "p_btts_yes",
    "probability_uncertainty", "prediction_1x2", "team_strength_evidence",
)


def fixture_statistics(conn, fixture_id: str, fixture: dict | None = None) -> list[dict]:
    """Return persisted team-level match statistics when the optional table exists."""
    table = conn.execute(
        "SELECT to_regclass('kfi_team_match_stats') AS table_name"
    ).fetchone()
    if not table or not table.get("table_name"):
        return []
    rows = conn.execute(
        """SELECT payload FROM kfi_team_match_stats
           WHERE payload->>'fixture_id' = %s
           ORDER BY payload->>'team_id'""",
        (str(fixture_id),),
    ).fetchall()
    statistics = [dict(row["payload"]) for row in rows]
    if fixture:
        home_id = str(fixture.get("home_id") or "")
        away_id = str(fixture.get("away_id") or "")
        statistics.sort(key=lambda item: (
            0 if str(item.get("team_id") or "") == home_id else
            1 if str(item.get("team_id") or "") == away_id else 2
        ))
    return statistics


def public_prediction_summary(payload: dict) -> dict:
    """Project a ledger record onto the intentionally limited public prediction feed."""
    probabilities = {
        "Home": payload.get("p_home", 0),
        "Draw": payload.get("p_draw", 0),
        "Away": payload.get("p_away", 0),
    }
    prediction = max(probabilities, key=probabilities.get) if any(probabilities.values()) else None
    item = {key: payload[key] for key in PUBLIC_PREDICTION_FIELDS if payload.get(key) is not None}
    if prediction:
        item["prediction_1x2"] = prediction
    return item


def public_match_prediction(payload: dict) -> dict:
    """Project a ledger record onto the public match-detail allowlist."""
    result = {key: payload[key] for key in PUBLIC_MATCH_PREDICTION_FIELDS
              if key in payload and key != "team_strength_evidence"}
    quality = payload.get("evidence_quality")
    snapshot = quality.get("feature_snapshot") if isinstance(quality, dict) else None
    if isinstance(snapshot, dict):
        values = snapshot.get("values")
        if snapshot.get("status") == "available" and isinstance(values, dict):
            allowed = ("home_elo", "away_elo", "elo_difference",
                       "home_form_points_per_match_last5", "away_form_points_per_match_last5",
                       "home_team_matches", "away_team_matches", "home_goals_for_avg",
                       "home_goals_against_avg", "away_goals_for_avg", "away_goals_against_avg")
            refs = snapshot.get("source_refs")
            result["team_strength_evidence"] = {
                "status": "available", "feature_set_version": snapshot.get("feature_set_version"),
                "snapshot_hash": snapshot.get("snapshot_hash"), "as_of": snapshot.get("as_of"),
                "source_count": len(refs) if isinstance(refs, list) else 0,
                "values": {key: values[key] for key in allowed if key in values},
            }
        else:
            result["team_strength_evidence"] = {"status": "unavailable"}
    return result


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
    try:
        async with httpx.AsyncClient(timeout=8) as client:
            response = await client.get(
                f"{settings.supabase_url.rstrip('/')}/auth/v1/user",
                headers={"Authorization": f"Bearer {token}", "apikey": settings.supabase_anon_key},
            )
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=503, detail="Authentication service is temporarily unavailable.") from exc
    if response.status_code in {401, 403}:
        raise HTTPException(status_code=401, detail="Your session is invalid or expired.")
    if response.status_code != 200:
        raise HTTPException(status_code=503, detail="Authentication service is temporarily unavailable.")
    try:
        user = response.json()
        user_id = user["id"]
        email = user.get("email")
    except (ValueError, KeyError, AttributeError, TypeError) as exc:
        raise HTTPException(status_code=503, detail="Authentication service returned an invalid response.") from exc
    return UserContext(id=str(user_id), email=email)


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
    return {"status": "ok", "service": "kfi-api", "version": settings.app_version,
            "timestamp_utc": datetime.now(timezone.utc).isoformat()}


@app.get("/v1/fixtures")
def fixtures(
    days: int = Query(default=7, ge=1, le=365),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0, le=100000),
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    competition: str | None = Query(default=None, max_length=120),
    country: str | None = Query(default=None, max_length=100),
    season: str | None = Query(default=None, max_length=20),
    status: str | None = Query(default=None, max_length=20),
    q: str | None = Query(default=None, max_length=100),
    conn=Depends(db_connection),
):
    """Search the shared fixture catalogue with bounded, parameterized filters."""
    today = datetime.now(timezone.utc).date()
    start_date = (date_from or today).isoformat()
    end_date = (date_to or (today + timedelta(days=days))).isoformat()
    if end_date < start_date:
        raise HTTPException(status_code=422, detail="date_to must be on or after date_from.")
    pattern = f"%{q.strip()}%" if q and q.strip() else None
    competition_pattern = f"%{competition.strip()}%" if competition and competition.strip() else None
    country_pattern = f"%{country.strip()}%" if country and country.strip() else None
    status_value = status.strip().upper() if status and status.strip() else None
    status_values = {
        "LIVE": ["LIVE", "IN_PLAY", "1H", "2H", "HT", "ET", "P"],
        "NS": ["NS", "TBD", "SCHEDULED", "TIMED"],
        "FT": ["FT", "AET", "PEN"],
        "PST": ["PST", "POSTPONED"],
    }.get(status_value, [status_value] if status_value else None)
    where = """
        COALESCE(payload->>'date', payload->>'fixture_date', '') >= %s
        AND COALESCE(payload->>'date', payload->>'fixture_date', '') <= %s
        AND (%s::text IS NULL OR COALESCE(payload->>'league', payload->>'competition', '') ILIKE %s)
        AND (%s::text IS NULL OR COALESCE(payload->>'country', '') ILIKE %s)
        AND (%s::text IS NULL OR COALESCE(payload->>'season', '') ILIKE %s)
        AND (%s::text IS NULL OR UPPER(COALESCE(payload->>'status', '')) = ANY(%s))
        AND (%s::text IS NULL OR
             COALESCE(payload->>'home_team', '') ILIKE %s OR
             COALESCE(payload->>'away_team', '') ILIKE %s)
    """
    season_pattern = f"%{season.strip()}%" if season and season.strip() else None
    params = (start_date, end_date, competition_pattern, competition_pattern,
              country_pattern, country_pattern, season_pattern, season_pattern,
              status_value, status_values, pattern, pattern, pattern)
    count_row = conn.execute(f"SELECT COUNT(*) AS total FROM kfi_fixtures WHERE {where}", params).fetchone()
    rows = conn.execute(
        f"""SELECT payload FROM kfi_fixtures WHERE {where}
            ORDER BY COALESCE(payload->>'date', payload->>'fixture_date', '') ASC,
                     COALESCE(payload->>'kickoff_time_local', '') ASC
            LIMIT %s OFFSET %s""",
        (*params, limit, offset),
    ).fetchall()
    # Fixture IDs can be 64-bit provider identifiers. Emit them as strings so
    # JavaScript clients do not round values beyond Number.MAX_SAFE_INTEGER.
    items = [serialize_fixture_payload(row["payload"]) for row in rows]
    return {
        "items": items,
        "count": int(count_row["total"]),
        "limit": limit,
        "offset": offset,
        "date_from": start_date,
        "date_to": end_date,
    }


@app.get("/v1/competitions")
def competitions(conn=Depends(db_connection)):
    """Return competition and country facets represented in the stored catalogue."""
    rows = conn.execute(
        """SELECT
               COALESCE(NULLIF(payload->>'league', ''), NULLIF(payload->>'competition', '')) AS competition,
               NULLIF(payload->>'country', '') AS country,
               ARRAY_AGG(DISTINCT NULLIF(payload->>'season', ''))
                   FILTER (WHERE NULLIF(payload->>'season', '') IS NOT NULL) AS seasons
           FROM kfi_fixtures
           WHERE COALESCE(payload->>'league', payload->>'competition', '') <> ''
           GROUP BY 1, 2
           ORDER BY competition, country"""
    ).fetchall()
    return {"items": [
        {"competition": row["competition"], "country": row["country"],
         "seasons": sorted(row.get("seasons") or [])}
        for row in rows
    ]}


def _expected_openfootball_catalogue() -> tuple[list[dict], str | None]:
    """Resolve the configured OpenFootball inventory without making network calls.

    Invalid operator configuration must not take down the entire coverage endpoint.
    """
    from kfi.providers import OpenFootballClient

    try:
        expected = []
        for url in OpenFootballClient.dataset_urls():
            parts = urlsplit(url)
            path_parts = [part for part in parts.path.split("/") if part]
            if len(path_parts) < 2 or not url.startswith(("https://", "http://")):
                continue
            season = path_parts[-2]
            dataset_code = path_parts[-1].removesuffix(".json")
            expected.append({
                "season": season,
                "competition_code": dataset_code,
                "dataset_url": url,
            })
        return sorted(expected, key=lambda item: (item["season"], item["competition_code"])), None
    except (ValueError, TypeError, json.JSONDecodeError) as exc:
        return [], f"OpenFootball catalogue configuration is invalid: {type(exc).__name__}: {exc}"


@app.get("/v1/coverage")
def coverage(conn=Depends(db_connection)):
    """Report only country, competition, season and source data present in KFI's catalogue."""
    summary = conn.execute(
        """SELECT COUNT(*) AS fixtures,
                  COUNT(DISTINCT NULLIF(payload->>'country', '')) AS countries,
                  COUNT(DISTINCT COALESCE(NULLIF(payload->>'league', ''),
                                          NULLIF(payload->>'competition', ''))) AS competitions,
                  COUNT(DISTINCT NULLIF(payload->>'season', '')) AS seasons,
                  MAX(updated_at) AS last_database_update,
                  MAX(NULLIF(payload->>'retrieved_at_utc', '')) AS last_provider_retrieval
           FROM kfi_fixtures"""
    ).fetchone()
    country_rows = conn.execute(
        """SELECT COALESCE(NULLIF(payload->>'country', ''), 'Unspecified') AS country,
                  COUNT(*) AS fixtures,
                  COUNT(DISTINCT COALESCE(NULLIF(payload->>'league', ''),
                                          NULLIF(payload->>'competition', ''))) AS competitions,
                  COUNT(DISTINCT NULLIF(payload->>'season', '')) AS seasons
           FROM kfi_fixtures
           GROUP BY 1 ORDER BY fixtures DESC, country ASC"""
    ).fetchall()
    competition_rows = conn.execute(
        """SELECT COALESCE(NULLIF(payload->>'country', ''), 'Unspecified') AS country,
                  COALESCE(NULLIF(payload->>'league', ''),
                           NULLIF(payload->>'competition', ''), 'Unspecified') AS competition,
                  COUNT(*) AS fixtures,
                  COUNT(DISTINCT NULLIF(payload->>'season', '')) AS seasons,
                  MAX(NULLIF(payload->>'retrieved_at_utc', '')) AS last_retrieval
           FROM kfi_fixtures
           GROUP BY 1, 2 ORDER BY country, competition"""
    ).fetchall()
    season_rows = conn.execute(
        """SELECT COALESCE(NULLIF(payload->>'country', ''), 'Unspecified') AS country,
                  COALESCE(NULLIF(payload->>'league', ''),
                           NULLIF(payload->>'competition', ''), 'Unspecified') AS competition,
                  COALESCE(NULLIF(payload->>'season', ''), 'Unspecified') AS season,
                  COUNT(*) AS fixtures
           FROM kfi_fixtures
           GROUP BY 1, 2, 3 ORDER BY country, competition, season"""
    ).fetchall()

    # Compare stored fixture provenance against every dataset configured for the
    # OpenFootball catalogue. A zero count is deliberately labelled "no records":
    # it can mean a 404, an empty upstream file, a failed import, or no matches.
    expected_datasets, catalogue_configuration_error = _expected_openfootball_catalogue()
    source_dataset_rows = conn.execute(
        """SELECT COALESCE(NULLIF(payload->>'source_urls', ''),
                           NULLIF(payload->>'source_url', '')) AS source_urls,
                  COUNT(*) AS fixtures
           FROM kfi_fixtures
           WHERE COALESCE(payload->>'data_sources', payload->>'data_source', '') ILIKE '%openfootball%'
           GROUP BY 1"""
    ).fetchall()
    dataset_fixture_counts = {}
    for row in source_dataset_rows:
        for dataset_url in str(row["source_urls"] or "").split(";"):
            dataset_url = dataset_url.strip()
            if dataset_url:
                dataset_fixture_counts[dataset_url] = (
                    dataset_fixture_counts.get(dataset_url, 0) + int(row["fixtures"] or 0)
                )
    catalogue_coverage = [
        {
            **dataset,
            "fixtures": dataset_fixture_counts.get(dataset["dataset_url"], 0),
            "status": "represented" if dataset_fixture_counts.get(dataset["dataset_url"], 0) > 0 else "no_fixture_records",
        }
        for dataset in expected_datasets
    ]
    represented_datasets = sum(item["fixtures"] > 0 for item in catalogue_coverage)
    provider_table = conn.execute(
        "SELECT to_regclass('public.kfi_provider_runs') AS table_name"
    ).fetchone()
    provider_rows = []
    if provider_table and provider_table.get("table_name"):
        provider_rows = conn.execute(
            """SELECT provider,
                      COUNT(*) AS runs,
                      COUNT(*) FILTER (WHERE status = 'success') AS successful_runs,
                      COUNT(*) FILTER (WHERE status = 'partial') AS partial_runs,
                      COUNT(*) FILTER (WHERE status = 'failed') AS failed_runs,
                      MAX(finished_at) AS last_finished_at,
                      (ARRAY_AGG(status ORDER BY finished_at DESC))[1] AS latest_status,
                      (ARRAY_AGG(error_summary ORDER BY finished_at DESC))[1] AS latest_error,
                      (ARRAY_AGG(details ORDER BY finished_at DESC))[1] AS latest_details
               FROM kfi_provider_runs
               GROUP BY provider ORDER BY provider"""
        ).fetchall()
    latest_openfootball_details = next(
        (row.get("latest_details") or {} for row in provider_rows
         if str(row.get("provider") or "").lower() == "openfootball"),
        {},
    )
    latest_dataset_outcomes = {
        item.get("dataset_url"): item
        for item in latest_openfootball_details.get("dataset_outcomes", [])
        if isinstance(item, dict) and item.get("dataset_url")
    }
    for dataset in catalogue_coverage:
        outcome = latest_dataset_outcomes.get(dataset["dataset_url"])
        if outcome:
            dataset["status"] = outcome.get("status") or dataset["status"]
            dataset["latest_run_fixtures"] = int(outcome.get("fixtures") or 0)
            dataset["error_type"] = outcome.get("error_type")
        else:
            dataset["latest_run_fixtures"] = None
            dataset["error_type"] = None

    missing_data = conn.execute(
        """SELECT COUNT(*) AS fixtures,
                  COUNT(*) FILTER (WHERE NULLIF(payload->>'season', '') IS NULL) AS missing_season,
                  COUNT(*) FILTER (WHERE NULLIF(payload->>'country', '') IS NULL) AS missing_country,
                  COUNT(*) FILTER (WHERE COALESCE(NULLIF(payload->>'league', ''),
                                                  NULLIF(payload->>'competition', '')) IS NULL) AS missing_competition,
                  COUNT(*) FILTER (WHERE NULLIF(payload->>'home_team', '') IS NULL) AS missing_home_team,
                  COUNT(*) FILTER (WHERE NULLIF(payload->>'away_team', '') IS NULL) AS missing_away_team,
                  COUNT(*) FILTER (WHERE NULLIF(payload->>'date', '') IS NULL
                                    AND NULLIF(payload->>'fixture_date', '') IS NULL) AS missing_date,
                  COUNT(*) FILTER (WHERE NULLIF(payload->>'data_source', '') IS NULL
                                    AND NULLIF(payload->>'data_sources', '') IS NULL) AS missing_source
           FROM kfi_fixtures"""
    ).fetchone()
    source_rows = conn.execute(
        """SELECT source, COUNT(*) AS fixtures
           FROM kfi_fixtures
           CROSS JOIN LATERAL unnest(string_to_array(
             COALESCE(NULLIF(payload->>'data_sources', ''),
                      NULLIF(payload->>'data_source', ''), 'unattributed'), ';'
           )) AS source_rows(source)
           GROUP BY source ORDER BY fixtures DESC, source"""
    ).fetchall()
    reconciliation_quality = conn.execute(
        """SELECT COUNT(*) AS fixtures,
                  COUNT(*) FILTER (WHERE payload->>'reconciliation_status' = 'score_conflict') AS score_conflicts,
                  COUNT(*) FILTER (WHERE payload->>'reconciliation_status' = 'reconciled') AS reconciled_multi_source,
                  COUNT(*) FILTER (WHERE cardinality(string_to_array(
                    COALESCE(NULLIF(payload->>'data_sources', ''),
                             NULLIF(payload->>'data_source', ''), ''), ';'
                  )) > 1) AS multi_source_fixtures
           FROM kfi_fixtures"""
    ).fetchone()
    try:
        stale_after_hours = float(os.getenv("KFI_PROVIDER_STALE_AFTER_HOURS", "36"))
        if not math.isfinite(stale_after_hours) or stale_after_hours <= 0:
            stale_after_hours = 36.0
    except (TypeError, ValueError, OverflowError):
        stale_after_hours = 36.0
    try:
        from kfi.ai_intelligence import source_registry
        source_slas = {
            str(item.get("key", "")).strip().lower(): item.get("freshness_sla_hours")
            for item in source_registry()
            if item.get("freshness_sla_hours") is not None
        }
    except Exception:
        source_slas = {}
    now_utc = datetime.now(timezone.utc)
    provider_health = []
    for row in provider_rows:
        last_finished = row["last_finished_at"]
        if last_finished and last_finished.tzinfo is None:
            last_finished = last_finished.replace(tzinfo=timezone.utc)
        age_hours = ((now_utc - last_finished).total_seconds() / 3600) if last_finished else None
        provider_key = str(row["provider"] or "").strip().lower()
        provider_key = {
            "football-data.org": "football_data_org",
            "api-football": "api_football",
        }.get(provider_key, provider_key.replace("-", "_").replace(".", "_"))
        provider_sla = source_slas.get(provider_key, stale_after_hours)
        try:
            provider_sla = float(provider_sla)
            if not math.isfinite(provider_sla) or provider_sla <= 0:
                provider_sla = stale_after_hours
        except (TypeError, ValueError, OverflowError):
            provider_sla = stale_after_hours
        latest_status = row["latest_status"]
        freshness_status = (
            "unknown" if age_hours is None
            else "stale" if age_hours > provider_sla
            else "fresh"
        )
        alert_reasons = []
        if latest_status == "failed":
            alert_reasons.append("latest_run_failed")
        elif latest_status == "partial":
            alert_reasons.append("latest_run_partial")
        if freshness_status == "stale":
            alert_reasons.append("provider_data_stale")
        alert_status = (
            "critical" if "latest_run_failed" in alert_reasons
            else "warning" if alert_reasons
            else "healthy" if freshness_status == "fresh" and latest_status == "success"
            else "unknown"
        )
        provider_health.append({
            "provider": row["provider"], "runs": int(row["runs"]),
            "successful_runs": int(row["successful_runs"]),
            "partial_runs": int(row["partial_runs"]), "failed_runs": int(row["failed_runs"]),
            "last_finished_at": last_finished.isoformat() if last_finished else None,
            "latest_status": latest_status, "latest_error": row["latest_error"],
            "age_hours": round(age_hours, 1) if age_hours is not None else None,
            "freshness_sla_hours": provider_sla,
            "freshness_status": freshness_status,
            "alert_status": alert_status,
            "alert_reasons": alert_reasons,
        })
    from kfi.completeness import build_historical_completeness
    historical_completeness = build_historical_completeness(catalogue_coverage)
    return {
        "summary": {
            "fixtures": int(summary["fixtures"] or 0),
            "countries": int(summary["countries"] or 0),
            "competitions": int(summary["competitions"] or 0),
            "seasons": int(summary["seasons"] or 0),
            "last_database_update": summary["last_database_update"].isoformat()
                if summary["last_database_update"] else None,
            "last_provider_retrieval": summary["last_provider_retrieval"],
        },
        "countries": [
            {"country": row["country"], "fixtures": int(row["fixtures"]),
             "competitions": int(row["competitions"]), "seasons": int(row["seasons"])}
            for row in country_rows
        ],
        "competitions": [
            {"country": row["country"], "competition": row["competition"],
             "fixtures": int(row["fixtures"]), "seasons": int(row["seasons"]),
             "last_retrieval": row["last_retrieval"]}
            for row in competition_rows
        ],
        "sources": [
            {"source": row["source"].strip(), "fixtures": int(row["fixtures"])}
            for row in source_rows
        ],
        "season_coverage": [
            {"country": row["country"], "competition": row["competition"],
             "season": row["season"], "fixtures": int(row["fixtures"])}
            for row in season_rows
        ],
        "catalogue_configuration_status": "invalid" if catalogue_configuration_error else "valid",
        "catalogue_configuration_error": catalogue_configuration_error,
        "catalogue_coverage": catalogue_coverage,
        "historical_completeness": historical_completeness,
        "reconciliation_quality": {
            "fixtures": int(reconciliation_quality["fixtures"] or 0),
            "multi_source_fixtures": int(reconciliation_quality["multi_source_fixtures"] or 0),
            "reconciled_multi_source": int(reconciliation_quality["reconciled_multi_source"] or 0),
            "score_conflicts": int(reconciliation_quality["score_conflicts"] or 0),
            "conflict_rate_pct": round(
                100 * int(reconciliation_quality["score_conflicts"] or 0)
                / int(reconciliation_quality["multi_source_fixtures"] or 1), 2
            ) if int(reconciliation_quality["multi_source_fixtures"] or 0) else None,
        },
        "catalogue_status_counts": {
            status: sum(1 for item in catalogue_coverage if item["status"] == status)
            for status in ("loaded", "missing", "empty", "download_failed", "parse_failed",
                           "represented", "no_fixture_records")
        },
        "catalogue_coverage_summary": {
            "provider": "openfootball",
            "expected_datasets": len(catalogue_coverage),
            "represented_datasets": represented_datasets,
            "datasets_without_fixture_records": len(catalogue_coverage) - represented_datasets,
            "representation_pct": round(100 * represented_datasets / len(catalogue_coverage), 1)
                if catalogue_coverage else None,
        },
        "catalogue_coverage_note": (
            ("The configured OpenFootball dataset inventory could not be evaluated. "
             + catalogue_configuration_error) if catalogue_configuration_error else
            "The expected inventory comes from the configured OpenFootball dataset URLs. "
            "A dataset is represented when at least one stored fixture retains its source URL. "
            "When available, statuses describe the latest provider catalogue run. "
            "Stored fixture provenance remains the independent historical representation check. "
            "A missing or empty status refers to the latest import, not a claim about global availability."
        ),
        "provider_health": provider_health,
        "provider_health_available": bool(provider_table and provider_table.get("table_name")),
        "provider_freshness_threshold_hours": stale_after_hours,
        "missing_data": {key: int(value or 0) for key, value in missing_data.items()},
        "coverage_note": "Counts describe records currently stored in KFI. They do not represent all competitions available worldwide or prove provider uptime."
    }


@app.get("/v1/overview")
def overview(conn=Depends(db_connection)):
    """Compact dashboard metrics derived from the shared KFI fixture and forecast ledgers."""
    today = datetime.now(timezone.utc).date().isoformat()
    fixture_stats = conn.execute(
        """SELECT COUNT(*) AS total,
                  COUNT(*) FILTER (WHERE COALESCE(payload->>'date', '') >= %s
                    AND UPPER(COALESCE(payload->>'status', '')) IN ('NS', 'TBD', 'SCHEDULED', 'TIMED')) AS upcoming,
                  COUNT(*) FILTER (WHERE UPPER(COALESCE(payload->>'status', '')) IN ('LIVE', 'IN_PLAY', '1H', '2H', 'HT', 'ET', 'P')) AS live,
                  COUNT(DISTINCT COALESCE(payload->>'league', payload->>'competition', '')) AS competitions
           FROM kfi_fixtures""",
        (today,),
    ).fetchone()
    prediction_stats = conn.execute(
        "SELECT COUNT(*) AS total FROM kfi_prediction_ledger"
    ).fetchone()
    return {
        "fixtures": int(fixture_stats["total"]),
        "upcoming": int(fixture_stats["upcoming"]),
        "live": int(fixture_stats["live"]),
        "competitions": int(fixture_stats["competitions"]),
        "predictions": int(prediction_stats["total"]),
        "as_of_utc": datetime.now(timezone.utc).isoformat(),
    }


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
    items = [public_prediction_summary(row["payload"]) for row in rows]
    return {"items": items, "count": len(items)}


@app.get("/v1/premium/predictions")
def premium_predictions(
    limit: int = Query(default=100, ge=1, le=500),
    user: UserContext = Depends(require_service_access("advanced_analysis")),
    conn=Depends(db_connection),
):
    rows = conn.execute(
        """SELECT payload FROM kfi_prediction_ledger
           ORDER BY payload->>'generated_at_utc' DESC LIMIT %s""",
        (limit,),
    ).fetchall()
    return {"items": [row["payload"] for row in rows], "count": len(rows),
            "subscriber_plan": user.plan}


@app.get("/v1/matches/{fixture_id}")
def match_detail(fixture_id: str, conn=Depends(db_connection)):
    """Return a fixture and the same limited forecast fields as the public feed."""
    fixture_row = conn.execute(
        """SELECT payload FROM kfi_fixtures
           WHERE payload->>'fixture_id' = %s
           ORDER BY updated_at DESC LIMIT 1""",
        (fixture_id,),
    ).fetchone()
    if not fixture_row:
        raise HTTPException(status_code=404, detail="Fixture not found in the current KFI catalogue.")
    prediction_row = conn.execute(
        """SELECT payload FROM kfi_prediction_ledger
           WHERE payload->>'fixture_id' = %s
           ORDER BY payload->>'generated_at_utc' DESC LIMIT 1""",
        (fixture_id,),
    ).fetchone()
    prediction = prediction_row["payload"] if prediction_row else None

    # Historical context is limited to the same competition/season and prior results.
    historical_intelligence = None
    fixture = fixture_row["payload"]
    home_team, away_team = fixture.get("home_team"), fixture.get("away_team")
    league_id, season = fixture.get("league_id"), fixture.get("season")
    if home_team and away_team and league_id is not None:
        try:
            import pandas as pd
            from kfi.competition import build_historical_team_intelligence
            from kfi.models import prior_fixture_mask

            season_clause = "AND payload->>'season' = %s" if season is not None else ""
            params = (str(league_id), str(season)) if season is not None else (str(league_id),)
            history_rows = conn.execute(
                """SELECT payload FROM kfi_fixtures
                   WHERE payload->>'league_id' = %s """ + season_clause + """
                   ORDER BY payload->>'date' ASC""",
                params,
            ).fetchall()
            history_frame = pd.DataFrame([row["payload"] for row in history_rows])
            if not history_frame.empty:
                history_frame = history_frame.loc[prior_fixture_mask(history_frame, fixture)].copy()
            historical_intelligence = build_historical_team_intelligence(
                history_frame, str(home_team), str(away_team), windows=(5, 10, 15)
            )
            historical_intelligence["competition_scope"] = (
                "competition_and_season" if season is not None else "competition_only"
            )
            historical_intelligence["season"] = season
            # Keep current-season form/table context separate from longer-run H2H.
            # Historical meetings from earlier seasons are useful context and must
            # still be strictly earlier than the target fixture.
            if season is not None:
                all_history_rows = conn.execute(
                    """SELECT payload FROM kfi_fixtures
                       WHERE payload->>'league_id' = %s
                       ORDER BY payload->>'date' ASC""",
                    (str(league_id),),
                ).fetchall()
                all_history_frame = pd.DataFrame([row["payload"] for row in all_history_rows])
                if not all_history_frame.empty:
                    all_history_frame = all_history_frame.loc[
                        prior_fixture_mask(all_history_frame, fixture)
                    ].copy()
                    h2h_intelligence = build_historical_team_intelligence(
                        all_history_frame, str(home_team), str(away_team), windows=(5, 10, 15)
                    )
                    historical_intelligence["head_to_head"] = h2h_intelligence["head_to_head"]
                    historical_intelligence["head_to_head_scope"] = "all_prior_seasons_same_competition"
                    historical_intelligence["head_to_head_source_matches"] = int(
                        h2h_intelligence["head_to_head"]["matches_available"]
                    )
        except (ImportError, KeyError, TypeError, ValueError):
            historical_intelligence = {
                "source_matches": 0,
                "data_limitations": ["Historical context is temporarily unavailable."],
            }

    if prediction is not None:
        prediction = public_match_prediction(prediction)
    return {
        "fixture": fixture_row["payload"],
        "prediction": prediction,
        "historical_intelligence": historical_intelligence,
        "match_statistics": fixture_statistics(conn, fixture_id, fixture_row["payload"]),
    }


@app.get("/v1/premium/matches/{fixture_id}")
def premium_match_detail(
    fixture_id: str,
    user: UserContext = Depends(require_service_access("advanced_analysis")),
    conn=Depends(db_connection),
):
    """Return detailed model output only to users entitled to advanced analysis."""
    fixture_row = conn.execute(
        """SELECT payload FROM kfi_fixtures
           WHERE payload->>'fixture_id' = %s
           ORDER BY updated_at DESC LIMIT 1""",
        (fixture_id,),
    ).fetchone()
    if not fixture_row:
        raise HTTPException(status_code=404, detail="Fixture not found in the current KFI catalogue.")
    prediction_row = conn.execute(
        """SELECT payload FROM kfi_prediction_ledger
           WHERE payload->>'fixture_id' = %s
           ORDER BY payload->>'generated_at_utc' DESC LIMIT 1""",
        (fixture_id,),
    ).fetchone()
    return {
        "fixture": fixture_row["payload"],
        "prediction": prediction_row["payload"] if prediction_row else None,
        "match_statistics": fixture_statistics(conn, fixture_id),
        "subscriber_plan": user.plan,
    }


@app.get("/v1/performance")
def prediction_performance(conn=Depends(db_connection)):
    """Evaluate settled forecasts, chronological holdout and probability reliability."""
    rows = conn.execute(
        """SELECT payload FROM kfi_prediction_ledger
           WHERE payload ? 'actual_1x2'
             AND payload->>'actual_1x2' IN ('Home', 'Draw', 'Away')
           ORDER BY payload->>'generated_at_utc' ASC"""
    ).fetchall()
    settled = [row["payload"] for row in rows]

    def wilson_interval(successes: int, total: int):
        if total <= 0:
            return None
        z = 1.96
        proportion = successes / total
        denominator = 1 + z * z / total
        centre = (proportion + z * z / (2 * total)) / denominator
        margin = (
            z * ((proportion * (1 - proportion) / total)
                 + z * z / (4 * total * total)) ** 0.5
        ) / denominator
        return [max(0.0, centre - margin), min(1.0, centre + margin)]

    def valid_1x2(item):
        try:
            p = [float(item.get(k)) for k in ("p_home", "p_draw", "p_away")]
            return all(0 <= v <= 1 for v in p) and sum(p) > 0
        except (TypeError, ValueError):
            return False

    def evaluate_1x2(items):
        evaluated, correct, briers, losses, bins = 0, 0, [], [], [
            {"lower": i / 5, "upper": (i + 1) / 5, "count": 0,
             "mean_confidence": 0.0, "observed_frequency": 0.0}
            for i in range(5)
        ]
        for item in items:
            if item.get("actual_1x2") not in ("Home", "Draw", "Away") or not valid_1x2(item):
                continue
            p = [float(item[k]) for k in ("p_home", "p_draw", "p_away")]
            total = sum(p)
            p = [max(1e-12, min(1 - 1e-12, v / total)) for v in p]
            actual = ("Home", "Draw", "Away").index(item["actual_1x2"])
            evaluated += 1
            correct += int(p.index(max(p)) == actual)
            briers.append(sum((v - (1.0 if j == actual else 0.0)) ** 2
                              for j, v in enumerate(p)) / 3)
            losses.append(-__import__("math").log(p[actual]))
            confidence = max(p)
            bucket = bins[min(4, int(confidence * 5))]
            bucket["count"] += 1
            bucket["mean_confidence"] += confidence
            bucket["observed_frequency"] += int(p.index(max(p)) == actual)
        for bucket in bins:
            if bucket["count"]:
                bucket["mean_confidence"] /= bucket["count"]
                bucket["observed_frequency"] /= bucket["count"]
            else:
                bucket["mean_confidence"] = None
                bucket["observed_frequency"] = None
        calibration_error = (
            sum(bucket["count"] * abs(bucket["mean_confidence"] - bucket["observed_frequency"])
                for bucket in bins if bucket["count"]) / evaluated
            if evaluated else None
        )
        return {
            "evaluated": evaluated,
            "accuracy": correct / evaluated if evaluated else None,
            "accuracy_ci_95": wilson_interval(correct, evaluated),
            "brier_score": sum(briers) / evaluated if evaluated else None,
            "log_loss": sum(losses) / evaluated if evaluated else None,
            "expected_calibration_error": calibration_error,
            "reliability": bins,
        }

    overall = evaluate_1x2(settled)
    valid_rows = [item for item in settled if valid_1x2(item)]
    # Keep forecasts generated in the same prediction cycle together; otherwise
    # one batch could be split across development and holdout partitions.
    generation_groups = {}
    for item in valid_rows:
        generation_key = str(item.get("generated_at_utc") or "unknown_generation_time")
        generation_groups.setdefault(generation_key, []).append(item)
    ordered_groups = list(generation_groups.values())
    target_split = int(len(valid_rows) * 0.7)
    cumulative = []
    running = 0
    for group in ordered_groups[:-1]:
        running += len(group)
        cumulative.append(running)
    split = min(cumulative, key=lambda value: abs(value - target_split)) if cumulative else len(valid_rows)
    holdout = evaluate_1x2(valid_rows[split:]) if split else evaluate_1x2([])
    market_stats = {}

    def evaluate_binary_market(items, actual_key, probability_key):
        evaluated, correct, briers, losses = 0, 0, [], []
        for item in items:
            actual = item.get(actual_key)
            try:
                probability = float(item.get(probability_key))
            except (TypeError, ValueError):
                continue
            if actual is None or not 0 <= probability <= 1:
                continue
            actual_bool = actual if isinstance(actual, bool) else str(actual).lower() in ("true", "1", "yes")
            target = int(actual_bool)
            evaluated += 1
            correct += int((probability >= 0.5) == actual_bool)
            briers.append((probability - target) ** 2)
            losses.append(-__import__("math").log(
                max(1e-12, probability if target else 1 - probability)
            ))
        reliability = []
        for bucket_index in range(5):
            lower, upper = bucket_index / 5, (bucket_index + 1) / 5
            bucket_rows = [
                (float(item[probability_key]), bool(
                    item[actual_key] if isinstance(item[actual_key], bool)
                    else str(item[actual_key]).lower() in ("true", "1", "yes")
                ))
                for item in items
                if item.get(actual_key) is not None
                and isinstance(item.get(probability_key), (int, float))
                and lower <= float(item[probability_key]) < (upper if bucket_index < 4 else upper + 1e-12)
            ]
            reliability.append({
                "lower": lower, "upper": upper, "count": len(bucket_rows),
                "mean_probability": (
                    sum(value for value, _ in bucket_rows) / len(bucket_rows)
                    if bucket_rows else None
                ),
                "observed_frequency": (
                    sum(int(actual) for _, actual in bucket_rows) / len(bucket_rows)
                    if bucket_rows else None
                ),
            })
        ece = (
            sum(
                bucket["count"] * abs(bucket["mean_probability"] - bucket["observed_frequency"])
                for bucket in reliability if bucket["count"]
            ) / evaluated if evaluated else None
        )
        brier = sum(briers) / evaluated if evaluated else None
        minimum_sample = max(20, int(os.getenv("KFI_CALIBRATION_MIN_SAMPLE", "100")))
        max_ece = float(os.getenv("KFI_CALIBRATION_MAX_ECE", "0.10"))
        max_brier = float(os.getenv("KFI_CALIBRATION_MAX_BRIER", "0.25"))
        gate = (
            "insufficient_evidence" if evaluated < minimum_sample else
            "review_required" if ece is None or brier is None or ece > max_ece or brier > max_brier else
            "candidate_for_review"
        )
        return {
            "evaluated": evaluated,
            "accuracy": correct / evaluated if evaluated else None,
            "accuracy_ci_95": wilson_interval(correct, evaluated),
            "brier_score": brier,
            "log_loss": sum(losses) / evaluated if evaluated else None,
            "expected_calibration_error": ece,
            "reliability": reliability,
            "calibration_gate": {
                "status": gate,
                "minimum_sample": minimum_sample,
                "maximum_ece": max_ece,
                "maximum_brier": max_brier,
                "note": "Candidate status is a review signal only; it never deploys or calibrates a model automatically.",
            },
        }

    for threshold in ("0_5", "1_5", "2_5", "3_5", "4_5", "5_5"):
        for direction in ("over", "under"):
            market = f"{direction}_{threshold}"
            market_stats[market] = evaluate_binary_market(
                settled, f"actual_{market}", f"p_{market}"
            )
    market_stats["btts_yes"] = evaluate_binary_market(
        settled, "actual_btts_yes", "p_btts_yes"
    )
    market_stats["btts_no"] = evaluate_binary_market(
        settled, "actual_btts_no", "p_btts_no"
    )
    for market, actual_key, probability_key in (
        ("double_chance_1x", "actual_double_chance_1x", "p_home_or_draw"),
        ("double_chance_x2", "actual_double_chance_x2", "p_away_or_draw"),
        ("double_chance_12", "actual_double_chance_12", "p_home_or_away"),
    ):
        market_stats[market] = evaluate_binary_market(
            settled, actual_key, probability_key
        )

    for market, actual_key, prediction_key in (
        ("total_corners", "actual_total_corners", "expected_corners"),
        ("total_yellow_cards", "actual_total_yellow_cards", "expected_yellow_cards"),
        ("total_red_cards", "actual_total_red_cards", "expected_red_cards"),
    ):
        absolute_errors, squared_errors = [], []
        for item in settled:
            try:
                actual_value = float(item.get(actual_key))
                predicted_value = float(item.get(prediction_key))
            except (TypeError, ValueError):
                continue
            if not (__import__("math").isfinite(actual_value)
                    and __import__("math").isfinite(predicted_value)):
                continue
            absolute_errors.append(abs(predicted_value - actual_value))
            squared_errors.append((predicted_value - actual_value) ** 2)
        market_stats[market] = {
            "evaluated": len(absolute_errors),
            "mae": sum(absolute_errors) / len(absolute_errors) if absolute_errors else None,
            "rmse": (sum(squared_errors) / len(squared_errors)) ** 0.5 if squared_errors else None,
            "note": "Count forecast evaluated only where the completed fixture includes the corresponding actual statistic.",
        }

    exact_evaluated = exact_correct = 0
    for item in settled:
        actual_score = item.get("actual_correct_score")
        candidates = item.get("top_score_candidates") or item.get("score_candidates") or []
        if not actual_score or not isinstance(candidates, list):
            continue
        exact_evaluated += 1
        candidate_scores = {
            f"{candidate.get('home_goals')}-{candidate.get('away_goals')}"
            for candidate in candidates if isinstance(candidate, dict)
            and candidate.get("home_goals") is not None and candidate.get("away_goals") is not None
        }
        exact_correct += int(str(actual_score) in candidate_scores)
    market_stats["correct_score_top_candidates"] = {
        "evaluated": exact_evaluated,
        "top_candidate_hit_rate": exact_correct / exact_evaluated if exact_evaluated else None,
        "note": "Hit rate among stored candidate score lists; no score-probability scoring is inferred.",
    }

    def grouped_1x2(group_key):
        groups = {}
        for item in settled:
            label = str(item.get(group_key) or "Unspecified")
            groups.setdefault(label, []).append(item)
        output = []
        for label, items in groups.items():
            metrics = evaluate_1x2(items)
            output.append({
                "name": label,
                **metrics,
                "sample_status": "descriptive_only" if metrics["evaluated"] < 30 else "reviewable_sample",
                "minimum_sample_for_comparison": 30,
            })
        return sorted(output, key=lambda row: (row["evaluated"], row["name"]), reverse=True)

    competition_comparison = grouped_1x2("competition")
    model_comparison = grouped_1x2("model_version")
    available = overall["evaluated"] > 0
    return {
        "available": available,
        "settled_predictions": len(settled),
        "evaluated_1x2": overall["evaluated"],
        "accuracy_1x2": overall["accuracy"],
        "brier_score_1x2": overall["brier_score"],
        "log_loss_1x2": overall["log_loss"],
        "calibration_gate_1x2": {
            "status": (
                "insufficient_evidence" if overall["evaluated"] < max(20, int(os.getenv("KFI_CALIBRATION_MIN_SAMPLE", "100"))) else
                "review_required" if overall["expected_calibration_error"] is None
                or overall["expected_calibration_error"] > float(os.getenv("KFI_CALIBRATION_MAX_ECE", "0.10"))
                or overall["brier_score"] is None
                or overall["brier_score"] > float(os.getenv("KFI_CALIBRATION_MAX_BRIER", "0.25")) else
                "candidate_for_review"
            ),
            "minimum_sample": max(20, int(os.getenv("KFI_CALIBRATION_MIN_SAMPLE", "100"))),
            "maximum_ece": float(os.getenv("KFI_CALIBRATION_MAX_ECE", "0.10")),
            "maximum_brier": float(os.getenv("KFI_CALIBRATION_MAX_BRIER", "0.25")),
            "note": "A candidate must still pass independent review and out-of-sample validation before release.",
        },
        "markets": market_stats,
        "competition_comparison_1x2": competition_comparison,
        "model_comparison_1x2": model_comparison,
        "comparison_note": "Group metrics are descriptive and are not a controlled head-to-head test. Groups with fewer than 30 settled forecasts are flagged descriptive-only; differences do not establish model superiority.",
        "chronological_evaluation": {
            "method": "First 70% of settled forecasts by generation time are development history; final 30% are untouched chronological holdout.",
            "holdout": holdout,
            "development_count": split,
            "holdout_count": len(valid_rows) - split,
        },
        "calibration": {
            "status": "diagnostic_only",
            "method": "Five-bin reliability summary; no fitted calibration transform is applied.",
            "minimum_settled_samples_for_calibrator": 200,
            "note": "A calibration model will only be fitted from earlier settled forecasts and evaluated on later unseen forecasts after the sample threshold is met.",
        },
        "message": "Metrics are computed from reconciled forecasts and completed results. The chronological holdout is not used to fit a calibrator.",
    }



@app.get("/v1/backtest")
def prediction_backtest(
    competition: str | None = Query(default=None, max_length=120),
    evaluation: str = Query(default="walk_forward", max_length=30),
    holdout_season: str | None = Query(default=None, max_length=20),
    max_test: int = Query(default=100, ge=25, le=150),
    minimum_train: int = Query(default=30, ge=10, le=200),
    user: UserContext = Depends(require_service_access("research_backtesting")),
    conn=Depends(db_connection),
):
    """Run bounded, membership-gated walk-forward or strict season-holdout evaluation."""
    # Direct function calls in tests/tools receive FastAPI Query objects for
    # omitted arguments; unwrap them while HTTP requests already supply values.
    if not isinstance(evaluation, str):
        evaluation = getattr(evaluation, "default", "walk_forward")
    if not isinstance(holdout_season, (str, type(None))):
        holdout_season = getattr(holdout_season, "default", None)
    if evaluation not in {"walk_forward", "season_holdout", "market_walk_forward", "market_specialist_walk_forward", "market_expanding", "market_season_holdout", "market_calibrated_holdout"}:
        raise HTTPException(
            status_code=422,
            detail="evaluation must be walk_forward, season_holdout, market_walk_forward, market_specialist_walk_forward, market_expanding, market_season_holdout or market_calibrated_holdout."
        )
    rows = conn.execute(
        """SELECT payload FROM kfi_fixtures
           WHERE UPPER(COALESCE(payload->>'status', '')) IN ('FT', 'AET', 'PEN', 'FINISHED')
             AND COALESCE(payload->>'home_goals', payload->>'home_score') IS NOT NULL
             AND COALESCE(payload->>'away_goals', payload->>'away_score') IS NOT NULL
             AND (%s::text IS NULL OR
                  COALESCE(payload->>'competition', payload->>'league', '') ILIKE %s)
           ORDER BY COALESCE(payload->>'date', payload->>'fixture_date', '') ASC""",
        (competition.strip() if competition and competition.strip() else None,
         f"%{competition.strip()}%" if competition and competition.strip() else None),
    ).fetchall()
    completed = [row["payload"] for row in rows]
    required = ("date", "league_id", "fixture_id", "home_id", "away_id",
                "home_goals", "away_goals")
    normalized = []
    for source in completed:
        item = dict(source)
        aliases = {
            "date": ("fixture_date",),
            "league_id": ("competition_id", "league"),
            "home_goals": ("home_score",),
            "away_goals": ("away_score",),
        }
        for target, candidates in aliases.items():
            if item.get(target) is None:
                item[target] = next((item.get(key) for key in candidates if item.get(key) is not None), None)
        normalized.append(item)
    usable = [item for item in normalized if all(item.get(key) is not None for key in required)]
    if not usable:
        return {
            "available": False, "message": "No completed fixtures with the team and competition identifiers required for walk-forward evaluation.",
            "completed_catalogue_rows": len(completed), "usable_completed_fixtures": 0,
            "competition_filter": competition, "max_test": max_test,
            "minimum_train": minimum_train,
        }

    try:
        import pandas as pd
        from src.kfi.models import (
            paired_model_comparison, walk_forward_model_comparison,
            season_holdout_backtest, walk_forward_market_backtest,
        )
        from src.kfi.ai_intelligence import (
            evaluate_market_walk_forward, evaluate_market_season_holdout,
            evaluate_market_three_way_calibration,
        )
    except ImportError as exc:
        raise HTTPException(status_code=503, detail="Backtesting engine dependencies are not installed.") from exc

    frame = pd.DataFrame(usable)
    if evaluation == "market_calibrated_holdout":
        research = evaluate_market_three_way_calibration(
            frame,
            minimum_train_rows=max(20, minimum_train),
            minimum_calibration_rows=max(20, minimum_train),
            minimum_test_rows=max(2, min(max_test, 40)),
        )
        return {
            **research,
            "available": research.get("status") == "research_only",
            "evaluation": evaluation,
            "research_evaluation": research.get("evaluation"),
            "message": research.get("note") or research.get("reason") or research.get("status", "No eligible calibration evaluation."),
            "completed_catalogue_rows": len(completed),
            "usable_completed_fixtures": len(usable),
            "competition_filter": competition,
        }

    if evaluation in {"market_expanding", "market_season_holdout"}:
        if evaluation == "market_expanding":
            research = evaluate_market_walk_forward(
                frame,
                minimum_train_rows=max(20, minimum_train),
                test_window=max(2, max_test),
                step_size=max(1, max_test),
                max_folds=3,
            )
        else:
            research = evaluate_market_season_holdout(
                frame,
                minimum_train_rows=max(20, minimum_train),
                minimum_test_rows=max(2, min(max_test, 20)),
            )
        valid_folds = [
            fold for fold in research.get("folds", [])
            if fold.get("status") == "research_only"
        ]
        return {
            "available": bool(valid_folds),
            "evaluation": evaluation,
            "message": research.get("note") or research.get("status", "No eligible research folds."),
            "status": research.get("status"),
            "promotion_eligible": False,
            "completed_catalogue_rows": len(completed),
            "usable_completed_fixtures": len(usable),
            "competition_filter": competition,
            "fold_count": len(valid_folds),
            "folds": research.get("folds", []),
        }

    if evaluation == "market_specialist_walk_forward":
        from src.kfi.market_evaluation import walk_forward_specialist_market_backtest
        market_summary, market_forecasts, message = walk_forward_specialist_market_backtest(
            frame, max_test=max_test, minimum_train=minimum_train,
            minimum_evaluation_n=100,
        )
        if market_summary.empty or market_forecasts.empty:
            return {
                "available": False, "evaluation": evaluation,
                "message": message or "No specialist market forecasts had sufficient prior same-competition history.",
                "completed_catalogue_rows": len(completed),
                "usable_completed_fixtures": len(usable),
                "competition_filter": competition, "max_test": max_test,
                "minimum_train": minimum_train, "specialist_markets": [], "sample_forecasts": [],
            }
        sample = market_forecasts.head(60).copy()
        sample["date"] = sample["date"].astype(str)
        # Mixed market types have intentionally sparse columns; replace NaN
        # with JSON null before the FastAPI response encoder sees the records.
        market_summary_records = (
            market_summary.astype(object).where(pd.notna(market_summary), None)
            .to_dict(orient="records")
        )
        sample_forecast_records = (
            sample.astype(object).where(pd.notna(sample), None)
            .to_dict(orient="records")
        )
        return {
            "available": True, "evaluation": evaluation,
            "message": (
                "Research-only specialist market evaluation. Each forecast uses only earlier "
                "completed matches in the same competition. The 100-observation gate is an "
                "evidence threshold, not a calibration or production approval."
            ),
            "completed_catalogue_rows": len(completed),
            "usable_completed_fixtures": len(usable),
            "competition_filter": competition,
            "minimum_train": minimum_train, "max_test": max_test,
            "specialist_markets": market_summary_records,
            "sample_forecasts": sample_forecast_records,
            "promotion_eligible": False,
        }

    if evaluation == "market_walk_forward":
        market_summary, market_forecasts, message = walk_forward_market_backtest(
            frame, max_test=max_test, minimum_train=minimum_train
        )
        if market_summary.empty or market_forecasts.empty:
            return {
                "available": False, "evaluation": evaluation,
                "message": message or "No market forecasts had sufficient prior same-competition history.",
                "completed_catalogue_rows": len(completed),
                "usable_completed_fixtures": len(usable),
                "competition_filter": competition, "max_test": max_test,
                "minimum_train": minimum_train, "markets": [], "sample_forecasts": [],
            }
        sample = market_forecasts.head(40).copy()
        sample["date"] = sample["date"].astype(str)
        return {
            "available": True, "evaluation": evaluation,
            "message": (
                "Market-specific chronological walk-forward evaluation. Each forecast uses "
                "only earlier completed matches in the same competition. Metrics are descriptive "
                "and do not calibrate or promote the live model."
            ),
            "completed_catalogue_rows": len(completed),
            "usable_completed_fixtures": len(usable),
            "competition_filter": competition,
            "minimum_train": minimum_train, "max_test": max_test,
            "markets": market_summary.to_dict(orient="records"),
            "sample_forecasts": sample.to_dict(orient="records"),
        }

    if evaluation == "season_holdout":
        if "season" not in frame.columns:
            return {
                "available": False,
                "evaluation": evaluation,
                "message": "Season labels are not present in the completed fixture catalogue; season-holdout evaluation cannot run.",
                "completed_catalogue_rows": len(completed),
                "usable_completed_fixtures": len(usable),
                "competition_filter": competition,
            }
        report, forecasts, competition_results = season_holdout_backtest(
            frame, holdout_season=holdout_season,
            minimum_train=minimum_train, max_test=max_test
        )
        if forecasts.empty:
            return {
                "available": False, "evaluation": evaluation, **report,
                "completed_catalogue_rows": len(completed),
                "usable_completed_fixtures": len(usable),
                "competition_filter": competition,
                "sample_forecasts": [],
                "competition_results": [],
            }
        sample = forecasts.head(25).copy()
        sample["date"] = sample["date"].astype(str)
        return {
            "available": True, "evaluation": evaluation,
            "message": "Strict season holdout research evaluation. No fixtures from the held-out season are used for training. Results are descriptive and uncalibrated.",
            **report,
            "completed_catalogue_rows": len(completed),
            "usable_completed_fixtures": len(usable),
            "competition_filter": competition,
            "minimum_train": minimum_train,
            "max_test": max_test,
            "competition_results": competition_results.to_dict(orient="records"),
            "sample_forecasts": sample.to_dict(orient="records"),
        }

    summary, forecasts, message = walk_forward_model_comparison(
        frame, max_test=max_test, minimum_train=minimum_train
    )
    if summary.empty or forecasts.empty:
        return {
            "available": False, "message": message or "Insufficient prior same-competition history for the selected test window.",
            "completed_catalogue_rows": len(completed), "usable_completed_fixtures": len(usable),
            "competition_filter": competition, "max_test": max_test,
            "minimum_train": minimum_train, "models": [], "paired_comparisons": [],
            "sample_forecasts": [],
        }

    paired = paired_model_comparison(forecasts)
    # Keep model comparisons visible at competition level as well as pooled.
    # Small groups are explicitly descriptive; they are not used for automatic promotion.
    competition_models = []
    if "league_id" in forecasts.columns:
        grouped = forecasts.groupby(["league_id", "model"], dropna=False, sort=True)
        for (league_id, model_name), group in grouped:
            n = int(group["fixture_id"].nunique())
            competition_models.append({
                "league_id": str(league_id),
                "model": str(model_name),
                "evaluated_fixtures": n,
                "accuracy": float(group["correct"].mean()),
                "brier": float(group["brier"].mean()),
                "log_loss": float(group["log_loss"].mean()),
                "period_start": str(group["date"].min()),
                "period_end": str(group["date"].max()),
                "sample_status": "descriptive_only" if n < 30 else "observational",
            })
    summary_records = summary.copy()
    for column in ("period_start", "period_end"):
        if column in summary_records:
            summary_records[column] = summary_records[column].astype(str)
    forecast_records = forecasts.head(20).copy()
    if "date" in forecast_records:
        forecast_records["date"] = forecast_records["date"].astype(str)
    return {
        "available": True,
        "message": "Research backtest only. Walk-forward results are historical diagnostics, not a guarantee of future predictive performance.",
        "method": "Chronological expanding-window evaluation; same-competition training only; each test fixture uses strictly prior history.",
        "completed_catalogue_rows": len(completed),
        "usable_completed_fixtures": len(usable),
        "evaluated_fixtures": int(forecasts["fixture_id"].nunique()),
        "forecast_rows": int(len(forecasts)),
        "competition_filter": competition,
        "max_test": max_test,
        "minimum_train": minimum_train,
        "models": summary_records.to_dict(orient="records"),
        "paired_comparisons": paired.to_dict(orient="records"),
        "competition_models": competition_models,
        "sample_forecasts": forecast_records.to_dict(orient="records"),
        "comparison_note": "Paired model metrics use only the exact intersection of fixtures evaluated by every compared model. Results are descriptive and are not a significance test.",
    }



class FixtureAdjudicationRequest(BaseModel):
    fixture_id: str
    result_status: str = "FT"
    home_goals: int
    away_goals: int
    rationale: str


class FixtureAdjudicationWithdrawal(BaseModel):
    rationale: str


class AdminSubscriptionUpdate(BaseModel):
    plan: str | None = None
    status: str | None = None
    current_period_end: datetime | None = None


class AdminCampaignCreate(BaseModel):
    name: str
    advertiser: str | None = None
    placement: str = "homepage"
    format: str = "banner"
    creative_url: str | None = None
    destination_url: str | None = None
    headline: str
    body: str | None = None
    status: str = "draft"
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    budget_minor: int | None = None
    currency: str = "KES"


class AdminCampaignUpdate(BaseModel):
    name: str | None = None
    advertiser: str | None = None
    placement: str | None = None
    format: str | None = None
    creative_url: str | None = None
    destination_url: str | None = None
    headline: str | None = None
    body: str | None = None
    status: str | None = None
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    budget_minor: int | None = None
    currency: str | None = None


class AdminMarketingCampaignCreate(BaseModel):
    name: str
    objective: str
    channel: str
    audience_segment: str = "all_opted_in"
    message: str | None = None
    landing_url: str | None = None
    budget_minor: int | None = None
    currency: str = "KES"
    starts_at: datetime | None = None
    ends_at: datetime | None = None


class AdminMarketingCampaignUpdate(BaseModel):
    status: str | None = None
    message: str | None = None
    landing_url: str | None = None
    starts_at: datetime | None = None
    ends_at: datetime | None = None


class MarketingPreferencesUpdate(BaseModel):
    email_marketing_opt_in: bool | None = None
    push_marketing_opt_in: bool | None = None
    in_app_marketing_opt_in: bool | None = None


class MarketingUnsubscribeRequest(BaseModel):
    token: str


class ReferralCodeAdminUpdate(BaseModel):
    status: str | None = None
    reward_type: str | None = None
    reward_value: int | None = None
    max_redemptions: int | None = None
    expires_at: datetime | None = None


class ReferralRewardDecision(BaseModel):
    status: str
    fulfillment_reference: str | None = None
    review_note: str | None = None


class AdminServiceUpdate(BaseModel):
    name: str | None = None
    description: str | None = None
    category: str | None = None
    access_level: str | None = None
    status: str | None = None
    display_order: int | None = None
    metadata: dict | None = None


def require_admin(user: UserContext = Depends(current_user), conn=Depends(db_connection)) -> UserContext:
    row = conn.execute(
        """SELECT role FROM kfi_admin_users
           WHERE user_id = %s AND status = 'active'""",
        (user.id,),
    ).fetchone()
    if not row:
        raise HTTPException(status_code=403, detail="Administrator access is required.")
    user.plan = row["role"]
    return user


def require_admin_roles(*allowed_roles):
    def dependency(admin: UserContext = Depends(require_admin)) -> UserContext:
        if admin.plan != "super_admin" and admin.plan not in allowed_roles:
            raise HTTPException(status_code=403, detail="Your administrator role does not permit this operation.")
        return admin
    return dependency


def _validate_campaign_url(value: str | None, field_name: str):
    if value is None or value == "":
        return
    parsed = urlsplit(value)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise HTTPException(status_code=422, detail=f"{field_name} must be a valid HTTP or HTTPS URL.")


def _admin_audit(conn, actor: UserContext, action: str, entity_type: str,
                 entity_id: str | None = None, details: dict | None = None):
    conn.execute(
        """INSERT INTO kfi_admin_audit_log
           (actor_user_id, action, entity_type, entity_id, details)
           VALUES (%s, %s, %s, %s, %s::jsonb)""",
        (actor.id, action, entity_type, entity_id, json.dumps(details or {}, default=str)),
    )


@app.get("/v1/ad-campaigns")
def public_ad_campaigns(
    placement: str = Query(..., max_length=30),
    limit: int = Query(default=2, ge=1, le=5),
    conn=Depends(db_connection),
):
    """Return active, in-window campaigns for a labelled sponsored placement."""
    if placement not in {"homepage", "dashboard", "fixtures", "predictions", "performance", "coverage", "premium", "sidebar"}:
        raise HTTPException(status_code=422, detail="Unsupported advert placement.")
    rows = conn.execute(
        """SELECT id, name, advertiser, format, creative_url,
                  destination_url, headline, body, placement
           FROM kfi_ad_campaigns
           WHERE placement = %s AND status = 'active'
             AND (starts_at IS NULL OR starts_at <= NOW())
             AND (ends_at IS NULL OR ends_at > NOW())
           ORDER BY created_at DESC LIMIT %s""",
        (placement, limit),
    ).fetchall()
    return {"items": [dict(row) for row in rows]}


class AdEventRequest(BaseModel):
    event_key: str


def _record_ad_event(campaign_id: uuid.UUID, event_type: str, event_key: str, conn):
    key = event_key.strip()
    if len(key) < 16 or len(key) > 120:
        raise HTTPException(status_code=422, detail="A valid event key is required.")
    campaign = conn.execute(
        """SELECT id, placement FROM kfi_ad_campaigns
           WHERE id = %s AND status = 'active'
             AND (starts_at IS NULL OR starts_at <= NOW())
             AND (ends_at IS NULL OR ends_at > NOW())""",
        (campaign_id,),
    ).fetchone()
    if not campaign:
        return False
    inserted = conn.execute(
        """INSERT INTO kfi_ad_events(campaign_id,event_type,event_key,placement)
           VALUES (%s,%s,%s,%s) ON CONFLICT(event_key) DO NOTHING
           RETURNING campaign_id""",
        (campaign_id, event_type, key, campaign["placement"]),
    ).fetchone()
    if inserted:
        counter = "impressions" if event_type == "impression" else "clicks"
        conn.execute(
            f"UPDATE kfi_ad_campaigns SET {counter} = {counter} + 1 WHERE id = %s",
            (campaign_id,),
        )
    conn.commit()
    return bool(inserted)


@app.post("/v1/ad-campaigns/{campaign_id}/impression")
def record_ad_impression(campaign_id: uuid.UUID, request: AdEventRequest, conn=Depends(db_connection)):
    return {"recorded": _record_ad_event(campaign_id, "impression", request.event_key, conn)}


@app.post("/v1/ad-campaigns/{campaign_id}/click")
def record_ad_click(campaign_id: uuid.UUID, request: AdEventRequest, conn=Depends(db_connection)):
    return {"recorded": _record_ad_event(campaign_id, "click", request.event_key, conn)}



@app.get("/v1/admin/marketing/campaigns")
def admin_marketing_campaigns(
    admin: UserContext = Depends(require_admin_roles("content_admin", "operations_admin")),
    conn=Depends(db_connection),
):
    rows = conn.execute(
        """SELECT c.*,
             COUNT(e.id) FILTER (WHERE e.event_type='sent') AS sent,
             COUNT(e.id) FILTER (WHERE e.event_type='opened') AS opened,
             COUNT(e.id) FILTER (WHERE e.event_type='clicked') AS clicked,
             COUNT(e.id) FILTER (WHERE e.event_type='signup') AS signups,
             COUNT(e.id) FILTER (WHERE e.event_type='purchase') AS purchases
           FROM kfi_marketing_campaigns c
           LEFT JOIN kfi_marketing_events e ON e.campaign_id=c.id
           GROUP BY c.id ORDER BY c.created_at DESC LIMIT 300"""
    ).fetchall()
    return {"items": [dict(row) for row in rows]}


@app.get("/v1/admin/marketing/analytics")
def admin_marketing_analytics(
    admin: UserContext = Depends(require_admin_roles("content_admin", "operations_admin", "finance_admin")),
    conn=Depends(db_connection),
):
    events = conn.execute(
        """SELECT event_type, channel, COUNT(*) AS total,
                  COALESCE(SUM(value_minor),0) AS value_minor,
                  MAX(currency) AS currency
           FROM kfi_marketing_events
           WHERE created_at >= NOW() - INTERVAL '90 days'
           GROUP BY event_type, channel ORDER BY channel, event_type"""
    ).fetchall()
    campaigns = conn.execute(
        """SELECT COUNT(*) AS total,
                  COUNT(*) FILTER (WHERE status='draft') AS drafts,
                  COUNT(*) FILTER (WHERE status IN ('scheduled','active')) AS planned_or_active,
                  COUNT(*) FILTER (WHERE status='completed') AS completed
           FROM kfi_marketing_campaigns"""
    ).fetchone()
    audience = conn.execute(
        """SELECT
             COUNT(*) FILTER (WHERE p.email_marketing_opt_in) AS email_opted_in,
             COUNT(*) FILTER (WHERE p.push_marketing_opt_in) AS push_opted_in,
             COUNT(*) FILTER (WHERE p.in_app_marketing_opt_in) AS in_app_opted_in
           FROM kfi_marketing_preferences p"""
    ).fetchone()
    delivery = conn.execute(
        """SELECT status, COUNT(*) AS total,
                  COUNT(*) FILTER (WHERE attempts >= 3) AS repeated_failures,
                  MIN(created_at) FILTER (WHERE status IN ('queued','failed')) AS oldest_pending
           FROM kfi_email_outbox
           WHERE template_key='marketing_campaign'
           GROUP BY status ORDER BY status"""
    ).fetchall()
    return {"events": [dict(row) for row in events], "campaigns": dict(campaigns),
            "consented_audiences": dict(audience), "delivery": [dict(row) for row in delivery],
            "window_days": 90,
            "note": "Only recorded marketing events and explicit channel preferences are counted. Delivery counts reflect the marketing email outbox; consent is rechecked before send."}


@app.post("/v1/admin/marketing/campaigns", status_code=201)
def admin_create_marketing_campaign(
    request: AdminMarketingCampaignCreate,
    admin: UserContext = Depends(require_admin_roles("content_admin", "operations_admin")),
    conn=Depends(db_connection),
):
    name = request.name.strip()
    if not name or len(name) > 160:
        raise HTTPException(status_code=422, detail="Campaign name must contain 1 to 160 characters.")
    if request.objective not in {"acquisition","activation","conversion","retention","referral","brand_awareness"}:
        raise HTTPException(status_code=422, detail="Unsupported marketing objective.")
    if request.channel not in {"email","in_app","push","social","search","affiliate","content","cross_channel"}:
        raise HTTPException(status_code=422, detail="Unsupported marketing channel.")
    if request.audience_segment not in {"all_opted_in","free_users","active_subscribers","expired_subscribers","referral_participants"}:
        raise HTTPException(status_code=422, detail="Unsupported audience segment.")
    if request.currency not in {"KES","USD","ETB"}:
        raise HTTPException(status_code=422, detail="Unsupported campaign currency.")
    if request.budget_minor is not None and request.budget_minor < 0:
        raise HTTPException(status_code=422, detail="Campaign budget cannot be negative.")
    if request.starts_at and request.ends_at and request.ends_at <= request.starts_at:
        raise HTTPException(status_code=422, detail="Campaign end must be after its start.")
    if request.landing_url:
        _validate_campaign_url(request.landing_url, "landing_url")
    if request.message and len(request.message) > 5000:
        raise HTTPException(status_code=422, detail="Campaign message cannot exceed 5,000 characters.")
    row = conn.execute(
        """INSERT INTO kfi_marketing_campaigns
           (name,objective,channel,audience_segment,message,landing_url,budget_minor,currency,
            starts_at,ends_at,created_by)
           VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING *""",
        (name,request.objective,request.channel,request.audience_segment,request.message,
         request.landing_url,request.budget_minor,request.currency,request.starts_at,
         request.ends_at,admin.id),
    ).fetchone()
    _admin_audit(conn,admin,"marketing.campaign_created","marketing_campaign",str(row["id"]),
                 {"objective":request.objective,"channel":request.channel,"audience":request.audience_segment})
    conn.commit()
    return dict(row)


@app.patch("/v1/admin/marketing/campaigns/{campaign_id}")
def admin_update_marketing_campaign(
    campaign_id: uuid.UUID, request: AdminMarketingCampaignUpdate,
    admin: UserContext = Depends(require_admin_roles("content_admin", "operations_admin")),
    conn=Depends(db_connection),
):
    changes = request.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(status_code=422, detail="Provide campaign fields to update.")
    if changes.get("status") == "active":
        raise HTTPException(status_code=409, detail="Use the explicit publish action to queue consent-checked campaign delivery.")
    if changes.get("status") not in {None,"draft","scheduled","paused","completed","cancelled"}:
        raise HTTPException(status_code=422, detail="Unsupported campaign status.")
    if changes.get("message") is not None and len(changes["message"]) > 5000:
        raise HTTPException(status_code=422, detail="Campaign message cannot exceed 5,000 characters.")
    if "landing_url" in changes:
        _validate_campaign_url(changes["landing_url"], "landing_url")
    fields = list(changes)
    assignments = [f"{field}=%({field})s" for field in fields]
    changes["campaign_id"] = campaign_id
    row = conn.execute(
        f"UPDATE kfi_marketing_campaigns SET {', '.join(assignments)},updated_at=NOW() "
        "WHERE id=%(campaign_id)s RETURNING id,name,status,updated_at", changes
    ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Marketing campaign not found.")
    _admin_audit(conn,admin,"marketing.campaign_updated","marketing_campaign",str(campaign_id),
                 {key: value for key, value in changes.items() if key != "campaign_id"})
    conn.commit()
    return dict(row)


@app.post("/v1/admin/marketing/campaigns/{campaign_id}/publish")
def admin_publish_marketing_campaign(
    campaign_id: uuid.UUID,
    admin: UserContext = Depends(require_admin_roles("operations_admin")),
    conn=Depends(db_connection),
):
    campaign = conn.execute(
        "SELECT * FROM kfi_marketing_campaigns WHERE id=%s FOR UPDATE", (campaign_id,)
    ).fetchone()
    if not campaign:
        raise HTTPException(status_code=404, detail="Marketing campaign not found.")
    if campaign["status"] not in {"draft", "scheduled", "paused"}:
        raise HTTPException(status_code=409, detail="Only draft, scheduled or paused campaigns can be published.")
    if campaign["channel"] != "email":
        raise HTTPException(status_code=422, detail="Email is the only enabled delivery channel at this stage.")
    if not (campaign["message"] or "").strip():
        raise HTTPException(status_code=422, detail="Add campaign message content before publishing.")
    now = datetime.now(timezone.utc)
    if campaign["starts_at"] and campaign["starts_at"] > now:
        raise HTTPException(status_code=409, detail="This campaign is scheduled for the future; scheduled delivery is not enabled yet.")
    if campaign["ends_at"] and campaign["ends_at"] <= now:
        raise HTTPException(status_code=409, detail="Campaign end date has passed.")

    segment_filters = {
        "all_opted_in": "TRUE",
        "free_users": """NOT EXISTS (SELECT 1 FROM kfi_subscriptions s WHERE s.user_id=p.user_id
            AND s.status='active' AND (s.current_period_end IS NULL OR s.current_period_end>NOW()))""",
        "active_subscribers": """EXISTS (SELECT 1 FROM kfi_subscriptions s WHERE s.user_id=p.user_id
            AND s.status='active' AND (s.current_period_end IS NULL OR s.current_period_end>NOW()))""",
        "expired_subscribers": """EXISTS (SELECT 1 FROM kfi_subscriptions s WHERE s.user_id=p.user_id
            AND (s.status IN ('cancelled','inactive') OR
                 (s.status='active' AND s.current_period_end IS NOT NULL AND s.current_period_end<=NOW())))""",
        "referral_participants": """EXISTS (SELECT 1 FROM kfi_referral_redemptions r
            WHERE r.referred_user_id=p.user_id OR r.referral_code_id IN
              (SELECT rc.id FROM kfi_referral_codes rc WHERE rc.owner_user_id=p.user_id))""",
    }
    segment = campaign["audience_segment"]
    if segment not in segment_filters:
        raise HTTPException(status_code=422, detail="This audience segment is not supported for email delivery yet.")
    conn.execute(
        """UPDATE kfi_marketing_campaigns SET status='active',
             starts_at=COALESCE(starts_at,NOW()),updated_at=NOW() WHERE id=%s""", (campaign_id,)
    )
    recipients = conn.execute(
        f"""SELECT p.user_id FROM kfi_marketing_preferences p
            WHERE p.email_marketing_opt_in=TRUE AND ({segment_filters[segment]})""",
    ).fetchall()
    queued = 0
    for recipient in recipients:
        user_id = str(recipient["user_id"])
        event_key = f"marketing:{campaign_id}:{user_id}"
        existing = conn.execute(
            "SELECT id FROM kfi_email_outbox WHERE event_key=%s", (event_key,)
        ).fetchone()
        if existing:
            continue
        token = secrets.token_urlsafe(32)
        token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
        conn.execute(
            """INSERT INTO kfi_marketing_unsubscribe_tokens(token_hash,user_id,campaign_id)
               VALUES (%s,%s,%s)""", (token_hash,user_id,campaign_id)
        )
        unsubscribe_url = settings.web_base_url.rstrip("/") + "/unsubscribe?token=" + token
        payload = json.dumps({
            "message": campaign["message"],
            "action_url": campaign["landing_url"] or settings.web_base_url.rstrip("/") + "/account",
            "unsubscribe_url": unsubscribe_url,
        })
        conn.execute(
            """INSERT INTO kfi_email_outbox
               (user_id,template_key,subject,payload,event_key,marketing_campaign_id)
               VALUES (%s,'marketing_campaign',%s,%s::jsonb,%s,%s)
               ON CONFLICT(event_key) DO NOTHING""",
            (user_id,campaign["name"],payload,event_key,campaign_id),
        )
        queued += 1
    _admin_audit(conn,admin,"marketing.campaign_published","marketing_campaign",str(campaign_id),
                 {"queued_recipients":queued,"channel":"email","audience":segment})
    conn.commit()
    return {"campaign_id":str(campaign_id),"queued_recipients":queued,
            "status":"active","delivery":"queued",
            "note":"Only users with recorded email marketing opt-in were queued. Consent is checked again immediately before sending."}


@app.post("/v1/marketing/unsubscribe")
def unsubscribe_marketing_email(
    request: MarketingUnsubscribeRequest, conn=Depends(db_connection),
):
    token = request.token.strip()
    if len(token) < 32 or len(token) > 200:
        raise HTTPException(status_code=422, detail="Invalid unsubscribe token.")
    token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
    row = conn.execute(
        """UPDATE kfi_marketing_unsubscribe_tokens SET used_at=NOW()
           WHERE token_hash=%s AND used_at IS NULL AND expires_at>NOW()
           RETURNING user_id,campaign_id""", (token_hash,)
    ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="This unsubscribe link is invalid, expired or already used.")
    conn.execute(
        """INSERT INTO kfi_marketing_preferences
           (user_id,email_marketing_opt_in,consent_source,consent_recorded_at,updated_at)
           VALUES (%s,FALSE,'email_unsubscribe',NOW(),NOW())
           ON CONFLICT(user_id) DO UPDATE SET
             email_marketing_opt_in=FALSE,consent_source='email_unsubscribe',
             consent_recorded_at=NOW(),updated_at=NOW()""", (row["user_id"],)
    )
    conn.execute(
        """INSERT INTO kfi_marketing_consent_events(user_id,channel,opted_in,source)
           VALUES (%s,'email',FALSE,'email_unsubscribe')""", (row["user_id"],)
    )
    if row["campaign_id"]:
        conn.execute(
            """INSERT INTO kfi_marketing_events
               (campaign_id,event_type,event_key,user_id,channel,metadata)
               VALUES (%s,'unsubscribe',%s,%s,'email','{}'::jsonb)
               ON CONFLICT(event_key) DO NOTHING""",
            (row["campaign_id"],"unsubscribe:"+token_hash,row["user_id"])
        )
    conn.commit()
    return {"unsubscribed":True,"message":"You have been unsubscribed from KFI marketing emails."}


@app.get("/v1/admin/summary")
def admin_summary(admin: UserContext = Depends(require_admin), conn=Depends(db_connection)):
    counts = conn.execute(
        """SELECT
             (SELECT COUNT(*) FROM kfi_subscriptions WHERE status = 'active'
                AND (current_period_end IS NULL OR current_period_end > NOW())) AS active_subscriptions,
             (SELECT COUNT(*) FROM kfi_subscriptions) AS subscription_records,
             (SELECT COUNT(*) FROM kfi_payment_orders WHERE status = 'paid') AS paid_orders,
             (SELECT COALESCE(SUM(amount_minor), 0) FROM kfi_payment_orders
                WHERE status = 'paid' AND currency = 'KES'
                  AND paid_at >= date_trunc('month', NOW())) AS paid_revenue_month_minor,
             (SELECT COUNT(*) FROM kfi_payment_orders WHERE status = 'pending') AS pending_payments,
             (SELECT COUNT(*) FROM kfi_ad_campaigns WHERE status = 'active'
                AND (starts_at IS NULL OR starts_at <= NOW())
                AND (ends_at IS NULL OR ends_at > NOW())) AS active_campaigns,
             (SELECT COUNT(*) FROM kfi_service_catalog WHERE status = 'active') AS active_services,
             (SELECT COUNT(*) FROM kfi_fixtures) AS catalogue_fixtures"""
    ).fetchone()
    return {"role": admin.plan, "metrics": dict(counts), "currency": "KES"}


@app.get("/v1/admin/football-integrity")
def admin_football_integrity(
    admin: UserContext = Depends(require_admin_roles("operations_admin")),
    conn=Depends(db_connection),
):
    """Expose fixture/prediction ledger integrity checks without changing forecast records."""
    row = conn.execute(
        """WITH fixture_rows AS (
             SELECT payload->>'fixture_id' AS fixture_id,
                    UPPER(COALESCE(payload->>'status','')) AS status,
                    COALESCE(payload->>'date', payload->>'fixture_date', '') AS fixture_date
             FROM kfi_fixtures
           ), prediction_rows AS (
             SELECT payload->>'fixture_id' AS fixture_id,
                    payload->>'model_version' AS model_version,
                    payload->>'actual_1x2' AS actual_1x2,
                    payload->>'generated_at_utc' AS generated_at
             FROM kfi_prediction_ledger
           )
           SELECT
             (SELECT COUNT(*) FROM fixture_rows
                WHERE status IN ('NS','TBD','SCHEDULED','TIMED')
                  AND fixture_date >= CURRENT_DATE::text) AS upcoming_fixtures,
             (SELECT COUNT(*) FROM fixture_rows f
                WHERE f.status IN ('NS','TBD','SCHEDULED','TIMED')
                  AND f.fixture_date >= CURRENT_DATE::text
                  AND NOT EXISTS (SELECT 1 FROM prediction_rows p
                                  WHERE p.fixture_id=f.fixture_id)) AS upcoming_without_prediction,
             (SELECT COUNT(*) FROM fixture_rows f
                WHERE f.status IN ('FT','AET','PEN')
                  AND EXISTS (SELECT 1 FROM prediction_rows p
                              WHERE p.fixture_id=f.fixture_id
                                AND NULLIF(p.actual_1x2,'') IS NULL)) AS completed_not_settled,
             (SELECT COUNT(*) FROM prediction_rows p
                WHERE NOT EXISTS (SELECT 1 FROM fixture_rows f
                                  WHERE f.fixture_id=p.fixture_id)) AS orphan_predictions,
             (SELECT COUNT(*) FROM (
                SELECT fixture_id, model_version FROM prediction_rows
                GROUP BY fixture_id, model_version HAVING COUNT(*) > 1
              ) duplicates) AS duplicate_prediction_fixtures,
             (SELECT MAX(NULLIF(generated_at,'')::timestamptz) FROM prediction_rows) AS latest_prediction_at"""
    ).fetchone()
    checks = {
        "upcoming_fixtures": int(row["upcoming_fixtures"] or 0),
        "upcoming_without_prediction": int(row["upcoming_without_prediction"] or 0),
        "completed_not_settled": int(row["completed_not_settled"] or 0),
        "orphan_predictions": int(row["orphan_predictions"] or 0),
        "duplicate_prediction_fixtures": int(row["duplicate_prediction_fixtures"] or 0),
        "latest_prediction_at": row["latest_prediction_at"].isoformat()
            if row["latest_prediction_at"] else None,
    }
    checks["status"] = "attention_required" if any(
        checks[key] for key in (
            "upcoming_without_prediction", "completed_not_settled",
            "orphan_predictions", "duplicate_prediction_fixtures"
        )
    ) else "ok"
    checks["note"] = (
        "Counts are ledger diagnostics. Missing predictions may be expected where "
        "history or provider data is insufficient; review before treating them as failures."
    )
    return checks




@app.get("/v1/matches/{fixture_id}/intelligence")
def public_match_intelligence(fixture_id: str, conn=Depends(db_connection)):
    """Return stored, source-linked AI context for the named fixture.

    This endpoint never calls an LLM at request time. It exposes only events
    already extracted from explicitly allowlisted feeds, and only when the
    extracted team matches one of the fixture participants.
    """
    from urllib.parse import urlparse

    fixture_row = conn.execute(
        """SELECT payload FROM kfi_fixtures
           WHERE payload->>'fixture_id'=%s
           ORDER BY updated_at DESC LIMIT 1""",
        (fixture_id,),
    ).fetchone()
    if not fixture_row:
        raise HTTPException(status_code=404, detail="Fixture not found.")
    fixture = fixture_row["payload"]
    team_names = {
        str(fixture.get("home_team") or "").strip().casefold(),
        str(fixture.get("away_team") or "").strip().casefold(),
    } - {""}
    table = conn.execute(
        "SELECT to_regclass('public.kfi_ai_events') IS NOT NULL AS available"
    ).fetchone()
    if not table or not table["available"]:
        return {
            "fixture_id": fixture_id, "status": "not_configured",
            "items": [], "count": 0,
            "note": "No persisted source-linked AI event store is available.",
        }
    rows = conn.execute(
        """SELECT payload FROM kfi_ai_events
           ORDER BY updated_at DESC LIMIT 300"""
    ).fetchall()
    items = []
    for row in rows:
        event = row["payload"] or {}
        if event.get("entity_resolution_status") not in {None, "exact_name_match"}:
            continue
        team = str(event.get("team") or "").strip()
        if not team or team.casefold() not in team_names:
            continue
        source_url = str(event.get("source_url") or "").strip()
        parsed = urlsplit(source_url)
        try:
            safe_port = parsed.port in (None, 443)
        except ValueError:
            safe_port = False
        if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password or not safe_port:
            source_url = None
        evidence = str(event.get("evidence") or "").strip()
        if not evidence:
            continue
        items.append({
            "event_type": event.get("event_type"),
            "team": team,
            "person": event.get("person"),
            "effective_date": event.get("effective_date"),
            "evidence": evidence[:600],
            "source_url": source_url,
            "confidence": event.get("confidence"),
            "published_at_source": event.get("published_at_source"),
            "published_at_utc": event.get("published_at_utc"),
            "retrieved_at_utc": event.get("retrieved_at_utc"),
            "extracted_at_utc": event.get("extracted_at_utc"),
            "evidence_key": event.get("evidence_key"),
            "status": "source_linked_extracted_context",
        })
        if len(items) >= 10:
            break
    return {
        "fixture_id": fixture_id,
        "status": "available" if items else "no_matching_evidence",
        "items": items, "count": len(items),
        "note": "Extracted context is not an independently verified injury or team-news report and is not used to generate the statistical forecast.",
    }


@app.get("/v1/admin/ai-intelligence")
def admin_ai_intelligence(
    admin: UserContext = Depends(require_admin_roles("operations_admin")),
    conn=Depends(db_connection),
):
    """Read-only AI configuration, source registry and persisted research diagnostics."""
    from kfi.ai_intelligence import GPT_PROMPT_VERSION, source_registry
    sources = source_registry()
    table_names = ("kfi_ai_news_evidence", "kfi_ai_events", "kfi_ml_experiment_runs")
    table_state = {}
    for table in table_names:
        exists = conn.execute("SELECT to_regclass(%s) IS NOT NULL AS available", (f"public.{table}",)).fetchone()
        table_state[table] = bool(exists["available"])
    counts = {}
    for table, key in (
        ("kfi_ai_news_evidence", "news_evidence_records"),
        ("kfi_ai_events", "news_event_records"),
        ("kfi_ml_experiment_runs", "model_experiment_runs"),
    ):
        counts[key] = int(conn.execute(
            f"SELECT COUNT(*) AS total FROM {table}"
        ).fetchone()["total"]) if table_state[table] else 0
    latest_model_run = None
    if table_state["kfi_ml_experiment_runs"]:
        row = conn.execute(
            "SELECT payload FROM kfi_ml_experiment_runs ORDER BY updated_at DESC LIMIT 1"
        ).fetchone()
        latest_model_run = row["payload"] if row else None

    news_observability = {
        "extraction_succeeded": 0, "extraction_failed": 0,
        "input_tokens": 0, "output_tokens": 0, "total_tokens": 0,
        "average_latency_ms": None, "events_total": 0,
        "events_with_source_evidence": 0, "source_link_coverage_pct": None,
        "exact_entity_matches": 0, "ambiguous_entities": 0, "entities_needing_review": 0,
    }
    if table_state["kfi_ai_news_evidence"]:
        usage_row = conn.execute(
            """SELECT
                 COUNT(*) FILTER (WHERE payload->>'extraction_status' = 'ok') AS extraction_succeeded,
                 COUNT(*) FILTER (WHERE payload->>'extraction_status' IN ('unavailable','invalid_response')) AS extraction_failed,
                 COALESCE(SUM(CASE WHEN jsonb_typeof(payload->'extraction_usage'->'input_tokens') = 'number'
                                   THEN (payload->'extraction_usage'->>'input_tokens')::BIGINT ELSE 0 END),0) AS input_tokens,
                 COALESCE(SUM(CASE WHEN jsonb_typeof(payload->'extraction_usage'->'output_tokens') = 'number'
                                   THEN (payload->'extraction_usage'->>'output_tokens')::BIGINT ELSE 0 END),0) AS output_tokens,
                 COALESCE(SUM(CASE WHEN jsonb_typeof(payload->'extraction_usage'->'total_tokens') = 'number'
                                   THEN (payload->'extraction_usage'->>'total_tokens')::BIGINT ELSE 0 END),0) AS total_tokens,
                 AVG(CASE WHEN jsonb_typeof(payload->'extraction_latency_ms') = 'number'
                          THEN (payload->>'extraction_latency_ms')::NUMERIC ELSE NULL END) AS average_latency_ms
               FROM kfi_ai_news_evidence"""
        ).fetchone()
        news_observability.update(dict(usage_row or {}))
    if table_state["kfi_ai_events"]:
        event_row = conn.execute(
            """SELECT COUNT(*) AS events_total,
                      COUNT(*) FILTER (WHERE payload->>'source_url' LIKE 'https://%'
                                         AND NULLIF(payload->>'evidence_key','') IS NOT NULL) AS events_with_source_evidence,
                      COUNT(*) FILTER (WHERE payload->>'entity_resolution_status' = 'exact_name_match') AS exact_entity_matches,
                      COUNT(*) FILTER (WHERE payload->>'entity_resolution_status' = 'ambiguous') AS ambiguous_entities,
                      COUNT(*) FILTER (WHERE payload->>'entity_resolution_status' = 'needs_review') AS entities_needing_review
               FROM kfi_ai_events"""
        ).fetchone()
        news_observability.update(dict(event_row or {}))
        total_events = int(news_observability.get("events_total") or 0)
        linked_events = int(news_observability.get("events_with_source_evidence") or 0)
        news_observability["source_link_coverage_pct"] = (
            round(100 * linked_events / total_events, 1) if total_events else None
        )
    try:
        max_extractions_per_run = int(os.getenv("KFI_GPT_MAX_EXTRACTIONS_PER_RUN", "10"))
    except (TypeError, ValueError):
        max_extractions_per_run = 10
    max_extractions_per_run = min(20, max(1, max_extractions_per_run))
    return {
        "status": "configured" if any(item["enabled"] for item in sources) else "not_configured",
        "openai": {
            "configured": bool(os.getenv("OPENAI_API_KEY", "").strip()),
            "model": os.getenv("KFI_OPENAI_MODEL", "gpt-4.1-mini"),
            "prompt_version": GPT_PROMPT_VERSION,
            "role": "evidence-bounded enrichment; never the statistical prediction engine",
        },
        "experimental_models": [
            {"key": "hist_gradient_1x2", "status": "research_only",
             "promotion_eligible": False, "features": 10, "validation": "chronological holdout"},
            {"key": "hist_gradient_markets", "markets": ["1X2", "Over 2.5", "BTTS Yes"],
             "status": "research_only", "promotion_eligible": False,
             "validation": "shared chronological 80/20 holdout"},
        ],
        "sources": sources,
        "persistence": {"tables": table_state, **counts},
        "news_observability": news_observability,
        "latest_model_run": latest_model_run,
        "automation": {
            "news_enrichment_enabled": os.getenv("KFI_NEWS_ENRICHMENT_ENABLED", "").strip().lower() in {"1", "true", "yes"},
            "ml_research_enabled": os.getenv("KFI_ML_RESEARCH_ENABLED", "").strip().lower() in {"1", "true", "yes"},
            "feed_urls_configured": bool(os.getenv("KFI_NEWS_FEED_URLS", "").strip()),
            "allowed_hosts_configured": bool(os.getenv("KFI_NEWS_ALLOWED_HOSTS", "").strip()),
            "max_extractions_per_run": max_extractions_per_run,
        },
        "production_fallback": "kfi-poisson-elo-dc-v2-venue",
        "note": "Read-only diagnostics. AI jobs run only when explicitly enabled in server-side settings. No model is promoted automatically.",
    }

def _normalise_ai_team_alias(value: str) -> str:
    normalized = unicodedata.normalize("NFKC", str(value or "")).casefold()
    return " ".join("".join(char if char.isalnum() else " " for char in normalized).split())


@app.get("/v1/admin/ai-intelligence/entities")
def admin_ai_entity_review(
    limit: int = Query(default=50, ge=1, le=200),
    admin: UserContext = Depends(require_admin_roles("operations_admin")),
    conn=Depends(db_connection),
):
    """Read-only queue of AI-extracted team names that require human identity review."""
    exists = conn.execute(
        "SELECT to_regclass(%s) IS NOT NULL AS available", ("public.kfi_ai_events",)
    ).fetchone()
    if not exists or not exists["available"]:
        return {"configured": False, "count": 0, "items": []}
    rows = conn.execute(
        """SELECT payload FROM kfi_ai_events
           WHERE payload->>'entity_resolution_status' IN ('ambiguous','needs_review')
           ORDER BY created_at DESC LIMIT %s""",
        (limit,),
    ).fetchall()
    items = []
    for row in rows:
        event = row["payload"] or {}
        source_url = event.get("source_url")
        parsed = urlsplit(str(source_url or ""))
        try:
            safe_port = parsed.port in (None, 443)
        except ValueError:
            safe_port = False
        if (parsed.scheme != "https" or not parsed.hostname or parsed.username
                or parsed.password or not safe_port):
            source_url = None
        items.append({
            "event_type": event.get("event_type"),
            "team": event.get("team"),
            "person": event.get("person"),
            "entity_resolution_status": event.get("entity_resolution_status"),
            "evidence": event.get("evidence"),
            "source_url": source_url,
            "evidence_key": event.get("evidence_key"),
            "published_at_utc": event.get("published_at_utc"),
            "retrieved_at_utc": event.get("retrieved_at_utc"),
            "extracted_at_utc": event.get("extracted_at_utc"),
        })
    canonical_rows = conn.execute(
        """SELECT DISTINCT team_name, identity_key FROM (
             SELECT payload->>'home_team' AS team_name,
                    NULLIF(payload->>'home_identity_key','') AS identity_key
             FROM kfi_fixtures
             UNION ALL
             SELECT payload->>'away_team' AS team_name,
                    NULLIF(payload->>'away_identity_key','') AS identity_key
             FROM kfi_fixtures
           ) teams
           WHERE NULLIF(team_name,'') IS NOT NULL AND identity_key IS NOT NULL
           ORDER BY team_name LIMIT 1000"""
    ).fetchall()
    canonical_teams = [
        {"team_name": row["team_name"], "team_identity_key": row["identity_key"]}
        for row in canonical_rows
    ]
    return {"configured": True, "count": len(items), "items": items,
            "canonical_teams": canonical_teams}


@app.post("/v1/admin/ai-intelligence/team-aliases", status_code=201)
def admin_create_ai_team_alias(
    request: AITeamAliasCreate,
    admin: UserContext = Depends(require_admin_roles("operations_admin")),
    conn=Depends(db_connection),
):
    """Create an audited alias mapping and resolve existing matching evidence rows."""
    alias_name = request.alias_name.strip()
    identity_key = request.team_identity_key.strip()
    alias_key = _normalise_ai_team_alias(alias_name)
    if not alias_key or len(alias_name) > 120 or not identity_key or len(identity_key) > 160:
        raise HTTPException(status_code=422, detail="Alias and canonical identity key are required and must be within their length limits.")
    registry = conn.execute(
        "SELECT to_regclass(%s) IS NOT NULL AS available", ("public.kfi_ai_team_aliases",)
    ).fetchone()
    if not registry or not registry["available"]:
        raise HTTPException(status_code=503, detail="Apply database migration 025 before creating AI team aliases.")

    canonical_rows = conn.execute(
        """SELECT DISTINCT team_name FROM (
             SELECT payload->>'home_team' AS team_name,
                    NULLIF(payload->>'home_identity_key','') AS identity_key
             FROM kfi_fixtures
             UNION ALL
             SELECT payload->>'away_team' AS team_name,
                    NULLIF(payload->>'away_identity_key','') AS identity_key
             FROM kfi_fixtures
           ) teams
           WHERE identity_key=%s AND NULLIF(team_name,'') IS NOT NULL""",
        (identity_key,),
    ).fetchall()
    canonical_names = sorted({str(row["team_name"]).strip() for row in canonical_rows if row["team_name"]})
    if not canonical_names:
        raise HTTPException(status_code=404, detail="Canonical team identity was not found in the fixture catalogue.")
    if len(canonical_names) != 1:
        raise HTTPException(status_code=409, detail="Canonical identity maps to multiple team names; resolve the fixture identity conflict first.")
    canonical_name = canonical_names[0]
    canonical_key = _normalise_ai_team_alias(canonical_name)
    if alias_key == canonical_key:
        raise HTTPException(status_code=422, detail="Alias already matches the canonical team name.")

    all_team_rows = conn.execute(
        """SELECT DISTINCT team_name, identity_key FROM (
             SELECT payload->>'home_team' AS team_name,
                    NULLIF(payload->>'home_identity_key','') AS identity_key
             FROM kfi_fixtures
             UNION ALL
             SELECT payload->>'away_team' AS team_name,
                    NULLIF(payload->>'away_identity_key','') AS identity_key
             FROM kfi_fixtures
           ) teams
           WHERE NULLIF(team_name,'') IS NOT NULL AND identity_key IS NOT NULL"""
    ).fetchall()
    conflicts = [
        row for row in all_team_rows
        if _normalise_ai_team_alias(str(row["team_name"])) == alias_key
        and str(row["identity_key"]) != identity_key
    ]
    if conflicts:
        raise HTTPException(status_code=409, detail="This alias is already a canonical name for another team.")

    existing = conn.execute(
        "SELECT team_identity_key FROM kfi_ai_team_aliases WHERE alias_key=%s FOR UPDATE",
        (alias_key,),
    ).fetchone()
    if existing:
        if existing["team_identity_key"] == identity_key:
            return {"alias_key": alias_key, "canonical_team_name": canonical_name,
                    "team_identity_key": identity_key, "events_resolved": 0, "idempotent": True}
        raise HTTPException(status_code=409, detail="This alias is already mapped to a different canonical team.")

    conn.execute(
        """INSERT INTO kfi_ai_team_aliases
           (alias_key,alias_name,canonical_team_name,team_identity_key,created_by)
           VALUES (%s,%s,%s,%s,%s)""",
        (alias_key, alias_name, canonical_name, identity_key, admin.id),
    )
    event_table = conn.execute(
        "SELECT to_regclass(%s) IS NOT NULL AS available", ("public.kfi_ai_events",)
    ).fetchone()
    resolved = []
    if event_table and event_table["available"]:
        unresolved_rows = conn.execute(
            """SELECT record_key, payload FROM kfi_ai_events
               WHERE payload->>'entity_resolution_status' IN ('ambiguous','needs_review')"""
        ).fetchall()
        for event_row in unresolved_rows:
            event_payload = event_row["payload"] or {}
            if _normalise_ai_team_alias(str(event_payload.get("team") or "")) != alias_key:
                continue
            updated = conn.execute(
                """UPDATE kfi_ai_events
                   SET payload = jsonb_set(
                       jsonb_set(
                         jsonb_set(
                           jsonb_set(payload, '{team}', to_jsonb(%s::text), true),
                           '{canonical_team_name}', to_jsonb(%s::text), true),
                         '{canonical_team_identity_key}', to_jsonb(%s::text), true),
                       '{entity_resolution_status}', to_jsonb('exact_name_match'::text), true),
                       updated_at=NOW()
                   WHERE record_key=%s RETURNING record_key""",
                (canonical_name, canonical_name, identity_key, event_row["record_key"]),
            ).fetchone()
            if updated:
                resolved.append(updated)
    _admin_audit(
        conn, admin, "ai.team_alias_created", "ai_team_alias", alias_key,
        {"canonical_team_name": canonical_name, "team_identity_key": identity_key,
         "events_resolved": len(resolved)},
    )
    conn.commit()
    return {"alias_key": alias_key, "canonical_team_name": canonical_name,
            "team_identity_key": identity_key, "events_resolved": len(resolved),
            "idempotent": False}


@app.get("/v1/admin/identity-review")
def admin_identity_review(
    admin: UserContext = Depends(require_admin_roles("operations_admin")),
    conn=Depends(db_connection),
):
    """Read-only review queue for fixture identity, duplicate and provider conflicts.

    Candidate groups are exact normalized date/competition/home/away matches.
    No fixture rows are merged, deleted or rewritten by this endpoint.
    """
    row = conn.execute(
        """WITH fixture_rows AS (
             SELECT payload,
                    COALESCE(payload->>'date', payload->>'fixture_date', '') AS fixture_date,
                    COALESCE(payload->>'home_team', '') AS home_team,
                    COALESCE(payload->>'away_team', '') AS away_team,
                    COALESCE(payload->>'league', payload->>'competition', '') AS competition,
                    COALESCE(payload->>'country', '') AS country,
                    UPPER(COALESCE(payload->>'status', '')) AS status,
                    payload->>'home_goals' AS home_goals,
                    payload->>'away_goals' AS away_goals,
                    COALESCE(payload->>'data_sources', payload->>'data_source', 'unknown') AS sources,
                    COALESCE(NULLIF(payload->>'competition_identity_key',''),
                             lower(regexp_replace(COALESCE(payload->>'league', payload->>'competition',''), '[^a-zA-Z0-9]+', ' ', 'g'))) AS competition_key,
                    COALESCE(NULLIF(payload->>'home_identity_key',''),
                             lower(regexp_replace(COALESCE(payload->>'home_team',''), '[^a-zA-Z0-9]+', ' ', 'g'))) AS home_key,
                    COALESCE(NULLIF(payload->>'away_identity_key',''),
                             lower(regexp_replace(COALESCE(payload->>'away_team',''), '[^a-zA-Z0-9]+', ' ', 'g'))) AS away_key
             FROM kfi_fixtures
           ), keyed AS (
             SELECT *, concat_ws('|', left(fixture_date,10), competition_key, home_key, away_key) AS identity_key
             FROM fixture_rows
             WHERE left(fixture_date,10) <> '' AND competition_key <> '' AND home_key <> '' AND away_key <> ''
           ), duplicate_groups AS (
             SELECT identity_key, MIN(fixture_date) AS fixture_date,
                    MIN(competition) AS competition, MIN(country) AS country,
                    MIN(home_team) AS home_team, MIN(away_team) AS away_team,
                    COUNT(*) AS record_count,
                    array_agg(DISTINCT sources) AS providers,
                    array_agg(DISTINCT payload->>'fixture_id') AS fixture_ids
             FROM keyed GROUP BY identity_key HAVING COUNT(*) > 1
           ), conflict_groups AS (
             SELECT identity_key,
                    COUNT(DISTINCT concat_ws('|', status, COALESCE(home_goals,''), COALESCE(away_goals,''))) AS variants,
                    array_agg(DISTINCT concat_ws(' ', status,
                      COALESCE(home_goals,'?') || '-' || COALESCE(away_goals,'?'))) AS observed_results
             FROM keyed GROUP BY identity_key
             HAVING COUNT(DISTINCT concat_ws('|', status, COALESCE(home_goals,''), COALESCE(away_goals,''))) > 1
           ), unresolved AS (
             SELECT payload FROM fixture_rows
             WHERE home_team = '' OR away_team = '' OR competition = ''
                OR (COALESCE(payload->>'home_id','') = '' AND COALESCE(payload->>'home_identity_key','') = '')
                OR (COALESCE(payload->>'away_id','') = '' AND COALESCE(payload->>'away_identity_key','') = '')
                OR (COALESCE(payload->>'league_id','') = '' AND COALESCE(payload->>'competition_identity_key','') = '')
           )
           SELECT
             (SELECT COUNT(*) FROM duplicate_groups) AS duplicate_group_count,
             (SELECT COUNT(*) FROM conflict_groups) AS provider_conflict_count,
             (SELECT COUNT(*) FROM unresolved) AS unresolved_record_count,
             (SELECT COUNT(*) FROM fixture_rows
                WHERE payload->>'reconciliation_status' = 'score_conflict') AS score_conflict_record_count,
             COALESCE((SELECT jsonb_agg(jsonb_build_object(
                         'fixture_id', payload->>'fixture_id',
                         'date', fixture_date,
                         'competition', competition,
                         'country', country,
                         'home_team', home_team,
                         'away_team', away_team,
                         'conflicts', payload->'reconciliation_conflicts',
                         'evidence', (SELECT jsonb_agg(jsonb_build_object(
                           'provider', e->>'provider',
                           'source_id', e->>'source_id',
                           'source_payload_hash', e->>'source_payload_hash',
                           'status', e->>'status',
                           'home_goals', e->'home_goals',
                           'away_goals', e->'away_goals',
                           'kickoff_precision', e->>'kickoff_precision'))
                           FROM jsonb_array_elements(
                             CASE WHEN jsonb_typeof(payload->'_kfi_reconciliation_evidence') = 'array'
                                  THEN payload->'_kfi_reconciliation_evidence' ELSE '[]'::jsonb END
                           ) AS e)
                       ) ORDER BY fixture_date DESC)
                       FROM (SELECT * FROM fixture_rows
                             WHERE payload->>'reconciliation_status' = 'score_conflict'
                             ORDER BY fixture_date DESC LIMIT 40) c), '[]'::jsonb) AS score_conflict_samples,
             (SELECT COUNT(*) FROM fixture_rows
                WHERE home_team = '' OR away_team = '') AS unresolved_team_count,
             (SELECT COUNT(*) FROM fixture_rows
                WHERE competition = '') AS unresolved_competition_count,
             COALESCE((SELECT jsonb_agg(to_jsonb(d) ORDER BY d.record_count DESC)
                       FROM (SELECT * FROM duplicate_groups ORDER BY record_count DESC LIMIT 40) d), '[]'::jsonb) AS duplicate_groups,
             COALESCE((SELECT jsonb_agg(to_jsonb(c))
                       FROM (SELECT * FROM conflict_groups LIMIT 40) c), '[]'::jsonb) AS provider_conflicts,
             COALESCE((SELECT jsonb_agg(jsonb_build_object(
                         'fixture_id', payload->>'fixture_id',
                         'date', COALESCE(payload->>'date', payload->>'fixture_date'),
                         'home_team', payload->>'home_team',
                         'away_team', payload->>'away_team',
                         'competition', COALESCE(payload->>'league', payload->>'competition'),
                         'country', payload->>'country',
                         'reason', 'Missing team or competition identity fields'))
                       FROM (SELECT payload FROM unresolved LIMIT 40) u), '[]'::jsonb) AS unresolved_samples"""
    ).fetchone()
    counts = {
        "duplicate_group_count": int(row["duplicate_group_count"] or 0),
        "provider_conflict_count": int(row["provider_conflict_count"] or 0),
        "unresolved_record_count": int(row["unresolved_record_count"] or 0),
        "score_conflict_record_count": int(row.get("score_conflict_record_count") or 0),
        "unresolved_team_count": int(row["unresolved_team_count"] or 0),
        "unresolved_competition_count": int(row["unresolved_competition_count"] or 0),
    }
    counts["status"] = "attention_required" if any(counts.values()) else "ok"
    counts["duplicate_groups"] = row["duplicate_groups"] or []
    counts["provider_conflicts"] = row["provider_conflicts"] or []
    counts["unresolved_samples"] = row["unresolved_samples"] or []
    counts["score_conflict_samples"] = row.get("score_conflict_samples") or []
    counts["sample_limit"] = 40
    counts["note"] = (
        "Read-only diagnostics. Duplicate candidates use exact normalized date, competition and team names; "
        "provider conflicts require differing status or score values. Review provenance before any manual correction. "
        "No records are automatically merged or changed."
    )
    return counts


@app.get("/v1/admin/fixture-adjudications")
def list_fixture_adjudications(
    limit: int = Query(default=100, ge=1, le=300),
    admin: UserContext = Depends(require_admin_roles("operations_admin")),
    conn=Depends(db_connection),
):
    rows = conn.execute(
        """SELECT id, fixture_id, result_status, home_goals, away_goals,
                  rationale, evidence_snapshot, is_current, created_by, created_at,
                  withdrawn_at, withdrawn_reason
           FROM kfi_fixture_adjudications
           ORDER BY created_at DESC LIMIT %s""",
        (limit,),
    ).fetchall()
    return {"items": [dict(row) for row in rows], "limit": limit}


@app.post("/v1/admin/fixture-adjudications", status_code=201)
def create_fixture_adjudication(
    request: FixtureAdjudicationRequest,
    admin: UserContext = Depends(require_admin_roles("operations_admin")),
    conn=Depends(db_connection),
):
    fixture_id = request.fixture_id.strip()
    rationale = request.rationale.strip()
    if not fixture_id or len(fixture_id) > 180:
        raise HTTPException(status_code=422, detail="A fixture identifier of 1 to 180 characters is required.")
    if request.result_status not in {"FT", "AET", "PEN"}:
        raise HTTPException(status_code=422, detail="Result status must be FT, AET or PEN.")
    if not (0 <= request.home_goals <= 30 and 0 <= request.away_goals <= 30):
        raise HTTPException(status_code=422, detail="Goals must be integers between 0 and 30.")
    if not rationale or len(rationale) > 2000:
        raise HTTPException(status_code=422, detail="A documented rationale of 1 to 2,000 characters is required.")

    fixture = conn.execute(
        """SELECT payload FROM kfi_fixtures
           WHERE payload->>'fixture_id'=%s FOR UPDATE""",
        (fixture_id,),
    ).fetchone()
    if not fixture:
        raise HTTPException(status_code=404, detail="Fixture not found.")
    payload = fixture["payload"]
    if isinstance(payload, str):
        payload = json.loads(payload)
    if payload.get("reconciliation_status") != "score_conflict":
        raise HTTPException(status_code=409, detail="Only fixtures with a retained completed-score conflict can be adjudicated.")
    existing = conn.execute(
        """SELECT id FROM kfi_fixture_adjudications
           WHERE fixture_id=%s AND is_current=TRUE FOR UPDATE""",
        (fixture_id,),
    ).fetchone()
    if existing:
        raise HTTPException(status_code=409, detail="This fixture already has a current adjudication. Withdraw it with a documented reason before recording a replacement.")

    evidence = payload.get("_kfi_reconciliation_evidence") or []
    evidence_snapshot = [
        {key: item.get(key) for key in (
            "provider", "source_id", "source_payload_hash", "status",
            "home_goals", "away_goals", "kickoff_precision", "date"
        )}
        for item in evidence if isinstance(item, dict)
    ]
    row = conn.execute(
        """INSERT INTO kfi_fixture_adjudications
           (fixture_id, result_status, home_goals, away_goals, rationale,
            evidence_snapshot, created_by)
           VALUES (%s,%s,%s,%s,%s,%s::jsonb,%s)
           RETURNING id, fixture_id, result_status, home_goals, away_goals,
                     rationale, evidence_snapshot, is_current, created_by, created_at""",
        (fixture_id, request.result_status, request.home_goals, request.away_goals,
         rationale, json.dumps(evidence_snapshot, default=str), admin.id),
    ).fetchone()
    _admin_audit(conn, admin, "fixture.result_adjudicated", "fixture", fixture_id,
                 {"adjudication_id": str(row["id"]), "result_status": request.result_status,
                  "home_goals": request.home_goals, "away_goals": request.away_goals,
                  "rationale": rationale, "evidence_items": len(evidence_snapshot),
                  "source_fixture_modified": False})
    conn.commit()
    return dict(row)


@app.post("/v1/admin/fixture-adjudications/{adjudication_id}/withdraw")
def withdraw_fixture_adjudication(
    adjudication_id: uuid.UUID,
    request: FixtureAdjudicationWithdrawal,
    admin: UserContext = Depends(require_admin_roles("operations_admin")),
    conn=Depends(db_connection),
):
    rationale = request.rationale.strip()
    if not rationale or len(rationale) > 2000:
        raise HTTPException(status_code=422, detail="A withdrawal rationale of 1 to 2,000 characters is required.")
    row = conn.execute(
        """UPDATE kfi_fixture_adjudications
           SET is_current=FALSE, withdrawn_at=NOW(), withdrawn_reason=%s
           WHERE id=%s AND is_current=TRUE
           RETURNING id, fixture_id, result_status, home_goals, away_goals""",
        (rationale, adjudication_id),
    ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Current adjudication not found.")
    _admin_audit(conn, admin, "fixture.adjudication_withdrawn", "fixture",
                 str(row["fixture_id"]),
                 {"adjudication_id": str(row["id"]), "rationale": rationale})
    conn.commit()
    return {"withdrawn": True, **dict(row)}


@app.get("/v1/admin/capabilities")
def admin_capabilities(admin: UserContext = Depends(require_admin)):
    """Return the signed-in administrator's effective section permissions."""
    role_permissions = {
        "super_admin": ["operations", "customers", "subscriptions", "payments", "advertising",
                        "marketing", "services", "referrals", "reconciliation", "audit"],
        "operations_admin": ["operations", "customers", "subscriptions", "advertising",
                             "marketing", "services", "referrals", "audit"],
        "finance_admin": ["subscriptions", "payments", "marketing_analytics", "referrals",
                          "reconciliation", "audit", "commercial_analytics"],
        "content_admin": ["advertising", "marketing", "services", "referrals"],
        "support_admin": ["customers", "subscriptions", "payments", "support"],
    }
    return {"role": admin.plan, "capabilities": role_permissions.get(admin.plan, [])}


def _data_freshness(last_updated, checked_at, threshold_hours: float = 8.0):
    """Classify persisted data freshness without treating missing timestamps as healthy."""
    if last_updated is None:
        return {
            "status": "unknown",
            "last_updated": None,
            "age_hours": None,
            "threshold_hours": threshold_hours,
        }
    age_hours = max(0.0, (checked_at - last_updated).total_seconds() / 3600)
    return {
        "status": "stale" if age_hours > threshold_hours else "fresh",
        "last_updated": last_updated.isoformat(),
        "age_hours": round(age_hours, 2),
        "threshold_hours": threshold_hours,
    }




@app.get("/v1/admin/model-monitoring")
def admin_model_monitoring(
    window_days: int = Query(default=30, ge=7, le=180),
    minimum_sample: int = Query(default=30, ge=10, le=1000),
    admin: UserContext = Depends(require_admin_roles("super_admin", "operations_admin")),
    conn=Depends(db_connection),
):
    """Compare rolling settled-forecast quality; signals are descriptive only."""
    rows = conn.execute(
        """WITH base AS (
             SELECT COALESCE(NULLIF(payload->>'model_version',''),'unknown') AS model_version,
                    COALESCE(NULLIF(payload->>'competition',''),'Unspecified') AS competition,
                    payload->>'actual_1x2' AS actual,
                    (payload->>'p_home')::float8 AS ph,
                    (payload->>'p_draw')::float8 AS pd,
                    (payload->>'p_away')::float8 AS pa,
                    COALESCE(NULLIF(payload->>'settled_at_utc','')::timestamptz,
                             NULLIF(payload->>'fixture_date','')::timestamptz) AS settled_at
             FROM kfi_prediction_ledger
             WHERE payload->>'settlement_status' IN ('settled','corrected')
               AND payload->>'actual_1x2' IN ('Home','Draw','Away')
               AND NULLIF(payload->>'p_home','') IS NOT NULL
               AND NULLIF(payload->>'p_draw','') IS NOT NULL
               AND NULLIF(payload->>'p_away','') IS NOT NULL
           ), scored AS (
             SELECT model_version, competition, settled_at,
                    CASE WHEN (actual='Home' AND ph>=GREATEST(pd,pa))
                               OR (actual='Draw' AND pd>=GREATEST(ph,pa))
                               OR (actual='Away' AND pa>=GREATEST(ph,pd))
                         THEN 1.0 ELSE 0.0 END AS accuracy,
                    POWER(ph-CASE WHEN actual='Home' THEN 1 ELSE 0 END,2)
                    + POWER(pd-CASE WHEN actual='Draw' THEN 1 ELSE 0 END,2)
                    + POWER(pa-CASE WHEN actual='Away' THEN 1 ELSE 0 END,2) AS brier,
                    GREATEST(ph,pd,pa) AS confidence,
                    CASE WHEN settled_at >= NOW()-(%s*INTERVAL '1 day') THEN 'current'
                         ELSE 'previous' END AS period
             FROM base WHERE settled_at >= NOW()-(2*%s*INTERVAL '1 day')
           )
           SELECT model_version,competition,period,COUNT(*) AS n,
                  AVG(accuracy) AS accuracy,AVG(brier) AS brier,
                  AVG(confidence) AS confidence,MIN(settled_at) AS start_at,
                  MAX(settled_at) AS end_at
           FROM scored GROUP BY model_version,competition,period
           ORDER BY model_version,competition,period""",
        (window_days, window_days),
    ).fetchall()
    shadow_rows = conn.execute(
        """SELECT market.key AS market,
                  COUNT(*) AS attempts,
                  COUNT(*) FILTER (WHERE market.value->>'status' = 'success') AS successful,
                  COUNT(*) FILTER (WHERE market.value->>'status' = 'unavailable') AS unavailable,
                  COUNT(*) FILTER (WHERE market.value->>'traffic_routed' = 'true') AS routed_attempts,
                  MAX(p.payload->>'generated_at_utc') AS latest_forecast_at,
                  percentile_cont(0.95) WITHIN GROUP (
                      ORDER BY NULLIF(market.value->'prediction'->>'inference_latency_ms','')::double precision
                  ) FILTER (
                      WHERE market.value->>'status'='success'
                        AND NULLIF(market.value->'prediction'->>'inference_latency_ms','') IS NOT NULL
                  ) AS p95_latency_ms,
                  COALESCE(BOOL_OR(sp.traffic_enabled), FALSE) AS traffic_enabled,
                  COALESCE(BOOL_OR(sr.state='production'), FALSE) AS registry_production
           FROM kfi_prediction_ledger p
           CROSS JOIN LATERAL jsonb_each(
               CASE
                   WHEN jsonb_typeof(
                       p.payload->'evidence_quality'->'shadow_model_inference'->'markets'
                   ) = 'object'
                   THEN p.payload->'evidence_quality'->'shadow_model_inference'->'markets'
                   ELSE '{}'::jsonb
               END
           ) AS market
           LEFT JOIN kfi_model_serving_pointers sp
             ON sp.market=market.key AND BTRIM(sp.artifact_sha256)=market.value->>'artifact_sha256'
           LEFT JOIN kfi_model_registry sr
             ON sr.model_name=sp.model_name AND sr.model_version=sp.model_version
            AND sr.market=sp.market
           WHERE NULLIF(p.payload->>'generated_at_utc','')::timestamptz >= NOW() - INTERVAL '30 days'
             AND (
                 NOT EXISTS (SELECT 1 FROM kfi_model_serving_pointers current_pointer
                             WHERE current_pointer.market=market.key)
                 OR sp.artifact_id IS NOT NULL
             )
           GROUP BY market.key ORDER BY market.key"""
    ).fetchall()
    shadow_inference = {
        row["market"]: {
            "attempts": int(row["attempts"] or 0),
            "successful": int(row["successful"] or 0),
            "unavailable": int(row["unavailable"] or 0),
            "latest_forecast_at": row["latest_forecast_at"],
            "p95_latency_ms": float(row["p95_latency_ms"]) if row["p95_latency_ms"] is not None else None,
            "traffic_enabled": bool(row["traffic_enabled"] and row["registry_production"]),
            "routed_attempts": int(row["routed_attempts"] or 0),
            "traffic_routed": int(row["routed_attempts"] or 0) > 0,
        }
        for row in shadow_rows
    }
    grouped = {}
    for row in rows:
        grouped.setdefault((row["model_version"],row["competition"]),{})[row["period"]] = dict(row)
    items = []
    for (model, competition), periods in grouped.items():
        current, previous = periods.get("current"), periods.get("previous")
        alerts, status = [], "insufficient_window_coverage"
        deltas = None
        if current and previous:
            if min(int(current["n"]),int(previous["n"])) < minimum_sample:
                status = "insufficient_sample"
            else:
                deltas = {
                    "accuracy": float(current["accuracy"])-float(previous["accuracy"]),
                    "brier": float(current["brier"])-float(previous["brier"]),
                    "confidence": float(current["confidence"])-float(previous["confidence"]),
                }
                if deltas["brier"] >= 0.05: alerts.append("brier_deterioration")
                if deltas["accuracy"] <= -0.10: alerts.append("accuracy_decline")
                if abs(deltas["confidence"]) >= 0.10: alerts.append("confidence_shift")
                status = "drift_review" if alerts else "within_descriptive_thresholds"
        items.append({"model_version":model,"competition":competition,"status":status,
                      "alerts":alerts,"current":current,"previous":previous,"deltas":deltas})
    return {"window_days":window_days,"minimum_sample":minimum_sample,"items":items,
            "drift_alerts":sum(x["status"]=="drift_review" for x in items),
            "shadow_inference":shadow_inference,
            "research_only":True,"automatic_retraining":False,"promotion_automatic":False,
            "note":"Descriptive rolling signals only; shadow ONNX results are not routed to users. Investigate sample mix, coverage and result corrections before acting."}

@app.get("/v1/admin/model-intelligence")
def admin_model_intelligence(
    admin: UserContext = Depends(require_admin_roles("super_admin", "operations_admin")),
    conn=Depends(db_connection),
):
    """Competition-level historical depth and walk-forward diagnostics for administrators."""
    season_rows = conn.execute(
        """SELECT
               COALESCE(NULLIF(payload->>'country', ''), 'Unspecified') AS country,
               COALESCE(NULLIF(payload->>'league', ''),
                        NULLIF(payload->>'competition', ''), 'Unspecified') AS competition,
               COUNT(*) AS fixture_count,
               COUNT(DISTINCT NULLIF(payload->>'season', '')) AS season_count,
               ARRAY_REMOVE(ARRAY_AGG(DISTINCT NULLIF(payload->>'season', '') ORDER BY NULLIF(payload->>'season', '')), NULL) AS season_labels,
               COUNT(*) FILTER (WHERE COALESCE(payload->>'season', '') = '') AS missing_season
           FROM kfi_fixtures
           GROUP BY 1, 2
           ORDER BY fixture_count DESC, country, competition"""
    ).fetchall()
    competitions = []
    for row in season_rows:
        season_count = int(row["season_count"] or 0)
        competitions.append({
            "country": row["country"],
            "competition": row["competition"],
            "fixture_count": int(row["fixture_count"] or 0),
            "season_count": season_count,
            "seasons": list(row["season_labels"] or []),
            "missing_season": int(row["missing_season"] or 0),
            "coverage_status": "no_season_metadata" if season_count == 0 else (
                "single_season" if season_count == 1 else "multi_season"
            ),
        })
    # Evaluate each competition independently using strictly chronological walk-forward splits.
    diagnostics = []
    try:
        import pandas as pd
        from src.kfi.models import walk_forward_model_comparison
        historical_rows = conn.execute(
            """SELECT payload FROM kfi_fixtures
               WHERE UPPER(COALESCE(payload->>'status', '')) IN ('FT', 'AET', 'PEN', 'FINISHED')
                 AND COALESCE(payload->>'home_goals', payload->>'home_score') IS NOT NULL
                 AND COALESCE(payload->>'away_goals', payload->>'away_score') IS NOT NULL
               ORDER BY COALESCE(payload->>'date', payload->>'fixture_date', '') ASC"""
        ).fetchall()
        grouped_history = {}
        for record in historical_rows:
            item = dict(record["payload"])
            item.setdefault("date", item.get("fixture_date"))
            item.setdefault("league_id", item.get("competition_id", item.get("league")))
            item.setdefault("home_goals", item.get("home_score"))
            item.setdefault("away_goals", item.get("away_score"))
            required = ("date", "league_id", "fixture_id", "home_id", "away_id", "home_goals", "away_goals")
            if not all(item.get(key) is not None for key in required):
                continue
            label = str(item.get("competition") or item.get("league") or item["league_id"])
            grouped_history.setdefault(label, []).append(item)
        for label, records in sorted(grouped_history.items(), key=lambda pair: len(pair[1]), reverse=True)[:30]:
            if len(records) < 40:
                continue
            frame = pd.DataFrame(records)
            model_summary, _, message = walk_forward_model_comparison(
                frame, max_test=50, minimum_train=30
            )
            if model_summary.empty:
                continue
            season_labels = sorted({str(x.get("season")) for x in records if x.get("season") not in (None, "")})
            for result in model_summary.to_dict(orient="records"):
                diagnostics.append({
                    "competition": label,
                    "seasons_in_dataset": len(season_labels),
                    "season_labels": season_labels,
                    "completed_history_fixtures": len(records),
                    "sample_status": "descriptive_only" if int(result.get("n_test", 0)) < 30 else "observational",
                    **{key: (str(value) if key in {"period_start", "period_end"} else value)
                       for key, value in result.items()},
                })
    except ImportError:
        diagnostics_status = "dependencies_unavailable"
    except Exception:
        diagnostics_status = "diagnostics_unavailable"
    else:
        diagnostics_status = "available" if diagnostics else "insufficient_history"

    summary = {
        "competitions": len(competitions),
        "seasons": len({season for item in competitions for season in item["seasons"]}),
        "single_season_competitions": sum(x["coverage_status"] == "single_season" for x in competitions),
        "multi_season_competitions": sum(x["coverage_status"] == "multi_season" for x in competitions),
        "missing_season_competitions": sum(x["coverage_status"] == "no_season_metadata" for x in competitions),
        "fixtures": sum(x["fixture_count"] for x in competitions),
    }
    return {
        "summary": summary,
        "competition_coverage": competitions,
        "ingestion_configuration": {
            "openfootball_seasons": [
                item.strip() for item in os.getenv(
                    "OPENFOOTBALL_SEASONS",
                    "2022-23,2023-24,2024-25,2025-26,2026-27",
                ).split(",") if item.strip()
            ],
            "custom_dataset_urls_configured": bool(os.getenv("OPENFOOTBALL_DATASETS", "").strip()),
            "full_catalogue_refresh_enabled": (os.getenv("REFRESH_FULL_CATALOGUE", "false").strip().lower() in {"1", "true", "yes"}) and (os.getenv("KFI_ALLOW_HISTORICAL_BACKFILL", "false").strip().lower() in {"1", "true", "yes"}),
            "historical_backfill_authorized": os.getenv("KFI_ALLOW_HISTORICAL_BACKFILL", "false").strip().lower() in {"1", "true", "yes"},
        },
        "model_diagnostics": diagnostics,
        "model_diagnostics_status": diagnostics_status,
        "note": "Season counts describe stored fixture metadata, not necessarily complete season coverage. Model diagnostics require sufficient completed historical fixtures with team identifiers.",
    }


@app.get("/v1/admin/operations")
def admin_operations(admin: UserContext = Depends(require_admin), conn=Depends(db_connection)):
    """Read-only operational snapshot for platform administrators."""
    db = conn.execute(
        """SELECT current_database() AS database_name,
                  current_setting('server_version') AS postgres_version,
                  NOW() AS checked_at"""
    ).fetchone()
    fixtures = conn.execute(
        """SELECT COUNT(*) AS total,
                  COUNT(*) FILTER (WHERE COALESCE(payload->>'date', payload->>'fixture_date', '') >= CURRENT_DATE::text
                    AND UPPER(COALESCE(payload->>'status', '')) IN ('NS','TBD','SCHEDULED','TIMED')) AS upcoming,
                  MAX(updated_at) AS last_updated
           FROM kfi_fixtures"""
    ).fetchone()
    predictions = conn.execute(
        """SELECT COUNT(*) AS total, MAX(updated_at) AS last_updated
           FROM kfi_prediction_ledger"""
    ).fetchone()
    providers = conn.execute(
        """SELECT COALESCE(payload->>'data_sources', payload->>'data_source', 'unknown') AS source,
                  COUNT(*) AS fixture_count,
                  MAX(updated_at) AS last_updated
           FROM kfi_fixtures
           GROUP BY 1 ORDER BY fixture_count DESC LIMIT 20"""
    ).fetchall()
    telemetry_available = conn.execute(
        "SELECT to_regclass('public.kfi_operation_runs') IS NOT NULL AS available"
    ).fetchone()["available"]
    provider_telemetry_available = conn.execute(
        "SELECT to_regclass('public.kfi_provider_runs') IS NOT NULL AS available"
    ).fetchone()["available"]
    latest_provider_runs = []
    if provider_telemetry_available:
        latest_provider_runs = conn.execute(
            """SELECT DISTINCT ON (provider)
                      provider, operation, status, started_at, finished_at,
                      duration_ms, fixtures_returned, error_summary, details
               FROM kfi_provider_runs
               WHERE operation = 'fixture_catalogue'
               ORDER BY provider, started_at DESC LIMIT 30"""
        ).fetchall()
    provider_coverage = conn.execute(
        """SELECT source,
                  COUNT(*) AS fixture_count,
                  COUNT(DISTINCT NULLIF(payload->>'country', '')) AS countries,
                  COUNT(DISTINCT COALESCE(NULLIF(payload->>'league', ''),
                                          NULLIF(payload->>'competition', ''))) AS competitions,
                  COUNT(DISTINCT NULLIF(payload->>'season', '')) AS seasons,
                  COUNT(*) FILTER (WHERE COALESCE(payload->>'country', '') = '') AS missing_country,
                  COUNT(*) FILTER (WHERE COALESCE(payload->>'league', payload->>'competition', '') = '') AS missing_competition,
                  COUNT(*) FILTER (WHERE COALESCE(payload->>'season', '') = '') AS missing_season
           FROM kfi_fixtures
           CROSS JOIN LATERAL unnest(string_to_array(
             COALESCE(NULLIF(payload->>'data_sources', ''),
                      NULLIF(payload->>'data_source', ''), 'unknown'), ';'
           )) AS source_rows(source)
           GROUP BY source ORDER BY fixture_count DESC, source"""
    ).fetchall()
    provider_alerts = []
    if provider_telemetry_available:
        alert_rows = conn.execute(
            """SELECT DISTINCT ON (provider)
                      provider, status, finished_at, error_summary, fixtures_returned
               FROM kfi_provider_runs
               WHERE operation = 'fixture_catalogue'
               ORDER BY provider, started_at DESC"""
        ).fetchall()
        for row in alert_rows:
            age_hours = (db["checked_at"] - row["finished_at"]).total_seconds() / 3600
            if row["status"] == "failed":
                provider_alerts.append({"severity": "critical", "provider": row["provider"],
                    "message": "Latest fixture catalogue ingestion failed.",
                    "detail": row["error_summary"]})
            elif row["status"] == "partial":
                provider_alerts.append({"severity": "warning", "provider": row["provider"],
                    "message": "Latest ingestion completed with missing datasets or partial coverage.",
                    "detail": row["error_summary"]})
            elif age_hours > 24:
                provider_alerts.append({"severity": "warning", "provider": row["provider"],
                    "message": "No successful catalogue refresh recorded in the last 24 hours.",
                    "detail": f"Last attempt was {age_hours:.1f} hours ago."})
            if int(row["fixtures_returned"] or 0) == 0:
                provider_alerts.append({"severity": "warning", "provider": row["provider"],
                    "message": "Latest catalogue attempt returned zero fixtures.",
                    "detail": None})
    coverage_alerts = conn.execute(
        """SELECT COUNT(*) FILTER (WHERE COALESCE(payload->>'country', '') = '') AS missing_country,
                  COUNT(*) FILTER (WHERE COALESCE(payload->>'league', payload->>'competition', '') = '') AS missing_competition,
                  COUNT(*) FILTER (WHERE COALESCE(payload->>'season', '') = '') AS missing_season,
                  COUNT(*) FILTER (WHERE COALESCE(payload->>'home_team', '') = ''
                                      OR COALESCE(payload->>'away_team', '') = '') AS missing_team_names,
                  COUNT(*) AS total
           FROM kfi_fixtures"""
    ).fetchone()
    total_fixtures = int(coverage_alerts["total"] or 0)
    quality_alerts = []
    for key, label in (
        ("missing_country", "country metadata"),
        ("missing_competition", "competition metadata"),
        ("missing_season", "season metadata"),
        ("missing_team_names", "home/away team names"),
    ):
        missing_count = int(coverage_alerts[key] or 0)
        if missing_count:
            quality_alerts.append({
                "severity": "warning",
                "message": f"{missing_count:,} of {total_fixtures:,} stored fixtures are missing {label}.",
                "missing_records": missing_count,
                "field": key,
            })
    latest_runs = []
    if telemetry_available:
        latest_runs = conn.execute(
            """SELECT DISTINCT ON (operation)
                      operation, status, started_at, finished_at, duration_ms,
                      records_processed, details, error_summary
               FROM kfi_operation_runs
               ORDER BY operation, started_at DESC LIMIT 20"""
        ).fetchall()
    fixture_freshness = _data_freshness(fixtures["last_updated"], db["checked_at"])
    prediction_freshness = _data_freshness(predictions["last_updated"], db["checked_at"])
    freshness_alerts = []
    for label, freshness in (
        ("Fixture catalogue", fixture_freshness),
        ("Prediction ledger", prediction_freshness),
    ):
        if freshness["status"] == "stale":
            severity = "critical" if freshness["age_hours"] > 24 else "warning"
            freshness_alerts.append({
                "severity": severity,
                "source": label,
                "message": f"{label} has not been updated within the {freshness['threshold_hours']:.0f}-hour freshness window.",
                "detail": f"Last update was {freshness['age_hours']:.1f} hours ago.",
            })
        elif freshness["status"] == "unknown":
            freshness_alerts.append({
                "severity": "warning",
                "source": label,
                "message": f"No update timestamp is available for the {label.lower()}.",
                "detail": "Confirm that the ingestion and prediction workers have completed at least one successful run.",
            })
    coverage_alert_table = conn.execute(
        "SELECT to_regclass('public.kfi_coverage_alert_state') IS NOT NULL AS available"
    ).fetchone()["available"]
    coverage_operations_alerts = []
    if coverage_alert_table:
        coverage_operations_alerts = conn.execute(
            """SELECT alert_key, fingerprint, severity, title, message, href,
                      first_seen_at, last_seen_at, last_notified_at, resolved_at
               FROM kfi_coverage_alert_state
               ORDER BY (resolved_at IS NULL) DESC, last_seen_at DESC
               LIMIT 100"""
        ).fetchall()
    active_coverage_alerts = sum(1 for item in coverage_operations_alerts if item["resolved_at"] is None)

    health_checks = [
        {"key": "database", "label": "Database connection", "status": "healthy",
         "detail": f"PostgreSQL {db['postgres_version']} responded to the operational query."},
        {"key": "fixture_catalogue", "label": "Fixture catalogue freshness",
         "status": "healthy" if fixture_freshness["status"] == "fresh" else ("warning" if fixture_freshness["status"] == "stale" else "unknown"),
         "detail": f"{fixtures['total']} fixtures; freshness {fixture_freshness['status']}."},
        {"key": "prediction_ledger", "label": "Prediction ledger freshness",
         "status": "healthy" if prediction_freshness["status"] == "fresh" else ("warning" if prediction_freshness["status"] == "stale" else "unknown"),
         "detail": f"{predictions['total']} records; freshness {prediction_freshness['status']}."},
        {"key": "provider_telemetry", "label": "Provider ingestion telemetry",
         "status": "healthy" if provider_telemetry_available and latest_provider_runs else "unknown",
         "detail": "Latest provider attempts are recorded." if latest_provider_runs else ("Provider run telemetry exists but no ingestion attempts are recorded yet." if provider_telemetry_available else "Provider run telemetry table is unavailable; provider health cannot be confirmed.")},
        {"key": "worker_telemetry", "label": "Worker execution telemetry",
         "status": "healthy" if telemetry_available and latest_runs else "unknown",
         "detail": f"{len(latest_runs)} latest worker operation records available." if latest_runs else ("Worker run telemetry exists but no worker executions are recorded yet." if telemetry_available else "Worker run telemetry table is unavailable; scheduled execution cannot be confirmed.")},
        {"key": "coverage_alerts", "label": "Persistent coverage alert queue",
         "status": "healthy" if coverage_alert_table else "unknown",
         "detail": f"{active_coverage_alerts} active alert episodes." if coverage_alert_table else "Migration 026 is not applied or the alert-state table is unavailable."},
        {"key": "authentication", "label": "Supabase authentication configuration",
         "status": "healthy" if settings.supabase_url and settings.supabase_anon_key else "critical",
         "detail": "Supabase URL and anon key are configured." if settings.supabase_url and settings.supabase_anon_key else "Required authentication configuration is missing."},
        {"key": "payments", "label": "Payment processing",
         "status": "disabled" if not settings.payments_enabled else ("healthy" if settings.pesapal_consumer_key and settings.pesapal_consumer_secret and settings.pesapal_ipn_id else "warning"),
         "detail": "Payment processing is intentionally disabled." if not settings.payments_enabled else ("Pesapal credentials are configured." if settings.pesapal_consumer_key and settings.pesapal_consumer_secret and settings.pesapal_ipn_id else "Payments are enabled but Pesapal credentials are incomplete.")},
    ]
    health_counts = {
        "critical": sum(1 for item in health_checks if item["status"] == "critical"),
        "warning": sum(1 for item in health_checks if item["status"] == "warning"),
        "unknown": sum(1 for item in health_checks if item["status"] == "unknown"),
        "healthy": sum(1 for item in health_checks if item["status"] == "healthy"),
        "disabled": sum(1 for item in health_checks if item["status"] == "disabled"),
    }
    overall_health = "critical" if health_counts["critical"] else (
        "warning" if health_counts["warning"] else (
            "unknown" if health_counts["unknown"] else "healthy"
        )
    )

    return {
        "checked_at": db["checked_at"].isoformat(),
        "system_health": {
            "status": overall_health,
            "counts": health_counts,
            "checks": health_checks,
            "note": "Read-only operational indicators. Unknown means telemetry or evidence is unavailable; disabled payments are informational and do not imply a fault. This is not a production release acceptance decision.",
        },
        "freshness": {
            "threshold_hours": 8,
            "fixtures": fixture_freshness,
            "predictions": prediction_freshness,
            "alerts": freshness_alerts,
        },
        "database": {
            "status": "ok",
            "name": db["database_name"],
            "postgres_version": db["postgres_version"],
        },
        "fixtures": {
            "status": "ok",
            "total": int(fixtures["total"]),
            "upcoming": int(fixtures["upcoming"]),
            "last_updated": fixtures["last_updated"].isoformat() if fixtures["last_updated"] else None,
        },
        "predictions": {
            "status": "ok",
            "total": int(predictions["total"]),
            "last_updated": predictions["last_updated"].isoformat() if predictions["last_updated"] else None,
        },
        "providers": [
            {"source": row["source"], "fixture_count": int(row["fixture_count"]),
             "last_updated": row["last_updated"].isoformat() if row["last_updated"] else None}
            for row in providers
        ],
        "provider_coverage": [
            {"provider": row["source"].strip(), "fixtures": int(row["fixture_count"]),
             "countries": int(row["countries"]), "competitions": int(row["competitions"]),
             "seasons": int(row["seasons"]), "missing_country": int(row["missing_country"]),
             "missing_competition": int(row["missing_competition"]),
             "missing_season": int(row["missing_season"])}
            for row in provider_coverage
        ],
        "data_quality": {
            "total_fixtures": total_fixtures,
            "alerts": quality_alerts,
        },
        "provider_alerts": provider_alerts,
        "coverage_operations": {
            "available": bool(coverage_alert_table),
            "active_alerts": active_coverage_alerts,
            "items": [
                {
                    **dict(item),
                    "first_seen_at": item["first_seen_at"].isoformat() if item["first_seen_at"] else None,
                    "last_seen_at": item["last_seen_at"].isoformat() if item["last_seen_at"] else None,
                    "last_notified_at": item["last_notified_at"].isoformat() if item["last_notified_at"] else None,
                    "resolved_at": item["resolved_at"].isoformat() if item["resolved_at"] else None,
                }
                for item in coverage_operations_alerts
            ],
            "note": "Persistent provider and historical dataset alerts are populated by the coverage operations worker. An unavailable table means migration 026 has not been applied.",
        },
        "provider_health": {
            "telemetry": "instrumented" if provider_telemetry_available else "awaiting_first_run",
            "latest_runs": [
                {
                    "provider": row["provider"],
                    "operation": row["operation"],
                    "status": row["status"],
                    "started_at": row["started_at"].isoformat(),
                    "finished_at": row["finished_at"].isoformat(),
                    "duration_ms": int(row["duration_ms"]),
                    "fixtures_returned": int(row["fixtures_returned"]),
                    "datasets_requested": (row["details"] or {}).get("datasets_requested"),
                    "datasets_loaded": (row["details"] or {}).get("datasets_loaded"),
                    "datasets_missing": (row["details"] or {}).get("datasets_missing"),
                    "seasons_requested": (row["details"] or {}).get("seasons_requested", []),
                    "catalogue_fixture_rows": (row["details"] or {}).get("fixture_rows"),
                    "error_summary": row["error_summary"],
                } for row in latest_provider_runs
            ],
            "note": "Provider status reflects the latest recorded ingestion attempt. A provider without a recorded attempt is not assumed healthy.",
        },
        "automation": {
            "scheduler": "instrumented" if telemetry_available else "awaiting_first_run",
            "worker": "instrumented" if telemetry_available else "awaiting_first_run",
            "latest_runs": [
                {
                    "operation": row["operation"],
                    "status": row["status"],
                    "started_at": row["started_at"].isoformat(),
                    "finished_at": row["finished_at"].isoformat(),
                    "duration_ms": int(row["duration_ms"]),
                    "records_processed": row["records_processed"],
                    "details": row["details"],
                    "error_summary": row["error_summary"],
                } for row in latest_runs
            ],
            "note": "Application worker executions are persisted for fixture refresh, AI intelligence, coverage operations, customer match alerts, email outbox delivery and subscription lifecycle reminders. A first successful run is required before telemetry appears; backup restoration and external provider delivery remain separate acceptance gates.",
        },
        "integrations": {
            "authentication": "configured" if settings.supabase_url and settings.supabase_anon_key else "not_configured",
            "payments": "enabled" if settings.payments_enabled else "disabled",
            "pesapal_credentials": "configured" if settings.pesapal_consumer_key and settings.pesapal_consumer_secret and settings.pesapal_ipn_id else "not_configured",
        },
    }


@app.get("/v1/admin/customers")
def admin_customers(
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0, le=100000),
    admin: UserContext = Depends(require_admin_roles("operations_admin", "support_admin")),
    conn=Depends(db_connection),
):
    rows = conn.execute(
        """WITH activity AS (
             SELECT user_id, MIN(created_at) AS first_seen_at, MAX(created_at) AS last_seen_at
             FROM (
               SELECT user_id, created_at FROM kfi_subscriptions
               UNION ALL
               SELECT user_id, created_at FROM kfi_payment_orders
             ) all_activity GROUP BY user_id
           ), subscription_counts AS (
             SELECT user_id, COUNT(*) AS subscription_records
             FROM kfi_subscriptions GROUP BY user_id
           ), latest_subscription AS (
             SELECT DISTINCT ON (user_id) user_id, plan, status
             FROM kfi_subscriptions ORDER BY user_id, created_at DESC
           ), payment_totals AS (
             SELECT user_id,
                    COUNT(*) FILTER (WHERE status = 'paid') AS paid_orders,
                    COALESCE(SUM(amount_minor) FILTER (WHERE status = 'paid'), 0) AS lifetime_paid_minor,
                    MAX(currency) FILTER (WHERE status = 'paid') AS currency
             FROM kfi_payment_orders GROUP BY user_id
           )
           SELECT a.user_id, COALESCE(s.subscription_records, 0) AS subscription_records,
                  COALESCE(p.paid_orders, 0) AS paid_orders,
                  COALESCE(p.lifetime_paid_minor, 0) AS lifetime_paid_minor,
                  p.currency, ls.plan AS latest_plan, ls.status AS latest_subscription_status,
                  a.first_seen_at, a.last_seen_at
           FROM activity a
           LEFT JOIN subscription_counts s USING (user_id)
           LEFT JOIN latest_subscription ls USING (user_id)
           LEFT JOIN payment_totals p USING (user_id)
           ORDER BY a.last_seen_at DESC LIMIT %s OFFSET %s""",
        (limit, offset),
    ).fetchall()
    return {"items": [dict(row) for row in rows], "limit": limit, "offset": offset}


@app.get("/v1/admin/subscriptions")
def admin_subscriptions(
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0, le=100000),
    status: str | None = Query(default=None, max_length=20),
    admin: UserContext = Depends(require_admin_roles("finance_admin", "operations_admin", "support_admin")), conn=Depends(db_connection),
):
    rows = conn.execute(
        """SELECT s.id, s.user_id, s.provider, s.plan, s.status, s.currency,
                  s.amount_minor, s.current_period_start, s.current_period_end,
                  s.created_at, s.updated_at
           FROM kfi_subscriptions s
           WHERE (%s::text IS NULL OR s.status = %s)
           ORDER BY s.created_at DESC LIMIT %s OFFSET %s""",
        (status, status, limit, offset),
    ).fetchall()
    return {"items": [dict(row) for row in rows], "limit": limit, "offset": offset}


@app.patch("/v1/admin/subscriptions/{subscription_id}")
def admin_update_subscription(
    subscription_id: uuid.UUID, request: AdminSubscriptionUpdate,
    admin: UserContext = Depends(require_admin_roles("finance_admin", "operations_admin")), conn=Depends(db_connection),
):
    changes = request.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(status_code=422, detail="Provide at least one subscription field to update.")
    if "plan" in changes and changes["plan"] not in {"starter", "professional", "vip", "enterprise"}:
        raise HTTPException(status_code=422, detail="Unsupported subscription plan.")
    if "status" in changes and changes["status"] not in {"trialing", "active", "past_due", "cancelled", "inactive"}:
        raise HTTPException(status_code=422, detail="Unsupported subscription status.")
    row = conn.execute(
        """UPDATE kfi_subscriptions SET
             plan = COALESCE(%s, plan),
             status = COALESCE(%s, status),
             current_period_end = COALESCE(%s, current_period_end),
             updated_at = NOW()
           WHERE id = %s
           RETURNING id, user_id, plan, status, current_period_end""",
        (changes.get("plan"), changes.get("status"), changes.get("current_period_end"), subscription_id),
    ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Subscription record not found.")
    _admin_audit(conn, admin, "subscription.updated", "subscription", str(subscription_id), changes)
    conn.commit()
    return dict(row)


@app.get("/v1/admin/payments")
def admin_payments(
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0, le=100000),
    status: str | None = Query(default=None, max_length=20),
    admin: UserContext = Depends(require_admin_roles("finance_admin", "support_admin")), conn=Depends(db_connection),
):
    rows = conn.execute(
        """SELECT id, user_id, provider, tx_ref, plan, amount_minor, currency,
                  status, payment_method, created_at, paid_at
           FROM kfi_payment_orders
           WHERE (%s::text IS NULL OR status = %s)
           ORDER BY created_at DESC LIMIT %s OFFSET %s""",
        (status, status, limit, offset),
    ).fetchall()
    return {"items": [dict(row) for row in rows], "limit": limit, "offset": offset}


@app.get("/v1/admin/ad-campaigns")
def admin_ad_campaigns(admin: UserContext = Depends(require_admin_roles("content_admin", "operations_admin")), conn=Depends(db_connection)):
    rows = conn.execute(
        """SELECT * FROM kfi_ad_campaigns ORDER BY created_at DESC LIMIT 500"""
    ).fetchall()
    return {"items": [dict(row) for row in rows]}


@app.post("/v1/admin/ad-campaigns", status_code=201)
def admin_create_campaign(
    request: AdminCampaignCreate,
    admin: UserContext = Depends(require_admin_roles("content_admin", "operations_admin")), conn=Depends(db_connection),
):
    values = request.model_dump()
    if not values["name"].strip() or not values["headline"].strip():
        raise HTTPException(status_code=422, detail="Campaign name and headline are required.")
    if values["placement"] not in {"homepage", "dashboard", "fixtures", "predictions", "performance", "coverage", "premium", "sidebar"}:
        raise HTTPException(status_code=422, detail="Unsupported advert placement.")
    if values["format"] not in {"banner", "card", "sponsored_listing", "text"}:
        raise HTTPException(status_code=422, detail="Unsupported advert format.")
    if values["status"] not in {"draft", "scheduled", "active", "paused", "completed", "archived"}:
        raise HTTPException(status_code=422, detail="Unsupported campaign status.")
    _validate_campaign_url(values["destination_url"], "destination_url")
    _validate_campaign_url(values["creative_url"], "creative_url")
    if values["starts_at"] and values["ends_at"] and values["ends_at"] <= values["starts_at"]:
        raise HTTPException(status_code=422, detail="Campaign end must be after its start.")
    if values["budget_minor"] is not None and values["budget_minor"] < 0:
        raise HTTPException(status_code=422, detail="Campaign budget cannot be negative.")
    if values["currency"] not in {"KES", "USD", "ETB"}:
        raise HTTPException(status_code=422, detail="Unsupported campaign currency.")
    row = conn.execute(
        """INSERT INTO kfi_ad_campaigns
           (name, advertiser, placement, format, creative_url, destination_url,
            headline, body, status, starts_at, ends_at, budget_minor, currency, created_by)
           VALUES (%(name)s, %(advertiser)s, %(placement)s, %(format)s, %(creative_url)s,
                   %(destination_url)s, %(headline)s, %(body)s, %(status)s, %(starts_at)s,
                   %(ends_at)s, %(budget_minor)s, %(currency)s, %(created_by)s)
           RETURNING id, name, placement, format, status, starts_at, ends_at""",
        {**values, "created_by": admin.id},
    ).fetchone()
    _admin_audit(conn, admin, "advert.campaign_created", "ad_campaign", str(row["id"]),
                 {"name": values["name"], "placement": values["placement"]})
    conn.commit()
    return dict(row)


@app.patch("/v1/admin/ad-campaigns/{campaign_id}")
def admin_update_campaign(
    campaign_id: uuid.UUID, request: AdminCampaignUpdate,
    admin: UserContext = Depends(require_admin_roles("content_admin", "operations_admin")), conn=Depends(db_connection),
):
    changes = request.model_dump(exclude_unset=True)
    allowed = {"name", "advertiser", "placement", "format", "creative_url", "destination_url",
               "headline", "body", "status", "starts_at", "ends_at", "budget_minor", "currency"}
    if not changes or set(changes) - allowed:
        raise HTTPException(status_code=422, detail="Provide valid campaign fields to update.")
    if "status" in changes and changes["status"] not in {"draft", "scheduled", "active", "paused", "completed", "archived"}:
        raise HTTPException(status_code=422, detail="Unsupported campaign status.")
    if "placement" in changes and changes["placement"] not in {"homepage", "dashboard", "fixtures", "predictions", "performance", "coverage", "premium", "sidebar"}:
        raise HTTPException(status_code=422, detail="Unsupported advert placement.")
    if "format" in changes and changes["format"] not in {"banner", "card", "sponsored_listing", "text"}:
        raise HTTPException(status_code=422, detail="Unsupported advert format.")
    if "destination_url" in changes:
        _validate_campaign_url(changes["destination_url"], "destination_url")
    if "creative_url" in changes:
        _validate_campaign_url(changes["creative_url"], "creative_url")
    if "budget_minor" in changes and changes["budget_minor"] is not None and changes["budget_minor"] < 0:
        raise HTTPException(status_code=422, detail="Campaign budget cannot be negative.")
    sets = [f"{key} = %({key})s" for key in changes]
    changes["campaign_id"] = campaign_id
    row = conn.execute(
        f"""UPDATE kfi_ad_campaigns SET {", ".join(sets)}, updated_at = NOW()
            WHERE id = %(campaign_id)s RETURNING id, name, status, placement, starts_at, ends_at""",
        changes,
    ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Advert campaign not found.")
    _admin_audit(conn, admin, "advert.campaign_updated", "ad_campaign", str(campaign_id), changes)
    conn.commit()
    return dict(row)


@app.get("/v1/admin/services")
def admin_services(admin: UserContext = Depends(require_admin_roles("content_admin", "operations_admin")), conn=Depends(db_connection)):
    rows = conn.execute("SELECT * FROM kfi_service_catalog ORDER BY display_order, name").fetchall()
    return {"items": [dict(row) for row in rows]}


@app.patch("/v1/admin/services/{service_id}")
def admin_update_service(
    service_id: uuid.UUID, request: AdminServiceUpdate,
    admin: UserContext = Depends(require_admin_roles("operations_admin")), conn=Depends(db_connection),
):
    changes = request.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(status_code=422, detail="Provide at least one service field to update.")
    if "status" in changes and changes["status"] not in {"active", "inactive", "maintenance"}:
        raise HTTPException(status_code=422, detail="Unsupported service status.")
    if "access_level" in changes and changes["access_level"] not in {"public", "starter", "professional", "vip", "enterprise", "admin"}:
        raise HTTPException(status_code=422, detail="Unsupported service access level.")
    allowed = {"name", "description", "category", "access_level", "status", "display_order", "metadata"}
    if set(changes) - allowed:
        raise HTTPException(status_code=422, detail="Unsupported service field.")
    sets = [f"{key} = %({key})s" for key in changes]
    changes["service_id"] = service_id
    row = conn.execute(
        f"""UPDATE kfi_service_catalog SET {", ".join(sets)}, updated_at = NOW()
            WHERE id = %(service_id)s RETURNING id, service_key, name, access_level, status""",
        changes,
    ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Service not found.")
    _admin_audit(conn, admin, "service.updated", "service", str(service_id), changes)
    conn.commit()
    return dict(row)



@app.get("/v1/account/marketing-preferences")
def get_marketing_preferences(user: UserContext = Depends(current_user), conn=Depends(db_connection)):
    row = conn.execute(
        """SELECT email_marketing_opt_in,push_marketing_opt_in,in_app_marketing_opt_in,
                  consent_source,consent_recorded_at,updated_at
           FROM kfi_marketing_preferences WHERE user_id=%s""", (user.id,)
    ).fetchone()
    if not row:
        return {"email_marketing_opt_in": False, "push_marketing_opt_in": False,
                "in_app_marketing_opt_in": False, "consent_source": None,
                "consent_recorded_at": None}
    return dict(row)


@app.patch("/v1/account/marketing-preferences")
def update_marketing_preferences(
    request: MarketingPreferencesUpdate,
    user: UserContext = Depends(current_user), conn=Depends(db_connection),
):
    changes = request.model_dump(exclude_unset=True)
    if not changes or any(value is None for value in changes.values()):
        raise HTTPException(status_code=422, detail="Provide at least one explicit true or false preference.")
    row = conn.execute(
        """INSERT INTO kfi_marketing_preferences
           (user_id,email_marketing_opt_in,push_marketing_opt_in,in_app_marketing_opt_in,
            consent_source,consent_recorded_at)
           VALUES (%s,COALESCE(%s,FALSE),COALESCE(%s,FALSE),COALESCE(%s,FALSE),'account_settings',NOW())
           ON CONFLICT(user_id) DO UPDATE SET
             email_marketing_opt_in=COALESCE(%s,kfi_marketing_preferences.email_marketing_opt_in),
             push_marketing_opt_in=COALESCE(%s,kfi_marketing_preferences.push_marketing_opt_in),
             in_app_marketing_opt_in=COALESCE(%s,kfi_marketing_preferences.in_app_marketing_opt_in),
             consent_source='account_settings',consent_recorded_at=NOW(),updated_at=NOW()
           RETURNING email_marketing_opt_in,push_marketing_opt_in,in_app_marketing_opt_in,
                     consent_source,consent_recorded_at,updated_at""",
        (user.id,changes.get("email_marketing_opt_in"),changes.get("push_marketing_opt_in"),
         changes.get("in_app_marketing_opt_in"),changes.get("email_marketing_opt_in"),
         changes.get("push_marketing_opt_in"),changes.get("in_app_marketing_opt_in")),
    ).fetchone()
    channel_names = {
        "email_marketing_opt_in": "email",
        "push_marketing_opt_in": "push",
        "in_app_marketing_opt_in": "in_app",
    }
    for field, opted_in in changes.items():
        conn.execute(
            """INSERT INTO kfi_marketing_consent_events(user_id,channel,opted_in,source)
               VALUES (%s,%s,%s,'account_settings')""",
            (user.id, channel_names[field], opted_in),
        )
    conn.commit()
    return dict(row)


@app.get("/v1/referrals/me")
def get_my_referral_code(user: UserContext = Depends(current_user), conn=Depends(db_connection)):
    row = conn.execute(
        """SELECT id,code,status,reward_type,reward_value,redemption_count,max_redemptions,expires_at,created_at
           FROM kfi_referral_codes WHERE owner_user_id=%s AND status='active'
           ORDER BY created_at DESC LIMIT 1""", (user.id,)
    ).fetchone()
    if not row:
        for _ in range(5):
            code = "KFI" + secrets.token_hex(4).upper()
            row = conn.execute(
                """INSERT INTO kfi_referral_codes(owner_user_id,code)
                   VALUES (%s,%s) ON CONFLICT(code) DO NOTHING
                   RETURNING id,code,status,reward_type,reward_value,redemption_count,max_redemptions,expires_at,created_at""",
                (user.id,code),
            ).fetchone()
            if row:
                break
        if not row:
            raise HTTPException(status_code=503, detail="A referral code could not be generated. Please retry.")
        conn.commit()
    redemptions = conn.execute(
        """SELECT status,created_at FROM kfi_referral_redemptions
           WHERE referral_code_id=%s ORDER BY created_at DESC LIMIT 50""", (row["id"],)
    ).fetchall()
    return {"code":dict(row),"share_url":settings.web_base_url.rstrip("/")+"/subscribe?ref="+row["code"],
            "redemptions":[dict(item) for item in redemptions]}


@app.get("/v1/admin/referrals")
def admin_referral_overview(
    admin: UserContext = Depends(require_admin_roles("content_admin","operations_admin")),
    conn=Depends(db_connection),
):
    codes = conn.execute(
        """SELECT rc.id,rc.code,rc.owner_user_id,rc.status,rc.reward_type,rc.reward_value,
                  rc.redemption_count,rc.max_redemptions,rc.expires_at,rc.created_at,
                  COUNT(rr.id) FILTER (WHERE rr.status='pending') AS pending,
                  COUNT(rr.id) FILTER (WHERE rr.status='qualified') AS qualified
           FROM kfi_referral_codes rc LEFT JOIN kfi_referral_redemptions rr ON rr.referral_code_id=rc.id
           GROUP BY rc.id ORDER BY rc.created_at DESC LIMIT 300"""
    ).fetchall()
    return {"items":[dict(row) for row in codes]}


@app.get("/v1/admin/referral-redemptions")
def admin_referral_redemptions(
    admin: UserContext = Depends(require_admin_roles("operations_admin", "finance_admin")),
    conn=Depends(db_connection),
):
    rows = conn.execute(
        """SELECT rr.id,rr.referred_user_id,rr.status,rr.created_at,
                  rc.code,rc.reward_type,rc.reward_value,rc.owner_user_id
           FROM kfi_referral_redemptions rr
           JOIN kfi_referral_codes rc ON rc.id=rr.referral_code_id
           WHERE rr.status='qualified' AND rc.reward_type <> 'none'
           ORDER BY rr.created_at ASC LIMIT 300"""
    ).fetchall()
    return {"items":[dict(row) for row in rows]}


@app.patch("/v1/admin/referrals/{referral_code_id}")
def admin_update_referral_code(
    referral_code_id: uuid.UUID, request: ReferralCodeAdminUpdate,
    admin: UserContext = Depends(require_admin_roles("operations_admin")),
    conn=Depends(db_connection),
):
    changes = request.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(status_code=422, detail="Provide at least one referral-code field to update.")
    if "status" in changes and changes["status"] not in {"active", "paused", "expired"}:
        raise HTTPException(status_code=422, detail="Referral code status must be active, paused or expired.")
    if "reward_type" in changes and changes["reward_type"] not in {"none", "discount", "membership_days", "credit"}:
        raise HTTPException(status_code=422, detail="Unsupported referral reward type.")
    if "reward_value" in changes and (changes["reward_value"] < 0 or changes["reward_value"] > 1000000):
        raise HTTPException(status_code=422, detail="Reward value must be between 0 and 1,000,000.")
    if "max_redemptions" in changes and changes["max_redemptions"] is not None and changes["max_redemptions"] < 1:
        raise HTTPException(status_code=422, detail="Maximum redemptions must be at least one.")
    if changes.get("reward_type") == "none":
        changes["reward_value"] = 0
    if changes.get("reward_type") in {"discount", "membership_days", "credit"} and changes.get("reward_value", 0) < 1:
        raise HTTPException(status_code=422, detail="Configured rewards require a positive reward value.")
    allowed = {"status", "reward_type", "reward_value", "max_redemptions", "expires_at"}
    assignments = [field + "=%s" for field in changes if field in allowed]
    values = [changes[field] for field in changes if field in allowed]
    row = conn.execute(
        "UPDATE kfi_referral_codes SET " + ", ".join(assignments) +
        " WHERE id=%s RETURNING id,code,status,reward_type,reward_value,max_redemptions,redemption_count,expires_at",
        (*values, referral_code_id),
    ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Referral code not found.")
    _admin_audit(conn, admin, "referral.code_updated", "referral_code", str(referral_code_id),
                 {key: str(value) if isinstance(value, datetime) else value for key, value in changes.items()})
    conn.commit()
    return dict(row)


@app.patch("/v1/admin/referral-redemptions/{redemption_id}")
def admin_decide_referral_reward(
    redemption_id: uuid.UUID, request: ReferralRewardDecision,
    admin: UserContext = Depends(require_admin_roles("operations_admin", "finance_admin")),
    conn=Depends(db_connection),
):
    if request.status not in {"rewarded", "rejected"}:
        raise HTTPException(status_code=422, detail="Reward decision must be rewarded or rejected.")
    reference = (request.fulfillment_reference or "").strip()
    if request.status == "rewarded" and (not reference or len(reference) > 180):
        raise HTTPException(status_code=422, detail="A fulfilment reference of 1 to 180 characters is required.")
    if request.review_note and len(request.review_note) > 2000:
        raise HTTPException(status_code=422, detail="Review note cannot exceed 2,000 characters.")
    row = conn.execute(
        """UPDATE kfi_referral_redemptions rr
           SET status=%s, reward_issued_at=CASE WHEN %s='rewarded' THEN NOW() ELSE NULL END,
               reward_issued_by=%s, reward_fulfillment_reference=%s,
               reward_review_note=%s
           FROM kfi_referral_codes rc
           WHERE rr.id=%s AND rr.referral_code_id=rc.id
             AND rr.status='qualified' AND rc.reward_type <> 'none'
           RETURNING rr.id,rr.referral_code_id,rr.referred_user_id,rr.status,
                     rr.reward_issued_at,rr.reward_fulfillment_reference,
                     rr.reward_review_note""",
        (request.status, request.status, admin.id, reference or None,
         request.review_note, redemption_id),
    ).fetchone()
    if not row:
        raise HTTPException(status_code=409, detail="Only qualified referrals with a configured reward can be fulfilled or rejected.")
    _admin_audit(conn, admin, "referral.reward_" + request.status, "referral_redemption",
                 str(redemption_id), {"fulfillment_reference": reference or None,
                                      "review_note": request.review_note})
    conn.commit()
    return dict(row)


@app.post("/v1/account/cancellation-requests", status_code=201)
def request_subscription_cancellation(
    request: CancellationRequestCreate,
    user: UserContext = Depends(current_user), conn=Depends(db_connection),
):
    reason = request.reason.strip()
    if not reason or len(reason) > 2000:
        raise HTTPException(status_code=422, detail="Please provide a reason of 1 to 2,000 characters.")
    subscription = conn.execute(
        """SELECT id, plan, current_period_end FROM kfi_subscriptions
           WHERE user_id=%s AND status='active'
             AND (current_period_end IS NULL OR current_period_end > NOW())
           ORDER BY created_at DESC LIMIT 1""", (user.id,),
    ).fetchone()
    if not subscription:
        raise HTTPException(status_code=404, detail="No active membership is available to cancel.")
    pending = conn.execute(
        """SELECT id FROM kfi_subscription_cancellation_requests
           WHERE subscription_id=%s AND status IN ('requested','approved')""",
        (subscription["id"],),
    ).fetchone()
    if pending:
        raise HTTPException(status_code=409, detail="A cancellation request is already being reviewed.")
    row = conn.execute(
        """INSERT INTO kfi_subscription_cancellation_requests
           (user_id, subscription_id, reason) VALUES (%s,%s,%s)
           RETURNING id, status, created_at""",
        (user.id, subscription["id"], reason),
    ).fetchone()
    _create_notification(conn, user.id, "system", "Cancellation request received",
                         "KFI has received your membership cancellation request. Access remains active while it is reviewed.",
                         "/account", f"cancel-request:{row['id']}")
    conn.commit()
    return dict(row)


@app.post("/v1/account/refund-requests", status_code=201)
def request_payment_refund(
    request: RefundRequestCreate,
    user: UserContext = Depends(current_user), conn=Depends(db_connection),
):
    reason = request.reason.strip()
    if not reason or len(reason) > 2000:
        raise HTTPException(status_code=422, detail="Please provide a reason of 1 to 2,000 characters.")
    payment = conn.execute(
        """SELECT id, status FROM kfi_payment_orders
           WHERE id=%s AND user_id=%s""", (request.payment_order_id, user.id),
    ).fetchone()
    if not payment:
        raise HTTPException(status_code=404, detail="Payment order not found.")
    if payment["status"] != "paid":
        raise HTTPException(status_code=409, detail="Only confirmed paid transactions can be submitted for refund review.")
    # The unique payment_order_id constraint is the concurrency authority:
    # two simultaneous requests cannot create duplicate refund reviews.
    row = conn.execute(
        """INSERT INTO kfi_refund_requests(user_id,payment_order_id,reason)
           VALUES (%s,%s,%s)
           ON CONFLICT (payment_order_id) DO NOTHING
           RETURNING id,status,created_at""",
        (user.id, request.payment_order_id, reason),
    ).fetchone()
    if not row:
        raise HTTPException(status_code=409, detail="A refund request already exists for this payment.")
    conn.commit()
    return dict(row)


@app.get("/v1/admin/cancellation-requests")
def admin_cancellation_requests(
    status: str | None = Query(default=None, max_length=20),
    admin: UserContext = Depends(require_admin_roles("finance_admin","operations_admin","support_admin")),
    conn=Depends(db_connection),
):
    rows = conn.execute(
        """SELECT r.id,r.user_id,r.subscription_id,r.reason,r.status,r.created_at,
                  r.reviewed_at,r.review_note,s.plan,s.current_period_end
           FROM kfi_subscription_cancellation_requests r
           JOIN kfi_subscriptions s ON s.id=r.subscription_id
           WHERE (%s::text IS NULL OR r.status=%s)
           ORDER BY r.created_at DESC LIMIT 300""", (status,status),
    ).fetchall()
    return {"items":[dict(row) for row in rows]}


@app.patch("/v1/admin/cancellation-requests/{request_id}")
def admin_decide_cancellation(
    request_id: uuid.UUID, request: CancellationDecision,
    admin: UserContext = Depends(require_admin_roles("finance_admin","operations_admin")),
    conn=Depends(db_connection),
):
    if request.status not in {"approved","rejected","completed"}:
        raise HTTPException(status_code=422, detail="Status must be approved, rejected or completed.")
    row = conn.execute(
        """UPDATE kfi_subscription_cancellation_requests
           SET status=%s,reviewed_by=%s,reviewed_at=NOW(),review_note=%s,updated_at=NOW()
           WHERE id=%s AND status IN ('requested','approved')
           RETURNING id,subscription_id,user_id,status""",
        (request.status,admin.id,request.review_note,request_id),
    ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Open cancellation request not found.")
    if request.status == "completed":
        conn.execute(
            "UPDATE kfi_subscriptions SET status='cancelled',updated_at=NOW() WHERE id=%s",
            (row["subscription_id"],),
        )
    _admin_audit(conn,admin,"subscription.cancellation_"+request.status,
                 "cancellation_request",str(request_id),{"review_note":request.review_note})
    conn.commit()
    return dict(row)


@app.get("/v1/admin/refund-requests")
def admin_refund_requests(
    status: str | None = Query(default=None, max_length=30),
    admin: UserContext = Depends(require_admin_roles("finance_admin","operations_admin")),
    conn=Depends(db_connection),
):
    rows = conn.execute(
        """SELECT r.id,r.user_id,r.payment_order_id,r.reason,r.status,r.reviewed_at,
                  r.review_note,r.provider_refund_reference,r.created_at,
                  p.tx_ref,p.amount_minor,p.currency,p.provider,p.status AS payment_status
           FROM kfi_refund_requests r JOIN kfi_payment_orders p ON p.id=r.payment_order_id
           WHERE (%s::text IS NULL OR r.status=%s)
           ORDER BY r.created_at DESC LIMIT 300""", (status,status),
    ).fetchall()
    return {"items":[dict(row) for row in rows]}


@app.patch("/v1/admin/refund-requests/{request_id}")
def admin_decide_refund(
    request_id: uuid.UUID, request: RefundDecision,
    admin: UserContext = Depends(require_admin_roles("finance_admin")),
    conn=Depends(db_connection),
):
    if request.status not in {"approved_pending_provider","rejected","completed"}:
        raise HTTPException(status_code=422, detail="Unsupported refund decision.")
    if request.status == "completed" and not (request.provider_refund_reference or "").strip():
        raise HTTPException(status_code=422, detail="A provider refund reference is required to complete a refund.")
    row = conn.execute(
        """UPDATE kfi_refund_requests
           SET status=%s,reviewed_by=%s,reviewed_at=NOW(),review_note=%s,
               provider_refund_reference=COALESCE(%s,provider_refund_reference),updated_at=NOW()
           WHERE id=%s AND status=%s
           RETURNING id,payment_order_id,user_id,status,provider_refund_reference""",
        (request.status,admin.id,request.review_note,request.provider_refund_reference,
         request_id, "approved_pending_provider" if request.status == "completed" else "requested"),
    ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Open refund request not found.")
    if request.status == "completed":
        payment_update = conn.execute(
            """UPDATE kfi_payment_orders SET status='refunded',updated_at=NOW()
               WHERE id=%s AND status='paid' RETURNING id""",
            (row["payment_order_id"],),
        ).fetchone()
        if not payment_update:
            raise HTTPException(status_code=409, detail="The payment is no longer in a refundable paid state.")
        reversed_referral = conn.execute(
            """UPDATE kfi_referral_redemptions SET status='rejected'
               WHERE qualifying_payment_order_id=%s AND status='qualified'
               RETURNING referral_code_id""", (row["payment_order_id"],)
        ).fetchone()
        if reversed_referral:
            conn.execute(
                """UPDATE kfi_referral_codes SET redemption_count=GREATEST(0,redemption_count-1)
                   WHERE id=%s""", (reversed_referral["referral_code_id"],)
            )
    _admin_audit(conn,admin,"payment.refund_"+request.status,
                 "refund_request",str(request_id),
                 {"provider_refund_reference":request.provider_refund_reference,"review_note":request.review_note})
    conn.commit()
    return dict(row)


@app.get("/v1/admin/reconciliation")
def admin_reconciliation(
    limit: int = Query(default=100, ge=1, le=500),
    admin: UserContext = Depends(require_admin_roles("finance_admin")),
    conn=Depends(db_connection),
):
    rows = conn.execute(
        """SELECT r.*,p.tx_ref,p.provider,p.status AS payment_status,p.amount_minor,p.currency
           FROM kfi_payment_reconciliations r
           JOIN kfi_payment_orders p ON p.id=r.payment_order_id
           ORDER BY r.created_at DESC LIMIT %s""", (limit,),
    ).fetchall()
    pending = conn.execute(
        """SELECT COUNT(*) AS total FROM kfi_payment_orders
           WHERE status IN ('paid','pending') AND NOT EXISTS
             (SELECT 1 FROM kfi_payment_reconciliations r
              WHERE r.payment_order_id=kfi_payment_orders.id AND r.result='matched')"""
    ).fetchone()
    return {"items":[dict(row) for row in rows],"unmatched_orders":int(pending["total"] or 0)}


@app.post("/v1/admin/reconciliation", status_code=201)
def record_payment_reconciliation(
    request: PaymentReconciliationCreate,
    admin: UserContext = Depends(require_admin_roles("finance_admin")),
    conn=Depends(db_connection),
):
    if request.statement_amount_minor < 0 or not re.fullmatch(r"[A-Za-z]{3}", request.statement_currency.strip()):
        raise HTTPException(status_code=422, detail="Provide a non-negative amount and a valid three-letter currency code.")
    order = conn.execute(
        "SELECT id,status,amount_minor,currency FROM kfi_payment_orders WHERE id=%s",
        (request.payment_order_id,),
    ).fetchone()
    if not order:
        raise HTTPException(status_code=404, detail="Payment order not found.")
    currency = request.statement_currency.strip().upper()
    result = _payment_reconciliation_result(
        order["status"], order["amount_minor"], order["currency"],
        request.statement_amount_minor, currency,
    )
    row = conn.execute(
        """INSERT INTO kfi_payment_reconciliations
           (payment_order_id,provider_statement_reference,statement_amount_minor,
            statement_currency,result,notes,reconciled_by)
           VALUES (%s,%s,%s,%s,%s,%s,%s) RETURNING *""",
        (request.payment_order_id,request.provider_statement_reference,
         request.statement_amount_minor,currency,result,request.notes,admin.id),
    ).fetchone()
    _admin_audit(conn,admin,"payment.reconciled","payment_order",str(request.payment_order_id),
                 {"result":result,"statement_reference":request.provider_statement_reference})
    conn.commit()
    return dict(row)


@app.get("/v1/admin/analytics")
def admin_commercial_analytics(
    days: int = Query(default=30, ge=7, le=365),
    admin: UserContext = Depends(require_admin_roles("super_admin","finance_admin","operations_admin")),
    conn=Depends(db_connection),
):
    revenue = conn.execute(
        """SELECT date_trunc('day',paid_at)::date AS day,currency,
                  COUNT(*) AS paid_orders,SUM(amount_minor) AS revenue_minor
           FROM kfi_payment_orders WHERE status='paid' AND paid_at >= NOW()-(%s * INTERVAL '1 day')
           GROUP BY 1,2 ORDER BY 1,2""", (days,),
    ).fetchall()
    subscriptions = conn.execute(
        """SELECT plan,status,COUNT(*) AS total FROM kfi_subscriptions
           GROUP BY plan,status ORDER BY plan,status"""
    ).fetchall()
    monthly_revenue = conn.execute(
        """WITH months AS (
               SELECT generate_series(
                   date_trunc('month',NOW()) - INTERVAL '11 months',
                   date_trunc('month',NOW()), INTERVAL '1 month'
               )::date AS month
           ), currencies AS (
               SELECT DISTINCT currency FROM kfi_payment_orders
               WHERE status='paid' AND paid_at >= date_trunc('month',NOW()) - INTERVAL '11 months'
           ), totals AS (
               SELECT date_trunc('month',paid_at)::date AS month,currency,
                      COUNT(*) AS paid_orders,SUM(amount_minor) AS revenue_minor
               FROM kfi_payment_orders
               WHERE status='paid' AND paid_at >= date_trunc('month',NOW()) - INTERVAL '11 months'
               GROUP BY 1,2
           )
           SELECT months.month,currencies.currency,
                  COALESCE(totals.paid_orders,0) AS paid_orders,
                  COALESCE(totals.revenue_minor,0) AS revenue_minor
           FROM months CROSS JOIN currencies
           LEFT JOIN totals ON totals.month=months.month AND totals.currency=currencies.currency
           ORDER BY months.month,currencies.currency"""
    ).fetchall()
    campaigns = conn.execute(
        """SELECT id,name,advertiser,status,placement,impressions,clicks,
                  CASE WHEN impressions>0 THEN ROUND(clicks::numeric/impressions*100,2) ELSE 0 END AS ctr_percent,
                  budget_minor,currency
           FROM kfi_ad_campaigns ORDER BY impressions DESC LIMIT 100"""
    ).fetchall()

    payment_outcomes = conn.execute(
        """SELECT COUNT(*) AS total_orders,
                  COUNT(*) FILTER (WHERE status='paid') AS successful,
                  COUNT(*) FILTER (WHERE status='failed') AS failed,
                  COUNT(*) FILTER (WHERE status='pending') AS pending,
                  COUNT(*) FILTER (WHERE status NOT IN ('paid','failed','pending')) AS other
           FROM kfi_payment_orders
           WHERE created_at >= NOW() - INTERVAL '30 days'"""
    ).fetchone()
    payment_total = int(payment_outcomes["total_orders"] or 0)
    payment_successful = int(payment_outcomes["successful"] or 0)
    payment_failed = int(payment_outcomes["failed"] or 0)
    payment_resolved = payment_successful + payment_failed

    support = conn.execute(
        """SELECT COUNT(*) FILTER (WHERE status IN ('open','in_progress','waiting_customer')) AS outstanding,
                  COUNT(*) FILTER (WHERE status='open') AS open,
                  COUNT(*) FILTER (WHERE status='in_progress') AS in_progress,
                  COUNT(*) FILTER (WHERE status='waiting_customer') AS waiting_customer,
                  COUNT(*) FILTER (WHERE priority IN ('high','urgent')
                                      AND status IN ('open','in_progress','waiting_customer')) AS high_priority
           FROM kfi_support_tickets"""
    ).fetchone()

    fixture_state = conn.execute(
        "SELECT MAX(updated_at) AS last_updated, COUNT(*) AS total FROM kfi_fixtures"
    ).fetchone()
    now_row = conn.execute("SELECT NOW() AS checked_at").fetchone()
    fixture_age_hours = (
        max(0.0, (now_row["checked_at"] - fixture_state["last_updated"]).total_seconds() / 3600)
        if fixture_state["last_updated"] else None
    )
    try:
        freshness_threshold = float(os.getenv("KFI_ADMIN_FIXTURE_FRESHNESS_HOURS", "8"))
        if freshness_threshold <= 0:
            freshness_threshold = 8.0
    except (TypeError, ValueError):
        freshness_threshold = 8.0
    fixture_freshness = {
        "status": "unknown" if fixture_age_hours is None else (
            "fresh" if fixture_age_hours <= freshness_threshold else "stale"
        ),
        "last_updated": fixture_state["last_updated"].isoformat() if fixture_state["last_updated"] else None,
        "age_hours": round(fixture_age_hours, 2) if fixture_age_hours is not None else None,
        "threshold_hours": freshness_threshold,
        "fixture_count": int(fixture_state["total"] or 0),
    }

    provider_table = conn.execute(
        "SELECT to_regclass('public.kfi_provider_runs') IS NOT NULL AS available"
    ).fetchone()["available"]
    provider_runs = []
    if provider_table:
        provider_runs = conn.execute(
            """SELECT DISTINCT ON (provider)
                      provider,operation,status,started_at,finished_at,
                      duration_ms,fixtures_returned,error_summary
               FROM kfi_provider_runs
               WHERE operation='fixture_catalogue'
               ORDER BY provider,started_at DESC LIMIT 30"""
        ).fetchall()

    operation_table = conn.execute(
        "SELECT to_regclass('public.kfi_operation_runs') IS NOT NULL AS available"
    ).fetchone()["available"]
    latest_operations = []
    if operation_table:
        latest_operations = conn.execute(
            """SELECT service,operation,status,started_at,finished_at,
                      duration_ms,records_processed,error_summary
               FROM (
                 SELECT service,operation,status,started_at,finished_at,
                        duration_ms,records_processed,error_summary,
                        ROW_NUMBER() OVER (PARTITION BY operation ORDER BY started_at DESC) AS row_number
                 FROM kfi_operation_runs
                 WHERE operation ILIKE '%prediction%' OR operation ILIKE '%forecast%' OR operation='daily_pipeline'
               ) latest
               WHERE row_number=1
               ORDER BY started_at DESC LIMIT 20"""
        ).fetchall()

    model_rows = conn.execute(
        """SELECT payload->>'calibration_status' AS calibration_status,
                  COUNT(*) AS total,
                  COUNT(*) FILTER (WHERE payload->>'settlement_status' IN ('settled','corrected')
                                    AND payload->>'actual_1x2' IN ('Home','Draw','Away')
                                    AND NULLIF(payload->>'p_home','') IS NOT NULL
                                    AND NULLIF(payload->>'p_draw','') IS NOT NULL
                                    AND NULLIF(payload->>'p_away','') IS NOT NULL) AS scored
           FROM kfi_prediction_ledger GROUP BY 1 ORDER BY 1"""
    ).fetchall()
    scored_metrics = conn.execute(
        """WITH scored AS (
             SELECT payload->>'actual_1x2' AS actual,
                    (payload->>'p_home')::float8 AS ph,
                    (payload->>'p_draw')::float8 AS pd,
                    (payload->>'p_away')::float8 AS pa
             FROM kfi_prediction_ledger
             WHERE payload->>'settlement_status' IN ('settled','corrected')
               AND payload->>'actual_1x2' IN ('Home','Draw','Away')
               AND NULLIF(payload->>'p_home','') IS NOT NULL
               AND NULLIF(payload->>'p_draw','') IS NOT NULL
               AND NULLIF(payload->>'p_away','') IS NOT NULL
           )
           SELECT COUNT(*) AS sample_size,
                  AVG(CASE WHEN (actual='Home' AND ph>=GREATEST(pd,pa))
                                  OR (actual='Draw' AND pd>=GREATEST(ph,pa))
                                  OR (actual='Away' AND pa>=GREATEST(ph,pd))
                           THEN 1.0 ELSE 0.0 END) AS accuracy,
                  AVG(POWER(ph-CASE WHEN actual='Home' THEN 1 ELSE 0 END,2)
                    + POWER(pd-CASE WHEN actual='Draw' THEN 1 ELSE 0 END,2)
                    + POWER(pa-CASE WHEN actual='Away' THEN 1 ELSE 0 END,2)) AS brier
           FROM scored"""
    ).fetchone()

    member_metrics = {
        "available": False, "total": None, "active": None, "suspended": None,
        "new_last_30_days": None, "registrations_daily": [], "registrations_monthly": [],
        "note": "Supabase Auth user metrics are unavailable to this database role.",
    }
    # Supabase Auth is the source of truth for registrations and bans. Use a savepoint
    # so restricted auth-schema permissions do not abort the surrounding read-only request.
    conn.execute("SAVEPOINT admin_auth_metrics")
    try:
        auth_counts = conn.execute(
            """SELECT COUNT(*) AS total,
                      COUNT(*) FILTER (WHERE banned_until IS NULL OR banned_until <= NOW()) AS active,
                      COUNT(*) FILTER (WHERE banned_until > NOW()) AS suspended,
                      COUNT(*) FILTER (WHERE created_at >= NOW()-INTERVAL '30 days') AS new_last_30_days
               FROM auth.users"""
        ).fetchone()
        auth_daily = conn.execute(
            """SELECT created_at::date AS day,COUNT(*) AS registrations
               FROM auth.users WHERE created_at >= NOW()-(%s*INTERVAL '1 day')
               GROUP BY 1 ORDER BY 1""", (days,),
        ).fetchall()
        auth_monthly = conn.execute(
            """SELECT date_trunc('month',created_at)::date AS month,COUNT(*) AS registrations
               FROM auth.users
               WHERE created_at >= date_trunc('month',NOW())-INTERVAL '11 months'
               GROUP BY 1 ORDER BY 1"""
        ).fetchall()
        member_metrics = {
            "available": True, "total": int(auth_counts["total"] or 0),
            "active": int(auth_counts["active"] or 0),
            "suspended": int(auth_counts["suspended"] or 0),
            "new_last_30_days": int(auth_counts["new_last_30_days"] or 0),
            "registrations_daily": [dict(row) for row in auth_daily],
            "registrations_monthly": [dict(row) for row in auth_monthly],
            "note": "Counts are based on Supabase Auth users; active means not currently banned.",
        }
        conn.execute("RELEASE SAVEPOINT admin_auth_metrics")
    except Exception:
        conn.execute("ROLLBACK TO SAVEPOINT admin_auth_metrics")
        conn.execute("RELEASE SAVEPOINT admin_auth_metrics")

    return {
        "days": days,
        "revenue": [dict(row) for row in revenue],
        "monthly_revenue": [dict(row) for row in monthly_revenue],
        "subscriptions": [dict(row) for row in subscriptions],
        "campaigns": [dict(row) for row in campaigns],
        "members": member_metrics,
        "payments": {
            "window_days": 30, "total_orders": payment_total,
            "successful": payment_successful, "failed": payment_failed,
            "pending": int(payment_outcomes["pending"] or 0),
            "other": int(payment_outcomes["other"] or 0),
            "success_rate_pct": round(payment_successful / payment_resolved * 100, 2) if payment_resolved else None,
            "failure_rate_pct": round(payment_failed / payment_resolved * 100, 2) if payment_resolved else None,
            "resolved_orders": payment_resolved,
            "note": "Success and failure rates use resolved paid/failed orders; pending and other states are excluded from the denominator.",
        },
        "fixture_freshness": fixture_freshness,
        "provider_ingestion": {
            "available": bool(provider_table),
            "providers": [
                {**dict(row), "started_at": row["started_at"].isoformat() if row["started_at"] else None,
                 "finished_at": row["finished_at"].isoformat() if row["finished_at"] else None}
                for row in provider_runs
            ],
            "note": "Latest recorded fixture-catalogue attempt per provider. Missing telemetry is not treated as healthy.",
        },
        "prediction_generation": {
            "telemetry_available": bool(operation_table),
            "latest_runs": [
                {**dict(row), "started_at": row["started_at"].isoformat() if row["started_at"] else None,
                 "finished_at": row["finished_at"].isoformat() if row["finished_at"] else None}
                for row in latest_operations
            ],
            "latest_prediction_at": conn.execute(
                """SELECT MAX(NULLIF(payload->>'generated_at_utc','')::timestamptz) AS latest
                   FROM kfi_prediction_ledger"""
            ).fetchone()["latest"],
            "note": "Generation status uses tracked prediction/forecast operations and the latest ledger timestamp.",
        },
        "model_performance": {
            "sample_size": int(scored_metrics["sample_size"] or 0),
            "accuracy": float(scored_metrics["accuracy"]) if scored_metrics["accuracy"] is not None else None,
            "brier_score": float(scored_metrics["brier"]) if scored_metrics["brier"] is not None else None,
            "calibration_status_counts": [dict(row) for row in model_rows],
            "note": "Performance is computed only from settled 1X2 records. Calibration status labels are model metadata, not proof of empirical calibration.",
        },
        "support": {key: int(support[key] or 0) for key in ("outstanding","open","in_progress","waiting_customer","high_priority")},
    }



@app.post("/v1/admin/announcements", status_code=201)
def admin_create_announcement(
    request: AdminAnnouncementCreate,
    admin: UserContext = Depends(require_admin_roles("operations_admin")),
    conn=Depends(db_connection),
):
    title, message = request.title.strip(), request.message.strip()
    if not title or len(title) > 160 or not message or len(message) > 1000:
        raise HTTPException(status_code=422, detail="Title (1-160) and message (1-1,000 characters) are required.")
    recipients = conn.execute(
        """SELECT DISTINCT user_id FROM kfi_subscriptions
           WHERE status='active' AND (current_period_end IS NULL OR current_period_end > NOW())"""
    ).fetchall()
    announcement_id = uuid.uuid4()
    for recipient in recipients:
        _create_notification(
            conn, str(recipient["user_id"]), "system", title, message, "/account",
            f"admin-announcement:{announcement_id}:{recipient['user_id']}", send_email=True,
        )
    _admin_audit(conn,admin,"announcement.published","announcement",str(announcement_id),
                 {"title":title,"recipient_count":len(recipients)})
    conn.commit()
    return {"id":str(announcement_id),"recipient_count":len(recipients),"published":True}


@app.get("/v1/admin/audit-log")
def admin_audit_log(
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0, le=100000),
    action: str | None = Query(default=None, max_length=120),
    entity_type: str | None = Query(default=None, max_length=80),
    actor_user_id: str | None = Query(default=None, max_length=80),
    admin: UserContext = Depends(require_admin_roles("operations_admin", "finance_admin")), conn=Depends(db_connection),
):
    rows = conn.execute(
        """SELECT actor_user_id, action, entity_type, entity_id, details, created_at
           FROM kfi_admin_audit_log
           WHERE (%s::text IS NULL OR action = %s)
             AND (%s::text IS NULL OR entity_type = %s)
             AND (%s::text IS NULL OR actor_user_id::text = %s)
           ORDER BY created_at DESC LIMIT %s OFFSET %s""",
        (action, action, entity_type, entity_type, actor_user_id, actor_user_id, limit, offset),
    ).fetchall()
    return {"items": [dict(row) for row in rows], "limit": limit, "offset": offset}



class WatchlistItemRequest(BaseModel):
    entity_type: str
    entity_key: str
    entity_label: str
    metadata: dict = {}


class SavedPredictionRequest(BaseModel):
    prediction_id: str
    fixture_id: str


class AlertPreferencesRequest(BaseModel):
    match_kickoff: bool | None = None
    match_status: bool | None = None
    prediction_updates: bool | None = None
    settlement_updates: bool | None = None
    in_app_enabled: bool | None = None
    email_enabled: bool | None = None
    quiet_hours_enabled: bool | None = None
    quiet_hours_start: str | None = None
    quiet_hours_end: str | None = None
    timezone: str | None = None


@app.get("/v1/account/watchlist")
def get_watchlist(user: UserContext = Depends(current_user), conn=Depends(db_connection)):
    rows = conn.execute(
        """SELECT id, entity_type, entity_key, entity_label, metadata, created_at, updated_at
           FROM kfi_user_watchlist WHERE user_id = %s
           ORDER BY entity_type, entity_label""",
        (user.id,),
    ).fetchall()
    return {"items": [dict(row) for row in rows], "count": len(rows)}


@app.post("/v1/account/watchlist", status_code=201)
def save_watchlist_item(
    request: WatchlistItemRequest,
    user: UserContext = Depends(current_user),
    conn=Depends(db_connection),
):
    entity_type = request.entity_type.strip().lower()
    entity_key = request.entity_key.strip()
    entity_label = request.entity_label.strip()
    if entity_type not in {"team", "competition"}:
        raise HTTPException(status_code=422, detail="entity_type must be team or competition.")
    if not entity_key or len(entity_key) > 160 or not entity_label or len(entity_label) > 160:
        raise HTTPException(status_code=422, detail="Entity key and label must contain 1 to 160 characters.")
    if len(request.metadata) > 20:
        raise HTTPException(status_code=422, detail="Watchlist metadata may contain at most 20 fields.")
    row = conn.execute(
        """INSERT INTO kfi_user_watchlist
           (user_id, entity_type, entity_key, entity_label, metadata)
           VALUES (%s, %s, %s, %s, %s::jsonb)
           ON CONFLICT (user_id, entity_type, entity_key)
           DO UPDATE SET entity_label = EXCLUDED.entity_label,
                         metadata = EXCLUDED.metadata, updated_at = NOW()
           RETURNING id, entity_type, entity_key, entity_label, metadata, created_at, updated_at""",
        (user.id, entity_type, entity_key, entity_label, json.dumps(request.metadata)),
    ).fetchone()
    conn.commit()
    return dict(row)


@app.delete("/v1/account/watchlist/{entity_type}/{entity_key}")
def delete_watchlist_item(
    entity_type: str, entity_key: str,
    user: UserContext = Depends(current_user), conn=Depends(db_connection),
):
    if entity_type not in {"team", "competition"}:
        raise HTTPException(status_code=422, detail="entity_type must be team or competition.")
    row = conn.execute(
        """DELETE FROM kfi_user_watchlist
           WHERE user_id = %s AND entity_type = %s AND entity_key = %s
           RETURNING id""",
        (user.id, entity_type, entity_key),
    ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Saved item not found.")
    conn.commit()
    return {"deleted": True}


@app.get("/v1/account/alert-preferences")
def get_alert_preferences(user: UserContext = Depends(current_user), conn=Depends(db_connection)):
    row = conn.execute(
        """SELECT match_kickoff, match_status, prediction_updates, settlement_updates,
                  in_app_enabled, email_enabled, quiet_hours_enabled,
                  quiet_hours_start, quiet_hours_end, timezone, updated_at
           FROM kfi_user_alert_preferences WHERE user_id = %s""",
        (user.id,),
    ).fetchone()
    if not row:
        return {
            "match_kickoff": True, "match_status": True, "prediction_updates": True,
            "settlement_updates": True, "in_app_enabled": True, "email_enabled": False,
            "quiet_hours_enabled": False, "quiet_hours_start": None,
            "quiet_hours_end": None, "timezone": "UTC",
        }
    return dict(row)


@app.patch("/v1/account/alert-preferences")
def update_alert_preferences(
    request: AlertPreferencesRequest,
    user: UserContext = Depends(current_user), conn=Depends(db_connection),
):
    changes = request.model_dump(exclude_unset=True)
    allowed = {
        "match_kickoff", "match_status", "prediction_updates", "settlement_updates",
        "in_app_enabled", "email_enabled", "quiet_hours_enabled",
        "quiet_hours_start", "quiet_hours_end", "timezone",
    }
    if not changes or set(changes) - allowed:
        raise HTTPException(status_code=422, detail="Provide at least one supported alert preference.")
    for key in ("quiet_hours_start", "quiet_hours_end"):
        value = changes.get(key)
        if value is not None:
            parsed_time = None
            for time_format in ("%H:%M", "%H:%M:%S"):
                try:
                    parsed_time = datetime.strptime(value, time_format)
                    break
                except ValueError:
                    continue
            if parsed_time is None:
                raise HTTPException(status_code=422, detail=f"{key} must use HH:MM or HH:MM:SS format.")
            changes[key] = parsed_time.strftime("%H:%M")
    if "timezone" in changes and (not changes["timezone"] or len(changes["timezone"]) > 80):
        raise HTTPException(status_code=422, detail="timezone must contain 1 to 80 characters.")
    columns = [
        "match_kickoff", "match_status", "prediction_updates", "settlement_updates",
        "in_app_enabled", "email_enabled", "quiet_hours_enabled",
        "quiet_hours_start", "quiet_hours_end", "timezone",
    ]
    defaults = {
        "match_kickoff": True, "match_status": True, "prediction_updates": True,
        "settlement_updates": True, "in_app_enabled": True, "email_enabled": False,
        "quiet_hours_enabled": False, "quiet_hours_start": None,
        "quiet_hours_end": None, "timezone": "UTC",
    }
    current = conn.execute(
        "SELECT * FROM kfi_user_alert_preferences WHERE user_id = %s",
        (user.id,),
    ).fetchone()
    merged = {key: (current[key] if current else defaults[key]) for key in columns}
    merged.update(changes)
    if merged["quiet_hours_enabled"] and (
        not merged["quiet_hours_start"] or not merged["quiet_hours_end"]
    ):
        raise HTTPException(status_code=422, detail="Quiet hours require both start and end times.")
    if merged["quiet_hours_enabled"] and merged["quiet_hours_start"] == merged["quiet_hours_end"]:
        raise HTTPException(status_code=422, detail="Quiet hours start and end must be different.")
    values = [merged[key] for key in columns]
    row = conn.execute(
        """INSERT INTO kfi_user_alert_preferences
           (user_id, match_kickoff, match_status, prediction_updates, settlement_updates,
            in_app_enabled, email_enabled, quiet_hours_enabled, quiet_hours_start,
            quiet_hours_end, timezone)
           VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
           ON CONFLICT (user_id) DO UPDATE SET
             match_kickoff = EXCLUDED.match_kickoff,
             match_status = EXCLUDED.match_status,
             prediction_updates = EXCLUDED.prediction_updates,
             settlement_updates = EXCLUDED.settlement_updates,
             in_app_enabled = EXCLUDED.in_app_enabled,
             email_enabled = EXCLUDED.email_enabled,
             quiet_hours_enabled = EXCLUDED.quiet_hours_enabled,
             quiet_hours_start = EXCLUDED.quiet_hours_start,
             quiet_hours_end = EXCLUDED.quiet_hours_end,
             timezone = EXCLUDED.timezone, updated_at = NOW()
           RETURNING match_kickoff, match_status, prediction_updates, settlement_updates,
             in_app_enabled, email_enabled, quiet_hours_enabled, quiet_hours_start,
             quiet_hours_end, timezone, updated_at""",
        (user.id, *values),
    ).fetchone()
    conn.commit()
    return dict(row)



@app.get("/v1/account/saved-predictions")
def get_saved_prediction_history(
    limit: int = Query(default=100, ge=1, le=500),
    user: UserContext = Depends(require_service_access("advanced_analysis")),
    conn=Depends(db_connection),
):
    rows = conn.execute(
        """SELECT s.prediction_id, s.fixture_id, s.saved_at, p.payload
           FROM kfi_user_saved_predictions s
           JOIN kfi_prediction_ledger p
             ON p.payload->>'prediction_id' = s.prediction_id
           WHERE s.user_id = %s
           ORDER BY s.saved_at DESC LIMIT %s""",
        (user.id, limit),
    ).fetchall()
    return {
        "items": [
            {**dict(row["payload"]), "saved_at": row["saved_at"],
             "saved_prediction_id": row["prediction_id"]}
            for row in rows
        ],
        "count": len(rows),
    }


@app.post("/v1/account/saved-predictions", status_code=201)
def save_prediction_to_history(
    request: SavedPredictionRequest,
    user: UserContext = Depends(require_service_access("advanced_analysis")),
    conn=Depends(db_connection),
):
    prediction_id = request.prediction_id.strip()
    fixture_id = request.fixture_id.strip()
    if not prediction_id or len(prediction_id) > 200 or not fixture_id or len(fixture_id) > 100:
        raise HTTPException(status_code=422, detail="Valid prediction and fixture identifiers are required.")
    exists = conn.execute(
        """SELECT payload FROM kfi_prediction_ledger
           WHERE payload->>'prediction_id' = %s
             AND payload->>'fixture_id' = %s
           ORDER BY payload->>'generated_at_utc' DESC LIMIT 1""",
        (prediction_id, fixture_id),
    ).fetchone()
    if not exists:
        raise HTTPException(status_code=404, detail="Prediction record not found.")
    row = conn.execute(
        """INSERT INTO kfi_user_saved_predictions(user_id,prediction_id,fixture_id)
           VALUES (%s,%s,%s)
           ON CONFLICT (user_id,prediction_id) DO UPDATE SET fixture_id=EXCLUDED.fixture_id
           RETURNING prediction_id,fixture_id,saved_at""",
        (user.id, prediction_id, fixture_id),
    ).fetchone()
    conn.commit()
    return dict(row)


@app.delete("/v1/account/saved-predictions/{prediction_id}")
def remove_saved_prediction(
    prediction_id: str,
    user: UserContext = Depends(require_service_access("advanced_analysis")),
    conn=Depends(db_connection),
):
    row = conn.execute(
        """DELETE FROM kfi_user_saved_predictions
           WHERE user_id=%s AND prediction_id=%s RETURNING prediction_id""",
        (user.id, prediction_id),
    ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Saved prediction not found.")
    conn.commit()
    return {"deleted": True}


@app.get("/v1/account")
def account(user: UserContext = Depends(current_user), conn=Depends(db_connection)):
    """Return only the authenticated customer's membership and payment history."""
    subscription = conn.execute(
        """SELECT plan, status, currency, amount_minor, current_period_start,
                  current_period_end, created_at
           FROM kfi_subscriptions
           WHERE user_id = %s
           ORDER BY created_at DESC LIMIT 1""",
        (user.id,),
    ).fetchone()
    payments = conn.execute(
        """SELECT id, tx_ref, plan, amount_minor, currency, status, provider,
                  payment_method, created_at, paid_at
           FROM kfi_payment_orders
           WHERE user_id = %s
           ORDER BY created_at DESC LIMIT 50""",
        (user.id,),
    ).fetchall()
    subscriptions = conn.execute(
        """SELECT plan, status, currency, amount_minor, current_period_start,
                  current_period_end, created_at
           FROM kfi_subscriptions
           WHERE user_id = %s
           ORDER BY created_at DESC LIMIT 20""",
        (user.id,),
    ).fetchall()
    return {
        "user_id": user.id,
        "email": user.email,
        "subscription": dict(subscription) if subscription else {"plan": "free", "status": "inactive"},
        "subscriptions": [dict(row) for row in subscriptions],
        "payments": [dict(row) for row in payments],
    }



@app.get("/v1/account/requests")
def account_commercial_requests(user: UserContext = Depends(current_user), conn=Depends(db_connection)):
    """Return only this customer's cancellation and refund request history."""
    cancellations = conn.execute(
        """SELECT id,subscription_id,reason,status,reviewed_at,review_note,created_at
           FROM kfi_subscription_cancellation_requests
           WHERE user_id=%s ORDER BY created_at DESC LIMIT 50""", (user.id,),
    ).fetchall()
    refunds = conn.execute(
        """SELECT r.id,r.payment_order_id,r.reason,r.status,r.reviewed_at,
                  r.review_note,r.provider_refund_reference,r.created_at,
                  p.tx_ref,p.amount_minor,p.currency
           FROM kfi_refund_requests r
           JOIN kfi_payment_orders p ON p.id=r.payment_order_id
           WHERE r.user_id=%s ORDER BY r.created_at DESC LIMIT 50""", (user.id,),
    ).fetchall()
    return {"cancellations":[dict(row) for row in cancellations],
            "refunds":[dict(row) for row in refunds]}


@app.get("/v1/notifications")
def list_my_notifications(
    limit: int = Query(default=50, ge=1, le=100),
    user: UserContext = Depends(current_user), conn=Depends(db_connection),
):
    rows = conn.execute(
        """SELECT id, notification_type, title, message, href, is_read, created_at, read_at
           FROM kfi_notifications WHERE user_id = %s
           ORDER BY created_at DESC LIMIT %s""",
        (user.id, limit),
    ).fetchall()
    unread = conn.execute(
        "SELECT COUNT(*) AS total FROM kfi_notifications WHERE user_id = %s AND is_read = FALSE",
        (user.id,),
    ).fetchone()
    return {"items": [dict(row) for row in rows], "unread_count": int(unread["total"] or 0)}


@app.patch("/v1/notifications/{notification_id}/read")
def mark_notification_read(
    notification_id: uuid.UUID, user: UserContext = Depends(current_user), conn=Depends(db_connection),
):
    row = conn.execute(
        """UPDATE kfi_notifications SET is_read = TRUE, read_at = COALESCE(read_at, NOW())
           WHERE id = %s AND user_id = %s
           RETURNING id, is_read, read_at""",
        (notification_id, user.id),
    ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Notification not found.")
    conn.commit()
    return dict(row)


@app.post("/v1/notifications/read-all")
def mark_all_notifications_read(user: UserContext = Depends(current_user), conn=Depends(db_connection)):
    row = conn.execute(
        """UPDATE kfi_notifications SET is_read = TRUE, read_at = COALESCE(read_at, NOW())
           WHERE user_id = %s AND is_read = FALSE""",
        (user.id,),
    )
    conn.commit()
    return {"updated": row.rowcount}



@app.get("/v1/plans")
def public_plans():
    prices = _json_setting(settings.kfi_plan_prices_kes_json)
    labels = {
        "starter": "Starter",
        "professional": "Professional",
        "vip": "VIP",
    }
    return {"currency": "KES", "payments_enabled": settings.payments_enabled, "items": [
        {"id": key, "name": labels[key], "amount": int(prices[key])}
        for key in labels if key in prices and str(prices[key]).isdigit()
    ]}


class CheckoutRequest(BaseModel):
    plan: str
    customer_name: str | None = None
    phone_number: str | None = None
    referral_code: str | None = None


def _json_setting(raw: str) -> dict:
    try:
        value = json.loads(raw or "{}")
        return value if isinstance(value, dict) else {}
    except (TypeError, ValueError):
        return {}


async def _pesapal_token(client: httpx.AsyncClient) -> str:
    if not settings.pesapal_consumer_key or not settings.pesapal_consumer_secret:
        raise HTTPException(status_code=503, detail="Pesapal merchant credentials are not configured.")
    response = await client.post(
        f"{settings.pesapal_base_url.rstrip('/')}/api/Auth/RequestToken",
        json={
            "consumer_key": settings.pesapal_consumer_key,
            "consumer_secret": settings.pesapal_consumer_secret,
        },
        headers={"Accept": "application/json", "Content-Type": "application/json"},
    )
    body = response.json()
    token = body.get("token")
    if response.status_code >= 400 or not token:
        raise HTTPException(status_code=502, detail="Pesapal authentication failed.")
    return token


@app.post("/v1/payments/checkout")
async def create_checkout(
    request: CheckoutRequest,
    user: UserContext = Depends(current_user),
    conn=Depends(db_connection),
):
    """Create a Pesapal hosted order using a server-controlled KES amount."""
    if not settings.payments_enabled:
        raise HTTPException(status_code=503, detail="Online payments are not enabled yet. KFI memberships can be prepared while merchant onboarding is completed.")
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
    if not user.email:
        raise HTTPException(status_code=400, detail="Your account needs an email address before checkout.")
    if not settings.pesapal_ipn_id:
        raise HTTPException(status_code=503, detail="Pesapal IPN registration is not configured.")

    referral = None
    existing_referral = None
    if request.referral_code and request.referral_code.strip():
        referral = conn.execute(
            """SELECT id,owner_user_id,status,max_redemptions,redemption_count,expires_at
               FROM kfi_referral_codes WHERE UPPER(code)=UPPER(%s) FOR UPDATE""",
            (request.referral_code.strip(),),
        ).fetchone()
        if not referral or referral["status"] != "active":
            raise HTTPException(status_code=422, detail="This referral code is not valid or active.")
        if str(referral["owner_user_id"]) == user.id:
            raise HTTPException(status_code=422, detail="You cannot use your own referral code.")
        if referral["expires_at"] and referral["expires_at"] <= datetime.now(timezone.utc):
            raise HTTPException(status_code=422, detail="This referral code has expired.")
        existing_referral = conn.execute(
            "SELECT id,status FROM kfi_referral_redemptions WHERE referred_user_id=%s",
            (user.id,),
        ).fetchone()
        if existing_referral and existing_referral["status"] != "rejected":
            raise HTTPException(status_code=409, detail="A referral has already been recorded for this account.")
        pending_count = conn.execute(
            "SELECT COUNT(*) AS total FROM kfi_referral_redemptions WHERE referral_code_id=%s AND status='pending'",
            (referral["id"],),
        ).fetchone()["total"]
        if referral["max_redemptions"] is not None and int(referral["redemption_count"]) + int(pending_count) >= int(referral["max_redemptions"]):
            raise HTTPException(status_code=409, detail="This referral code has reached its redemption limit.")

    tx_ref = f"KFI-{uuid.uuid4().hex}"
    order_id = str(uuid.uuid4())
    name_parts = (request.customer_name or "").strip().split()
    first_name = name_parts[0] if name_parts else "KFI"
    last_name = " ".join(name_parts[1:]) if len(name_parts) > 1 else "Customer"
    billing = {
        "email_address": user.email,
        "country_code": "KE",
        "first_name": first_name,
        "last_name": last_name,
    }
    if request.phone_number:
        billing["phone_number"] = request.phone_number.strip()

    conn.execute(
        """INSERT INTO kfi_payment_orders
           (id, user_id, provider, tx_ref, plan, amount_minor, currency, status, created_at, updated_at)
           VALUES (%s, %s, 'pesapal', %s, %s, %s, 'KES', 'pending', NOW(), NOW())""",
        (order_id, user.id, tx_ref, plan, amount * 100),
    )
    if referral and existing_referral:
        conn.execute(
            """UPDATE kfi_referral_redemptions SET referral_code_id=%s,
               qualifying_payment_order_id=%s,status='pending',created_at=NOW()
               WHERE id=%s""",
            (referral["id"],order_id,existing_referral["id"]),
        )
    elif referral:
        conn.execute(
            """INSERT INTO kfi_referral_redemptions
               (referral_code_id,referred_user_id,qualifying_payment_order_id,status)
               VALUES (%s,%s,%s,'pending')""",
            (referral["id"],user.id,order_id),
        )
    conn.commit()

    try:
        async with httpx.AsyncClient(timeout=20) as client:
            token = await _pesapal_token(client)
            response = await client.post(
                f"{settings.pesapal_base_url.rstrip('/')}/api/Transactions/SubmitOrderRequest",
                headers={"Authorization": f"Bearer {token}", "Accept": "application/json",
                         "Content-Type": "application/json"},
                json={
                    "id": tx_ref,
                    "currency": "KES",
                    "amount": amount,
                    "description": f"KFI {plan.title()} membership",
                    "callback_url": f"{settings.web_base_url.rstrip('/')}/payment/return",
                    "cancellation_url": f"{settings.web_base_url.rstrip('/')}/payment/return?cancelled=1",
                    "redirect_mode": "TOP_WINDOW",
                    "notification_id": settings.pesapal_ipn_id,
                    "billing_address": billing,
                },
            )
        body = response.json()
        checkout_url = body.get("redirect_url")
        tracking_id = body.get("order_tracking_id")
        if response.status_code >= 400 or str(body.get("status")) != "200" or not checkout_url or not tracking_id:
            raise HTTPException(status_code=502, detail="Pesapal could not create the payment request.")
        conn.execute(
            """UPDATE kfi_payment_orders
               SET checkout_url = %s, provider_order_tracking_id = %s, updated_at = NOW()
               WHERE id = %s""",
            (checkout_url, str(tracking_id), order_id),
        )
        conn.commit()
        return {"tx_ref": tx_ref, "checkout_url": checkout_url, "currency": "KES",
                "amount": amount, "plan": plan, "provider": "pesapal"}
    except HTTPException:
        conn.rollback()
        conn.execute(
            "UPDATE kfi_payment_orders SET status = 'failed', updated_at = NOW() WHERE id = %s",
            (order_id,),
        )
        conn.execute(
            "UPDATE kfi_referral_redemptions SET status='rejected' WHERE qualifying_payment_order_id=%s AND status='pending'",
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
        conn.execute(
            "UPDATE kfi_referral_redemptions SET status='rejected' WHERE qualifying_payment_order_id=%s AND status='pending'",
            (order_id,),
        )
        conn.commit()
        raise HTTPException(status_code=502, detail="Unable to reach Pesapal.")


@app.get("/v1/payments/{tx_ref}")
def get_payment_status(
    tx_ref: str,
    user: UserContext = Depends(current_user),
    conn=Depends(db_connection),
):
    row = conn.execute(
        """SELECT tx_ref, plan, amount_minor, currency, status, provider,
                  payment_method, created_at, paid_at
           FROM kfi_payment_orders WHERE tx_ref = %s AND user_id = %s""",
        (tx_ref, user.id),
    ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Payment order not found.")
    return dict(row)


def _payment_amount_matches(received_amount, expected_minor_units: int) -> bool:
    """Require the provider's settled amount to equal the server-created order."""
    try:
        received = Decimal(str(received_amount))
        expected = Decimal(int(expected_minor_units)) / Decimal(100)
        return received.is_finite() and received == expected
    except (InvalidOperation, TypeError, ValueError, OverflowError):
        return False

def _payment_can_be_confirmed(valid_provider_result: bool, order_status: str) -> bool:
    """Only a pending order may transition into paid; reversed/failed orders stay terminal."""
    return valid_provider_result and order_status == "pending"


def _payment_reconciliation_result(
    order_status: str,
    order_amount_minor: int,
    order_currency: str,
    statement_amount_minor: int,
    statement_currency: str,
) -> str:
    """Classify a statement row without allowing currency or amount coercion."""
    if order_status != "paid":
        return "order_not_paid"
    if statement_currency != order_currency:
        return "currency_mismatch"
    if statement_amount_minor != order_amount_minor:
        return "amount_mismatch"
    return "matched"


@app.api_route("/v1/webhooks/pesapal", methods=["GET", "POST"])
async def pesapal_ipn(
    request: Request,
    order_tracking_id: str | None = Query(default=None, alias="OrderTrackingId"),
    merchant_reference: str | None = Query(default=None, alias="OrderMerchantReference"),
    notification_type: str | None = Query(default=None, alias="OrderNotificationType"),
    conn=Depends(db_connection),
):
    """Accept Pesapal GET or JSON POST IPNs; verify every event against Pesapal."""
    if request.method == "POST":
        try:
            payload = await request.json()
        except ValueError:
            payload = {}
        if not isinstance(payload, dict):
            payload = {}
        order_tracking_id = order_tracking_id or payload.get("OrderTrackingId")
        merchant_reference = merchant_reference or payload.get("OrderMerchantReference")
        notification_type = notification_type or payload.get("OrderNotificationType")
    notification_type = notification_type or "IPNCHANGE"
    if not order_tracking_id or not merchant_reference:
        raise HTTPException(status_code=422, detail="Pesapal IPN is missing its tracking ID or merchant reference.")
    order_tracking_id = str(order_tracking_id).strip()
    merchant_reference = str(merchant_reference).strip()
    notification_type = str(notification_type).strip()
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            token = await _pesapal_token(client)
            response = await client.get(
                f"{settings.pesapal_base_url.rstrip('/')}/api/Transactions/GetTransactionStatus",
                params={"orderTrackingId": order_tracking_id},
                headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
            )
        verified = response.json()
        if response.status_code >= 400 or str(verified.get("status")) != "200":
            raise HTTPException(status_code=503, detail="Pesapal status verification failed.")
    except (httpx.HTTPError, ValueError):
        raise HTTPException(status_code=503, detail="Unable to verify payment with Pesapal.")

    status_code = str(verified.get("status_code", ""))
    event_id = f"{notification_type}:{order_tracking_id}:{status_code}"
    order = conn.execute(
        """SELECT id, user_id, plan, amount_minor, currency, status, provider_order_tracking_id
           FROM kfi_payment_orders WHERE tx_ref = %s AND provider = 'pesapal' FOR UPDATE""",
        (merchant_reference,),
    ).fetchone()

    inserted = conn.execute(
        """INSERT INTO kfi_payment_events
           (provider, provider_event_id, event_type, payload, processing_status)
           VALUES ('pesapal', %s, %s, %s::jsonb, 'received')
           ON CONFLICT (provider, provider_event_id) DO NOTHING
           RETURNING id""",
        (event_id, notification_type, json.dumps(verified)),
    ).fetchone()
    if not inserted:
        conn.commit()
        return {"orderNotificationType": notification_type,
                "orderTrackingId": order_tracking_id,
                "orderMerchantReference": merchant_reference, "status": 200}
    if not order or str(order["provider_order_tracking_id"]) != str(order_tracking_id):
        conn.execute(
            """UPDATE kfi_payment_events SET processing_status = 'failed', processed_at = NOW()
               WHERE provider = 'pesapal' AND provider_event_id = %s""",
            (event_id,),
        )
        conn.commit()
        return {"orderNotificationType": notification_type,
                "orderTrackingId": order_tracking_id,
                "orderMerchantReference": merchant_reference, "status": 500}

    valid = (
        status_code == "1"
        and str(verified.get("merchant_reference")) == merchant_reference
        and str(verified.get("currency", "")).upper() == order["currency"]
        and _payment_amount_matches(verified.get("amount"), order["amount_minor"])
    )
    if _payment_can_be_confirmed(valid, order["status"]):
        now = datetime.now(timezone.utc)
        period_end = now + timedelta(days=30)
        method_text = str(verified.get("payment_method") or "").lower()
        payment_method = ("mpesa" if "mpesa" in method_text else
                          "card" if any(token in method_text for token in ("visa", "mastercard", "amex", "card"))
                          else "unknown")
        conn.execute(
            """UPDATE kfi_payment_orders SET status = 'paid', provider_transaction_id = %s,
               payment_method = %s, paid_at = NOW(), updated_at = NOW() WHERE id = %s""",
            (str(verified.get("confirmation_code") or ""), payment_method, order["id"]),
        )
        conn.execute(
            """UPDATE kfi_subscriptions SET status = 'inactive', updated_at = NOW()
               WHERE user_id = %s AND status = 'active'""",
            (order["user_id"],),
        )
        _create_notification(
            conn, str(order["user_id"]), "payment_confirmed", "Payment confirmed",
            f"Your {str(order['plan']).title()} membership payment has been confirmed.",
            "/account", f"payment-paid:{order['id']}"
        )
        conn.execute(
            """INSERT INTO kfi_subscriptions
               (user_id, provider, provider_customer_id, plan, status, currency, amount_minor,
                payment_order_id, current_period_start, current_period_end, created_at, updated_at)
               VALUES (%s, 'pesapal', %s, %s, 'active', %s, %s, %s, %s, %s, NOW(), NOW())""",
            (order["user_id"], None, order["plan"], order["currency"],
             order["amount_minor"], order["id"], now, period_end),
        )
        qualified_referral = conn.execute(
            """UPDATE kfi_referral_redemptions SET status='qualified'
               WHERE qualifying_payment_order_id=%s AND status='pending'
               RETURNING referral_code_id""", (order["id"],)
        ).fetchone()
        if qualified_referral:
            conn.execute(
                """UPDATE kfi_referral_codes SET redemption_count=redemption_count+1
                   WHERE id=%s""", (qualified_referral["referral_code_id"],)
            )
        processing_status = "processed"
    elif status_code == "3":
        conn.execute(
            """UPDATE kfi_payment_orders SET status = 'reversed', updated_at = NOW()
               WHERE id = %s AND status IN ('pending', 'paid')""",
            (order["id"],),
        )
        conn.execute(
            """UPDATE kfi_subscriptions SET status = 'inactive', updated_at = NOW()
               WHERE user_id = %s AND provider = 'pesapal'
                 AND payment_order_id = %s AND status = 'active'""",
            (order["user_id"], order["id"]),
        )
        reversed_referral = conn.execute(
            """UPDATE kfi_referral_redemptions SET status='rejected'
               WHERE qualifying_payment_order_id=%s AND status='qualified'
               RETURNING referral_code_id""", (order["id"],)
        ).fetchone()
        if reversed_referral:
            conn.execute(
                """UPDATE kfi_referral_codes SET redemption_count=GREATEST(0,redemption_count-1)
                   WHERE id=%s""", (reversed_referral["referral_code_id"],)
            )
        conn.execute(
            """UPDATE kfi_referral_redemptions SET status='rejected'
               WHERE qualifying_payment_order_id=%s AND status='pending'""", (order["id"],)
        )
        processing_status = "processed"
    elif status_code in {"2", "0"}:
        conn.execute(
            """UPDATE kfi_payment_orders SET status = 'failed', updated_at = NOW()
               WHERE id = %s AND status = 'pending'""",
            (order["id"],),
        )
        conn.execute(
            """UPDATE kfi_referral_redemptions SET status='rejected'
               WHERE qualifying_payment_order_id=%s AND status='pending'""", (order["id"],)
        )
        processing_status = "processed"
    else:
        processing_status = "ignored"

    conn.execute(
        """UPDATE kfi_payment_events SET processing_status = %s, processed_at = NOW()
           WHERE provider = 'pesapal' AND provider_event_id = %s""",
        (processing_status, event_id),
    )
    conn.commit()
    return {"orderNotificationType": notification_type,
            "orderTrackingId": order_tracking_id,
            "orderMerchantReference": merchant_reference, "status": 200}

# Commercial operations extension (migration 004).
class AdvertInvoiceCreate(BaseModel):
    campaign_id: uuid.UUID | None = None
    advertiser: str
    description: str
    amount_minor: int
    currency: str = "KES"
    due_at: datetime | None = None
    notes: str | None = None

class AdvertInvoiceUpdate(BaseModel):
    status: str
    payment_reference: str | None = None
    notes: str | None = None

class CancellationRequestCreate(BaseModel):
    reason: str

class RefundRequestCreate(BaseModel):
    payment_order_id: uuid.UUID
    reason: str

class CancellationDecision(BaseModel):
    status: str
    review_note: str | None = None

class RefundDecision(BaseModel):
    status: str
    review_note: str | None = None
    provider_refund_reference: str | None = None

class PaymentReconciliationCreate(BaseModel):
    payment_order_id: uuid.UUID
    provider_statement_reference: str | None = None
    statement_amount_minor: int
    statement_currency: str
    notes: str | None = None

class AdminAnnouncementCreate(BaseModel):
    title: str
    message: str

class SupportTicketCreate(BaseModel):
    subject: str
    category: str = "general"
    message: str

class SupportMessageCreate(BaseModel):
    message: str

class SupportTicketUpdate(BaseModel):
    status: str | None = None
    priority: str | None = None
    assigned_to: uuid.UUID | None = None

class AdminUserCreate(BaseModel):
    user_id: uuid.UUID
    role: str
    status: str = "active"

class AdminUserUpdate(BaseModel):
    role: str | None = None
    status: str | None = None

class PlatformSettingUpdate(BaseModel):
    setting_value: dict | list | str | int | float | bool | None

def _new_ticket_number():
    return "KFI-SUP-" + datetime.now(timezone.utc).strftime("%y%m%d") + "-" + uuid.uuid4().hex[:6].upper()

@app.post("/v1/support/tickets", status_code=201)
def create_support_ticket(request: SupportTicketCreate, user: UserContext = Depends(current_user), conn=Depends(db_connection)):
    subject, message = request.subject.strip(), request.message.strip()
    if not subject or len(subject)>180 or not message or len(message)>10000:
        raise HTTPException(status_code=422, detail="Subject (max 180) and message (max 10,000) are required.")
    if request.category not in {"general","account","subscription","payment","technical","prediction"}:
        raise HTTPException(status_code=422, detail="Unsupported support category.")
    row=conn.execute("INSERT INTO kfi_support_tickets(ticket_number,user_id,subject,category) VALUES (%s,%s,%s,%s) RETURNING id,ticket_number,status,created_at",
        (_new_ticket_number(),user.id,subject,request.category)).fetchone()
    conn.execute("INSERT INTO kfi_support_messages(ticket_id,author_user_id,author_role,message) VALUES (%s,%s,'customer',%s)",(row["id"],user.id,message))
    conn.commit()
    return dict(row)

@app.get("/v1/support/tickets")
def list_my_support_tickets(user: UserContext = Depends(current_user), conn=Depends(db_connection)):
    rows=conn.execute("SELECT id,ticket_number,subject,category,priority,status,created_at,updated_at FROM kfi_support_tickets WHERE user_id=%s ORDER BY updated_at DESC LIMIT 100",(user.id,)).fetchall()
    return {"items":[dict(r) for r in rows]}

@app.get("/v1/support/tickets/{ticket_id}")
def get_my_support_ticket(ticket_id: uuid.UUID, user: UserContext = Depends(current_user), conn=Depends(db_connection)):
    ticket=conn.execute("SELECT * FROM kfi_support_tickets WHERE id=%s AND user_id=%s",(ticket_id,user.id)).fetchone()
    if not ticket: raise HTTPException(status_code=404,detail="Support ticket not found.")
    messages=conn.execute("SELECT author_role,message,created_at FROM kfi_support_messages WHERE ticket_id=%s ORDER BY created_at",(ticket_id,)).fetchall()
    return {"ticket":dict(ticket),"messages":[dict(r) for r in messages]}

@app.post("/v1/support/tickets/{ticket_id}/messages",status_code=201)
def reply_to_my_support_ticket(ticket_id: uuid.UUID, request: SupportMessageCreate, user: UserContext = Depends(current_user), conn=Depends(db_connection)):
    msg=request.message.strip()
    if not msg or len(msg)>10000: raise HTTPException(status_code=422,detail="Message must contain 1 to 10,000 characters.")
    ticket=conn.execute("SELECT status FROM kfi_support_tickets WHERE id=%s AND user_id=%s FOR UPDATE",(ticket_id,user.id)).fetchone()
    if not ticket: raise HTTPException(status_code=404,detail="Support ticket not found.")
    if ticket["status"]=="closed": raise HTTPException(status_code=409,detail="This ticket is closed.")
    conn.execute("INSERT INTO kfi_support_messages(ticket_id,author_user_id,author_role,message) VALUES (%s,%s,'customer',%s)",(ticket_id,user.id,msg))
    conn.execute("UPDATE kfi_support_tickets SET status='open',updated_at=NOW() WHERE id=%s",(ticket_id,))
    conn.commit()
    return {"sent":True}

def _support_first_response_sla_status(priority: str, created_at: datetime, first_response_at: datetime | None, now: datetime | None = None) -> tuple[datetime, str]:
    """Return the first-response deadline and status using the support priority policy."""
    hours = {"urgent": 1, "high": 4, "normal": 24, "low": 72}.get(priority, 24)
    due_at = created_at + timedelta(hours=hours)
    current = now or datetime.now(timezone.utc)
    if current.tzinfo is None:
        current = current.replace(tzinfo=timezone.utc)
    if first_response_at is not None:
        return due_at, "met" if first_response_at <= due_at else "breached"
    return due_at, "breached" if due_at < current else "pending"


@app.get("/v1/admin/support/tickets")
def admin_support_tickets(status: str | None = Query(default=None,max_length=30), admin: UserContext = Depends(require_admin_roles("support_admin","operations_admin")), conn=Depends(db_connection)):
    rows=conn.execute("""SELECT t.id,t.ticket_number,t.user_id,t.subject,t.category,t.priority,t.status,t.assigned_to,t.created_at,t.updated_at,
      CASE t.priority WHEN 'urgent' THEN t.created_at + INTERVAL '1 hour'
        WHEN 'high' THEN t.created_at + INTERVAL '4 hours'
        WHEN 'normal' THEN t.created_at + INTERVAL '24 hours'
        ELSE t.created_at + INTERVAL '72 hours' END AS first_response_due_at,
      (SELECT MIN(m.created_at) FROM kfi_support_messages m
        WHERE m.ticket_id=t.id AND m.author_role='admin') AS first_response_at
      FROM kfi_support_tickets t
      WHERE (%s::text IS NULL OR t.status=%s)
      ORDER BY CASE t.priority WHEN 'urgent' THEN 0 WHEN 'high' THEN 1 WHEN 'normal' THEN 2 ELSE 3 END,t.updated_at DESC LIMIT 300""",(status,status)).fetchall()
    items=[]
    for row in rows:
        item=dict(row)
        due, sla_status = _support_first_response_sla_status(
            item["priority"], item["created_at"], item.get("first_response_at")
        )
        item["first_response_due_at"] = due
        item["first_response_sla_status"] = sla_status
        items.append(item)
    return {"items":items}

@app.get("/v1/admin/support/tickets/{ticket_id}")
def admin_get_support_ticket(ticket_id: uuid.UUID, admin: UserContext = Depends(require_admin_roles("support_admin","operations_admin")), conn=Depends(db_connection)):
    ticket=conn.execute("SELECT * FROM kfi_support_tickets WHERE id=%s",(ticket_id,)).fetchone()
    if not ticket: raise HTTPException(status_code=404,detail="Support ticket not found.")
    messages=conn.execute("SELECT author_user_id,author_role,message,created_at FROM kfi_support_messages WHERE ticket_id=%s ORDER BY created_at",(ticket_id,)).fetchall()
    return {"ticket":dict(ticket),"messages":[dict(r) for r in messages]}

@app.post("/v1/admin/support/tickets/{ticket_id}/messages",status_code=201)
def admin_reply_support_ticket(ticket_id: uuid.UUID, request: SupportMessageCreate, admin: UserContext = Depends(require_admin_roles("support_admin","operations_admin")), conn=Depends(db_connection)):
    msg=request.message.strip()
    if not msg or len(msg)>10000: raise HTTPException(status_code=422,detail="Message must contain 1 to 10,000 characters.")
    if not conn.execute("SELECT id FROM kfi_support_tickets WHERE id=%s",(ticket_id,)).fetchone(): raise HTTPException(status_code=404,detail="Support ticket not found.")
    conn.execute("INSERT INTO kfi_support_messages(ticket_id,author_user_id,author_role,message) VALUES (%s,%s,'admin',%s)",(ticket_id,admin.id,msg))
    conn.execute("UPDATE kfi_support_tickets SET status='waiting_customer',updated_at=NOW() WHERE id=%s",(ticket_id,))
    ticket_owner = conn.execute("SELECT user_id, ticket_number FROM kfi_support_tickets WHERE id=%s", (ticket_id,)).fetchone()
    _create_notification(
        conn, str(ticket_owner["user_id"]), "support_reply", "New support reply",
        f"KFI Support has replied to ticket {ticket_owner['ticket_number']}.",
        "/account", f"support-reply:{ticket_id}:{uuid.uuid4()}"
    )
    _admin_audit(conn,admin,"support.reply_sent","support_ticket",str(ticket_id),{})
    conn.commit()
    return {"sent":True}

@app.patch("/v1/admin/support/tickets/{ticket_id}")
def admin_update_support_ticket(ticket_id: uuid.UUID, request: SupportTicketUpdate, admin: UserContext = Depends(require_admin_roles("support_admin","operations_admin")), conn=Depends(db_connection)):
    changes=request.model_dump(exclude_unset=True)
    if not changes: raise HTTPException(status_code=422,detail="Provide ticket fields to update.")
    if changes.get("status") not in {None,"open","in_progress","waiting_customer","resolved","closed"}: raise HTTPException(status_code=422,detail="Unsupported ticket status.")
    if changes.get("priority") not in {None,"low","normal","high","urgent"}: raise HTTPException(status_code=422,detail="Unsupported ticket priority.")
    if "assigned_to" in changes and changes["assigned_to"] is not None:
        assignee = conn.execute(
            "SELECT role FROM kfi_admin_users WHERE user_id=%s AND status='active'",
            (changes["assigned_to"],),
        ).fetchone()
        if not assignee or assignee["role"] not in {"super_admin", "operations_admin", "support_admin"}:
            raise HTTPException(status_code=422,detail="Assignee must be an active support, operations or super administrator.")
    sets=[f"{k}=%({k})s" for k in changes]
    if changes.get("status") in {"resolved","closed"}: sets.append("resolved_at=COALESCE(resolved_at,NOW())")
    changes["ticket_id"]=ticket_id
    row=conn.execute(f"UPDATE kfi_support_tickets SET {', '.join(sets)},updated_at=NOW() WHERE id=%(ticket_id)s RETURNING id,status,priority,assigned_to",changes).fetchone()
    if not row: raise HTTPException(status_code=404,detail="Support ticket not found.")
    _admin_audit(conn,admin,"support.ticket_updated","support_ticket",str(ticket_id),changes)
    conn.commit()
    return dict(row)

@app.get("/v1/admin/advertiser-invoices")
def admin_advertiser_invoices(admin: UserContext = Depends(require_admin_roles("finance_admin","operations_admin")), conn=Depends(db_connection)):
    rows=conn.execute("SELECT * FROM kfi_advertiser_invoices ORDER BY created_at DESC LIMIT 500").fetchall()
    return {"items":[dict(r) for r in rows]}

@app.post("/v1/admin/advertiser-invoices",status_code=201)
def create_advertiser_invoice(request: AdvertInvoiceCreate, admin: UserContext = Depends(require_admin_roles("finance_admin","operations_admin")), conn=Depends(db_connection)):
    advertiser,description=request.advertiser.strip(),request.description.strip()
    if not advertiser or not description or request.amount_minor<=0: raise HTTPException(status_code=422,detail="Advertiser, description and positive amount are required.")
    if request.currency not in {"KES","USD","ETB"}: raise HTTPException(status_code=422,detail="Unsupported currency.")
    if request.campaign_id and not conn.execute("SELECT id FROM kfi_ad_campaigns WHERE id=%s",(request.campaign_id,)).fetchone(): raise HTTPException(status_code=404,detail="Linked campaign not found.")
    number="KFI-INV-"+datetime.now(timezone.utc).strftime("%Y%m")+"-"+uuid.uuid4().hex[:6].upper()
    row=conn.execute("""INSERT INTO kfi_advertiser_invoices(invoice_number,campaign_id,advertiser,description,amount_minor,currency,due_at,notes,created_by)
      VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING *""",(number,request.campaign_id,advertiser,description,request.amount_minor,request.currency,request.due_at,request.notes,admin.id)).fetchone()
    _admin_audit(conn,admin,"advertiser.invoice_created","advertiser_invoice",str(row["id"]),{"invoice_number":number})
    conn.commit()
    return dict(row)

def _advertiser_invoice_transition_allowed(current_status: str, next_status: str) -> bool:
    """Keep paid and void invoices terminal; enforce the billing lifecycle."""
    transitions = {
        "draft": {"draft", "issued", "void"},
        "issued": {"issued", "paid", "overdue", "void"},
        "overdue": {"overdue", "paid", "void"},
        "paid": {"paid"},
        "void": {"void"},
    }
    return next_status in transitions.get(current_status, set())


@app.patch("/v1/admin/advertiser-invoices/{invoice_id}")
def update_advertiser_invoice(invoice_id: uuid.UUID, request: AdvertInvoiceUpdate, admin: UserContext = Depends(require_admin_roles("finance_admin","operations_admin")), conn=Depends(db_connection)):
    if request.status not in {"draft","issued","paid","void","overdue"}:
        raise HTTPException(status_code=422,detail="Unsupported invoice status.")
    if request.status=="paid" and not (request.payment_reference or "").strip():
        raise HTTPException(status_code=422,detail="Verified payment reference is required.")
    current = conn.execute(
        "SELECT status FROM kfi_advertiser_invoices WHERE id=%s FOR UPDATE",
        (invoice_id,),
    ).fetchone()
    if not current:
        raise HTTPException(status_code=404,detail="Advertiser invoice not found.")
    if not _advertiser_invoice_transition_allowed(current["status"], request.status):
        raise HTTPException(status_code=409,detail=f"Invoice cannot transition from {current['status']} to {request.status}.")
    row=conn.execute("""UPDATE kfi_advertiser_invoices SET status=%s,
      issued_at=CASE WHEN %s='issued' THEN COALESCE(issued_at,NOW()) ELSE issued_at END,
      paid_at=CASE WHEN %s='paid' THEN COALESCE(paid_at,NOW()) ELSE paid_at END,
      payment_reference=COALESCE(%s,payment_reference),notes=COALESCE(%s,notes),updated_at=NOW()
      WHERE id=%s RETURNING *""",(request.status,request.status,request.status,request.payment_reference,request.notes,invoice_id)).fetchone()
    if not row: raise HTTPException(status_code=404,detail="Advertiser invoice not found.")
    _admin_audit(conn,admin,"advertiser.invoice_updated","advertiser_invoice",str(invoice_id),{"from_status":current["status"],"status":request.status})
    conn.commit()
    return dict(row)

@app.get("/v1/admin/revenue")
def admin_revenue(admin: UserContext = Depends(require_admin_roles("finance_admin","operations_admin")), conn=Depends(db_connection)):
    subs=conn.execute("""SELECT currency,COUNT(*) FILTER(WHERE status='paid') AS paid_orders,COALESCE(SUM(amount_minor) FILTER(WHERE status='paid'),0) AS paid_minor,
      COUNT(*) FILTER(WHERE status='pending') AS pending_orders FROM kfi_payment_orders GROUP BY currency ORDER BY currency""").fetchall()
    ads=conn.execute("""SELECT currency,COUNT(*) FILTER(WHERE status='paid') AS paid_invoices,COALESCE(SUM(amount_minor) FILTER(WHERE status='paid'),0) AS paid_minor,
      COUNT(*) FILTER(WHERE status IN ('draft','issued','overdue')) AS outstanding_invoices,COALESCE(SUM(amount_minor) FILTER(WHERE status IN ('issued','overdue')),0) AS outstanding_minor
      FROM kfi_advertiser_invoices GROUP BY currency ORDER BY currency""").fetchall()
    monthly=conn.execute("""SELECT date_trunc('month',paid_at)::date AS month,currency,SUM(amount_minor) AS paid_minor,COUNT(*) AS transactions
      FROM kfi_payment_orders WHERE status='paid' AND paid_at IS NOT NULL GROUP BY 1,2 ORDER BY 1 DESC,currency LIMIT 36""").fetchall()
    return {"subscriptions":[dict(r) for r in subs],"advertising":[dict(r) for r in ads],"monthly_subscriptions":[dict(r) for r in monthly],
      "note":"Revenue is separated by currency; amounts are not converted or combined. Advertising revenue counts only invoices marked paid after reconciliation."}

@app.get("/v1/admin/users")
def list_admin_users(admin: UserContext = Depends(require_admin_roles("super_admin")), conn=Depends(db_connection)):
    rows=conn.execute("SELECT user_id,role,status,created_at,created_by FROM kfi_admin_users ORDER BY created_at DESC").fetchall()
    return {"items":[dict(r) for r in rows]}

@app.post("/v1/admin/users",status_code=201)
def provision_admin_user(request: AdminUserCreate, admin: UserContext = Depends(require_admin_roles("super_admin")), conn=Depends(db_connection)):
    if request.role not in {"operations_admin","finance_admin","content_admin","support_admin"}:
        raise HTTPException(status_code=422,detail="Only scoped admin roles can be provisioned here; super-admin bootstrap remains manual.")
    if request.status!="active": raise HTTPException(status_code=422,detail="New administrator accounts must be active.")
    row=conn.execute("""INSERT INTO kfi_admin_users(user_id,role,status,created_by) VALUES (%s,%s,'active',%s)
      ON CONFLICT(user_id) DO NOTHING RETURNING user_id,role,status,created_at""",(request.user_id,request.role,admin.id)).fetchone()
    if not row: raise HTTPException(status_code=409,detail="User already exists in the administrator registry.")
    _admin_audit(conn,admin,"admin.user_provisioned","admin_user",str(request.user_id),{"role":request.role})
    conn.commit()
    return dict(row)

@app.patch("/v1/admin/users/{user_id}")
def update_admin_user(user_id: uuid.UUID, request: AdminUserUpdate, admin: UserContext = Depends(require_admin_roles("super_admin")), conn=Depends(db_connection)):
    changes=request.model_dump(exclude_unset=True)
    if not changes or set(changes)-{"role","status"}: raise HTTPException(status_code=422,detail="Provide a supported role or status.")
    if changes.get("role") not in {None,"operations_admin","finance_admin","content_admin","support_admin"}: raise HTTPException(status_code=422,detail="Super-admin changes remain manual.")
    if changes.get("status") not in {None,"active","suspended"}: raise HTTPException(status_code=422,detail="Unsupported administrator status.")
    if str(user_id)==admin.id and changes.get("status")=="suspended": raise HTTPException(status_code=409,detail="You cannot suspend your own admin account.")
    sets=[f"{k}=%({k})s" for k in changes]; changes["user_id"]=user_id
    row=conn.execute(f"UPDATE kfi_admin_users SET {', '.join(sets)} WHERE user_id=%(user_id)s RETURNING user_id,role,status",changes).fetchone()
    if not row: raise HTTPException(status_code=404,detail="Administrator account not found.")
    _admin_audit(conn,admin,"admin.user_updated","admin_user",str(user_id),changes); conn.commit()
    return dict(row)

@app.get("/v1/admin/settings")
def get_platform_settings(admin: UserContext = Depends(require_admin_roles("super_admin","operations_admin")), conn=Depends(db_connection)):
    rows=conn.execute("SELECT setting_key,setting_value,description,updated_at FROM kfi_platform_settings WHERE is_sensitive=FALSE ORDER BY setting_key").fetchall()
    return {"items":[dict(r) for r in rows]}

@app.patch("/v1/admin/settings/{setting_key}")
def update_platform_setting(setting_key: str, request: PlatformSettingUpdate, admin: UserContext = Depends(require_admin_roles("super_admin")), conn=Depends(db_connection)):
    allowed={"maintenance_mode","support_contact","advertising_enabled","default_currency"}
    if setting_key not in allowed: raise HTTPException(status_code=404,detail="Setting not found or not editable.")
    value=request.setting_value
    if setting_key=="default_currency" and value not in {"KES","USD","ETB"}: raise HTTPException(status_code=422,detail="Unsupported currency.")
    if setting_key in {"maintenance_mode","advertising_enabled"} and not isinstance(value,bool): raise HTTPException(status_code=422,detail="Boolean value required.")
    if setting_key=="support_contact" and (not isinstance(value,dict) or set(value)-{"email","url"}): raise HTTPException(status_code=422,detail="Only email and URL fields are accepted.")
    row=conn.execute("UPDATE kfi_platform_settings SET setting_value=%s::jsonb,updated_by=%s,updated_at=NOW() WHERE setting_key=%s RETURNING setting_key,setting_value,updated_at",
      (json.dumps(value),admin.id,setting_key)).fetchone()
    if not row: raise HTTPException(status_code=404,detail="Setting not found.")
    _admin_audit(conn,admin,"platform.setting_updated","platform_setting",setting_key,{"value":value}); conn.commit()
    return dict(row)


@app.get("/ready")
def readiness(conn=Depends(db_connection)):
    """Readiness probe: verify PostgreSQL and the schema required by API workflows."""
    conn.execute("SELECT 1").fetchone()
    required_tables = [
        # Core football data and prediction services.
        "kfi_fixtures", "kfi_prediction_ledger", "kfi_fixture_adjudications",
        # Membership, checkout, payment verification and reconciliation.
        "kfi_subscriptions", "kfi_payment_orders", "kfi_payment_events",
        "kfi_payment_reconciliations", "kfi_api_keys",
        "kfi_subscription_cancellation_requests", "kfi_refund_requests",
        # Administration, service controls, advertising and customer support.
        "kfi_admin_users", "kfi_admin_audit_log", "kfi_service_catalog",
        "kfi_ad_campaigns", "kfi_ad_events", "kfi_advertiser_invoices",
        "kfi_support_tickets", "kfi_support_messages", "kfi_platform_settings",
        # Notifications, email delivery, marketing consent and referrals.
        "kfi_notifications", "kfi_email_outbox",
        "kfi_marketing_campaigns", "kfi_marketing_events",
        "kfi_marketing_preferences", "kfi_marketing_unsubscribe_tokens",
        "kfi_marketing_consent_events", "kfi_referral_codes",
        "kfi_referral_redemptions",
        # Customer watchlists, alert preferences, deduplication and deferred delivery.
        "kfi_user_watchlist", "kfi_user_alert_preferences",
        "kfi_fixture_alert_state", "kfi_user_prediction_alert_state",
        "kfi_pending_alerts", "kfi_user_kickoff_alert_state",
        # Subscriber saved-prediction history.
        "kfi_user_saved_predictions",
        # Persistent model registry, experiment evidence and governance audit.
        "kfi_data_provenance", "kfi_feature_snapshots", "kfi_model_experiments",
        "kfi_model_registry", "kfi_model_registry_audit", "kfi_model_comparisons",
        "kfi_model_artifacts", "kfi_model_serving_audit", "kfi_model_serving_pointers",
        # Migration 025: operator-approved GPT team identity aliases.
        "kfi_ai_team_aliases",
    ]
    rows = conn.execute(
        """SELECT table_name FROM information_schema.tables
           WHERE table_schema = 'public' AND table_name = ANY(%s)""",
        (required_tables,),
    ).fetchall()
    present_tables = {
        row["table_name"] if isinstance(row, dict) else row[0]
        for row in rows
    }
    missing_tables = sorted(set(required_tables) - present_tables)
    if missing_tables:
        raise HTTPException(
            status_code=503,
            detail={
                "message": "Database is reachable, but required KFI tables are missing. Apply the outstanding migrations and run the fixture/prediction bootstrap.",
                "missing_tables": missing_tables,
            },
        )

    auth_configured = bool(settings.supabase_url and settings.supabase_anon_key)
    if not auth_configured:
        raise HTTPException(
            status_code=503,
            detail="Authentication is not configured; set the Supabase URL and anon key before declaring the API ready.",
        )
    pesapal_configured = bool(
        settings.pesapal_consumer_key and settings.pesapal_consumer_secret and settings.pesapal_ipn_id
    )
    return {
        "status": "ready",
        "service": "kfi-api",
        "version": settings.app_version,
        "checks": {
            "database": "ok",
            "database_schema": "ok",
            "authentication": "configured" if auth_configured else "not_configured",
            "payments": ("configured" if pesapal_configured else "not_configured") if settings.payments_enabled else "disabled",
        },
        "required_tables": len(required_tables),
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
    }


# Persistent model registry governance. These routes never change the forecast engine.
class ModelRegistryCreate(BaseModel):
    model_name: str
    model_version: str
    market: str
    experiment_id: str | None = None
    calibration_status: str = "not_evaluated"


class ModelRegistryTransition(BaseModel):
    next_state: str
    reason: str
    calibration_status: str | None = None
    evidence_experiment_id: str | None = None
    comparison_id: str | None = None


class ModelComparisonRequest(BaseModel):
    champion_experiment_id: str
    challenger_experiment_id: str
    minimum_test_n: int = 100
    minimum_brier_improvement: float = 0.0
    maximum_log_loss_regression: float = 0.0


class ModelRollbackRequest(BaseModel):
    target_model_name: str
    target_model_version: str
    comparison_id: str
    reason: str


class AITeamAliasCreate(BaseModel):
    alias_name: str
    team_identity_key: str


class ModelArtifactCreate(BaseModel):
    experiment_id: str
    artifact_format: str = "onnx"
    artifact_base64: str
    sha256: str
    input_schema: dict = {}
    output_schema: dict = {}


class ModelServingActivate(BaseModel):
    artifact_id: str
    reason: str


class ModelServingTrafficApproval(BaseModel):
    enabled: bool
    reason: str
    comparison_id: str | None = None
    runtime_parity_passed: bool = False
    fallback_test_passed: bool = False
    rollback_test_passed: bool = False
    staging_release_id: str | None = None
    evidence_report_sha256: str | None = None



def validate_onnx_serving_contract(
    market: str,
    input_schema: dict,
    output_schema: dict,
    graph_inputs: list[str],
    graph_outputs: list[str],
) -> None:
    """Fail closed unless the ONNX graph implements the exact KFI serving contract."""
    from src.kfi.feature_store import EXPECTED_FEATURES

    labels = {
        "1x2": ["home", "draw", "away"],
        "totals": ["over_2_5", "under_2_5"],
        "btts": ["yes", "no"],
    }.get(market)
    if not labels:
        raise HTTPException(status_code=422, detail="Unsupported ONNX market.")
    if not isinstance(input_schema, dict) or not isinstance(output_schema, dict):
        raise HTTPException(status_code=422, detail="Input and output schemas must be objects.")
    if input_schema.get("feature_set") != "kfi_match_context" or str(
        input_schema.get("feature_set_version")
    ) != "1.0.0":
        raise HTTPException(status_code=422, detail="Unsupported KFI feature-set contract.")
    features = input_schema.get("features")
    if features != list(EXPECTED_FEATURES):
        raise HTTPException(status_code=422, detail="Input features must exactly match the versioned KFI feature contract.")
    imputation_values = input_schema.get("imputation_values")
    if not isinstance(imputation_values, dict) or set(imputation_values) != set(EXPECTED_FEATURES):
        raise HTTPException(status_code=422, detail="A finite, explicit imputation value is required for every feature.")
    try:
        if any(not math.isfinite(float(imputation_values[name])) for name in EXPECTED_FEATURES):
            raise ValueError("non-finite imputation")
    except (TypeError, ValueError) as exc:
        raise HTTPException(status_code=422, detail="Feature imputation values must all be finite numbers.") from exc
    if input_schema.get("preprocessing") != "median_imputer_standard_scaler_logistic_regression":
        raise HTTPException(status_code=422, detail="Unsupported ONNX preprocessing contract.")
    if len(graph_inputs) != 1 or input_schema.get("input_name") not in graph_inputs:
        raise HTTPException(status_code=422, detail="input_name must identify the ONNX graph's single input tensor.")
    if output_schema.get("output_name") not in graph_outputs:
        raise HTTPException(status_code=422, detail="output_name must identify an ONNX graph output tensor.")
    if output_schema.get("labels") != labels:
        raise HTTPException(status_code=422, detail="Output labels/order do not match the requested market contract.")


@app.post("/v1/admin/models/{model_name}/{model_version}/{market}/artifacts", status_code=201)
def stage_model_artifact(
    model_name: str, model_version: str, market: str,
    request: ModelArtifactCreate,
    admin: UserContext = Depends(require_admin_roles("super_admin")),
    conn=Depends(db_connection),
):
    """Validate and immutably stage an ONNX artifact; staging never activates serving."""
    market = market.strip().lower()
    reason = "Artifact passed SHA-256, ONNX graph and KFI market-contract validation; staged for shadow inference."
    if request.artifact_format != "onnx":
        raise HTTPException(status_code=422, detail="Only ONNX artifacts are accepted.")
    if len(request.sha256) != 64 or any(ch not in "0123456789abcdef" for ch in request.sha256.lower()):
        raise HTTPException(status_code=422, detail="sha256 must be a 64-character hexadecimal digest.")
    if not isinstance(request.input_schema, dict) or not isinstance(request.output_schema, dict):
        raise HTTPException(status_code=422, detail="Input and output schemas must be JSON objects.")
    try:
        artifact_bytes = base64.b64decode(request.artifact_base64, validate=True)
    except (ValueError, TypeError) as exc:
        raise HTTPException(status_code=422, detail="artifact_base64 is not valid base64.") from exc
    if not artifact_bytes or len(artifact_bytes) > 20 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Artifact must be between 1 byte and 20 MiB.")
    actual_hash = hashlib.sha256(artifact_bytes).hexdigest()
    if actual_hash != request.sha256.lower():
        raise HTTPException(status_code=422, detail="Artifact SHA-256 does not match the uploaded bytes.")
    try:
        import onnx
        model = onnx.load_model_from_string(artifact_bytes)
        onnx.checker.check_model(model)
    except ImportError as exc:
        raise HTTPException(status_code=503, detail="ONNX validation runtime is not installed on this API instance.") from exc
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"ONNX graph validation failed: {type(exc).__name__}.") from exc

    graph_inputs = [item.name for item in model.graph.input]
    graph_outputs = [item.name for item in model.graph.output]
    validate_onnx_serving_contract(
        market, request.input_schema, request.output_schema, graph_inputs, graph_outputs
    )

    registry = conn.execute(
        """SELECT state, experiment_id FROM kfi_model_registry
           WHERE model_name=%s AND model_version=%s AND market=%s FOR UPDATE""",
        (model_name, model_version, market),
    ).fetchone()
    if not registry:
        raise HTTPException(status_code=404, detail="Model registry version was not found.")
    if registry["state"] not in {"candidate", "approved"}:
        raise HTTPException(status_code=409, detail="Artifacts may only be staged for candidate or approved registry versions.")
    if not registry["experiment_id"] or registry["experiment_id"] != request.experiment_id:
        raise HTTPException(status_code=409, detail="Artifact experiment must match the registry version's linked experiment.")
    experiment = conn.execute(
        """SELECT status, market, model_name, model_version
           FROM kfi_model_experiments WHERE experiment_id=%s""",
        (request.experiment_id,),
    ).fetchone()
    if not experiment or experiment["status"] != "completed":
        raise HTTPException(status_code=409, detail="Artifact requires a completed persisted experiment.")
    if (experiment["market"], experiment["model_name"], experiment["model_version"]) != (market, model_name, model_version):
        raise HTTPException(status_code=409, detail="Artifact identity does not match its experiment.")
    existing_artifact = conn.execute(
        """SELECT artifact_id,artifact_sha256,artifact_size_bytes,validation_status,
                  input_schema,output_schema
           FROM kfi_model_artifacts
           WHERE model_name=%s AND model_version=%s AND market=%s AND artifact_sha256=%s""",
        (model_name, model_version, market, actual_hash),
    ).fetchone()
    if existing_artifact:
        if (existing_artifact["input_schema"] != request.input_schema
                or existing_artifact["output_schema"] != request.output_schema):
            raise HTTPException(status_code=409, detail="This artifact digest is already registered with a different serving schema.")
        if existing_artifact["validation_status"] != "validated":
            raise HTTPException(status_code=409, detail="This artifact digest was previously revoked.")
        return {
            "artifact_id": str(existing_artifact["artifact_id"]),
            "market": market, "model_name": model_name, "model_version": model_version,
            "sha256": actual_hash, "size_bytes": int(existing_artifact["artifact_size_bytes"]),
            "validation_status": "validated", "already_staged": True,
            "serving_activated": False,
        }

    artifact_id = str(uuid.uuid4())
    report = {
        "sha256_verified": True,
        "onnx_checker": "passed",
        "graph_inputs": graph_inputs,
        "graph_outputs": graph_outputs,
        "ir_version": int(model.ir_version),
        "opset_imports": [{"domain": item.domain, "version": int(item.version)} for item in model.opset_import],
        "serving_activated": False,
    }
    try:
        conn.execute(
            """INSERT INTO kfi_model_artifacts
               (artifact_id,model_name,model_version,market,experiment_id,artifact_format,
                artifact_sha256,artifact_size_bytes,artifact_bytes,input_schema,output_schema,
                validation_status,validation_report,created_by)
               VALUES (%s,%s,%s,%s,%s,'onnx',%s,%s,%s,%s::jsonb,%s::jsonb,
                       'validated',%s::jsonb,%s)""",
            (artifact_id,model_name,model_version,market,request.experiment_id,actual_hash,
             len(artifact_bytes),artifact_bytes,json.dumps(request.input_schema),
             json.dumps(request.output_schema),json.dumps(report),admin.id),
        )
    except psycopg.errors.UniqueViolation as exc:
        conn.rollback()
        raise HTTPException(status_code=409, detail="This exact artifact digest is already registered for the model version.") from exc
    conn.execute(
        """INSERT INTO kfi_model_serving_audit
           (market,next_artifact_id,action,actor,reason,details)
           VALUES (%s,%s,'staged',%s,%s,%s::jsonb)""",
        (market,artifact_id,admin.id,reason,json.dumps(report)),
    )
    _admin_audit(conn,admin,"model.artifact_staged","model_artifact",artifact_id,
                 {"market":market,"model_name":model_name,"model_version":model_version,
                  "experiment_id":request.experiment_id,"sha256":actual_hash,
                  "serving_activated":False})
    conn.commit()
    return {"artifact_id":artifact_id,"market":market,"model_name":model_name,
            "model_version":model_version,"sha256":actual_hash,
            "size_bytes":len(artifact_bytes),"validation_status":"validated",
            "serving_activated":False,"validation_report":report}


@app.get("/v1/admin/models/{model_name}/{model_version}/{market}/artifacts")
def list_model_artifacts(
    model_name: str, model_version: str, market: str,
    admin: UserContext = Depends(require_admin_roles("super_admin","operations_admin")),
    conn=Depends(db_connection),
):
    rows = conn.execute(
        """SELECT artifact_id,experiment_id,artifact_format,artifact_sha256,
                  artifact_size_bytes,validation_status,validation_report,created_by,created_at
           FROM kfi_model_artifacts
           WHERE model_name=%s AND model_version=%s AND market=%s
           ORDER BY created_at DESC LIMIT 50""",
        (model_name,model_version,market.lower()),
    ).fetchall()
    return {"items":[dict(row) for row in rows],"serving_activated":False}


@app.post("/v1/admin/model-serving/{market}/activate", status_code=200)
def activate_model_serving_pointer(
    market: str,
    request: ModelServingActivate,
    admin: UserContext = Depends(require_admin_roles("super_admin")),
    conn=Depends(db_connection),
):
    """Select a governed artifact for shadow inference only; never enables production traffic."""
    market = market.strip().lower()
    reason = request.reason.strip()
    if market not in {"1x2", "totals", "btts"}:
        raise HTTPException(status_code=422, detail="Unsupported model serving market.")
    if not reason or len(reason) > 1000:
        raise HTTPException(status_code=422, detail="A concise serving activation reason is required.")
    try:
        artifact_id = str(uuid.UUID(request.artifact_id))
    except (TypeError, ValueError, AttributeError) as exc:
        raise HTTPException(status_code=422, detail="artifact_id must be a valid UUID.") from exc

    row = conn.execute(
        """SELECT a.artifact_id, a.model_name, a.model_version, a.market,
                  a.experiment_id AS artifact_experiment_id, a.artifact_sha256,
                  a.artifact_bytes, a.input_schema, a.output_schema,
                  a.validation_status, r.model_name AS registry_model_name,
                  r.model_version AS registry_model_version,
                  r.market AS registry_market, r.experiment_id AS registry_experiment_id,
                  r.state AS registry_state, r.calibration_status,
                  e.status AS experiment_status
           FROM kfi_model_artifacts a
           JOIN kfi_model_registry r
             ON r.model_name=a.model_name AND r.model_version=a.model_version
            AND r.market=a.market
           JOIN kfi_model_experiments e ON e.experiment_id=a.experiment_id
           WHERE a.artifact_id=%s AND a.market=%s
           FOR UPDATE OF r""",
        (artifact_id, market),
    ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Validated model artifact was not found for this market.")
    pointer = {
        "pointer_market": market,
        "pointer_model_name": row["model_name"],
        "pointer_model_version": row["model_version"],
        "artifact_id": row["artifact_id"],
        "artifact_sha256": row["artifact_sha256"],
        "artifact_bytes": row["artifact_bytes"],
        "artifact_model_name": row["model_name"],
        "artifact_model_version": row["model_version"],
        "artifact_market": row["market"],
        "artifact_experiment_id": row["artifact_experiment_id"],
        "validation_status": row["validation_status"],
        "registry_model_name": row["registry_model_name"],
        "registry_model_version": row["registry_model_version"],
        "registry_market": row["registry_market"],
        "registry_experiment_id": row["registry_experiment_id"],
        "registry_state": row["registry_state"],
        "calibration_status": row["calibration_status"],
        "experiment_status": row["experiment_status"],
        "input_schema": row["input_schema"],
        "output_schema": row["output_schema"],
    }
    readiness = assess_model_serving_pointer(pointer)
    if not readiness.get("shadow_inference_ready"):
        raise HTTPException(
            status_code=409,
            detail={"message": "Artifact is not ready for shadow inference.", "diagnostics": readiness},
        )

    try:
        from src.kfi.onnx_serving import run_onnx_1x2, run_onnx_binary
        features = row["input_schema"]["imputation_values"]
        if market == "1x2":
            smoke = run_onnx_1x2(
                bytes(row["artifact_bytes"]), row["artifact_sha256"],
                features, row["input_schema"], row["output_schema"],
            )
        else:
            smoke = run_onnx_binary(
                market, bytes(row["artifact_bytes"]), row["artifact_sha256"],
                features, row["input_schema"], row["output_schema"],
            )
    except Exception as exc:
        raise HTTPException(
            status_code=409,
            detail=f"ONNX CPU smoke inference failed: {type(exc).__name__}.",
        ) from exc

    existing = conn.execute(
        "SELECT artifact_id, traffic_enabled FROM kfi_model_serving_pointers WHERE market=%s FOR UPDATE",
        (market,),
    ).fetchone()
    if existing and existing["traffic_enabled"]:
        raise HTTPException(
            status_code=409,
            detail="Disable production traffic explicitly before changing the selected serving artifact.",
        )
    conn.execute(
        """INSERT INTO kfi_model_serving_pointers
           (market,artifact_id,model_name,model_version,artifact_sha256,activated_by,activated_at,reason,
            traffic_enabled,traffic_enabled_by,traffic_enabled_at,traffic_disabled_reason)
           VALUES (%s,%s,%s,%s,%s,%s,NOW(),%s,FALSE,NULL,NULL,NULL)
           ON CONFLICT (market) DO UPDATE SET
             artifact_id=EXCLUDED.artifact_id,
             model_name=EXCLUDED.model_name,
             model_version=EXCLUDED.model_version,
             artifact_sha256=EXCLUDED.artifact_sha256,
             activated_by=EXCLUDED.activated_by,
             activated_at=NOW(),
             reason=EXCLUDED.reason,
             traffic_enabled=FALSE,
             traffic_enabled_by=NULL,
             traffic_enabled_at=NULL,
             traffic_disabled_reason=NULL""",
        (market, row["artifact_id"], row["model_name"], row["model_version"],
         row["artifact_sha256"], admin.id, reason),
    )
    conn.execute(
        """INSERT INTO kfi_model_serving_audit
           (market,prior_artifact_id,next_artifact_id,action,actor,reason,details)
           VALUES (%s,%s,%s,'activated',%s,%s,%s::jsonb)""",
        (market, existing["artifact_id"] if existing else None, row["artifact_id"],
         admin.id, reason, json.dumps({
             "mode": "shadow_only", "traffic_enabled": False,
             "readiness": readiness, "smoke_inference_status": smoke.get("inference_status"),
             "smoke_inference_latency_ms": smoke.get("inference_latency_ms"),
         })),
    )
    _admin_audit(conn, admin, "model.serving_pointer_activated", "model_serving_pointer",
                 market, {"artifact_id": str(row["artifact_id"]), "model_name": row["model_name"],
                          "model_version": row["model_version"], "traffic_enabled": False,
                          "reason": reason})
    conn.commit()
    return {
        "status": "shadow_pointer_activated", "market": market,
        "artifact_id": str(row["artifact_id"]), "model_name": row["model_name"],
        "model_version": row["model_version"], "traffic_enabled": False,
        "production_traffic_routed": False,
        "smoke_inference_status": smoke.get("inference_status"),
    }


@app.post("/v1/admin/model-serving/{market}/production-traffic", status_code=200)
def control_model_production_traffic(
    market: str,
    request: ModelServingTrafficApproval,
    admin: UserContext = Depends(require_admin_roles("super_admin")),
    conn=Depends(db_connection),
):
    """Enable traffic only after persisted shadow evidence and explicit release attestations."""
    market = market.strip().lower()
    reason = request.reason.strip()
    if market not in {"1x2", "totals", "btts"}:
        raise HTTPException(status_code=422, detail="Unsupported model serving market.")
    if not reason or len(reason) > 1000:
        raise HTTPException(status_code=422, detail="A concise traffic-control reason is required.")

    pointer = conn.execute(
        """SELECT p.market AS pointer_market, p.artifact_id,
                  p.model_name AS pointer_model_name,
                  p.model_version AS pointer_model_version,
                  p.artifact_sha256, p.traffic_enabled,
                  a.model_name AS artifact_model_name,
                  a.model_version AS artifact_model_version,
                  a.market AS artifact_market,
                  a.experiment_id AS artifact_experiment_id,
                  a.artifact_bytes, a.input_schema, a.output_schema, a.validation_status,
                  r.model_name AS registry_model_name, r.model_version AS registry_model_version,
                  r.market AS registry_market, r.experiment_id AS registry_experiment_id,
                  r.state AS registry_state, r.calibration_status,
                  e.status AS experiment_status
           FROM kfi_model_serving_pointers p
           JOIN kfi_model_artifacts a ON a.artifact_id=p.artifact_id
           JOIN kfi_model_registry r
             ON r.model_name=p.model_name AND r.model_version=p.model_version
            AND r.market=p.market
           JOIN kfi_model_experiments e ON e.experiment_id=a.experiment_id
           WHERE p.market=%s FOR UPDATE OF p,r""",
        (market,),
    ).fetchone()
    if not pointer:
        raise HTTPException(status_code=404, detail="No selected serving pointer exists for this market.")

    if not request.enabled:
        conn.execute(
            """UPDATE kfi_model_serving_pointers
               SET traffic_enabled=FALSE, traffic_disabled_reason=%s
               WHERE market=%s""",
            (reason, market),
        )
        conn.execute(
            """INSERT INTO kfi_model_serving_audit
               (market,prior_artifact_id,next_artifact_id,action,actor,reason,details)
               VALUES (%s,%s,%s,'deactivated',%s,%s,%s::jsonb)""",
            (market, pointer["artifact_id"], pointer["artifact_id"], admin.id, reason,
             json.dumps({"traffic_enabled": False, "pointer_retained_for_shadow": True})),
        )
        _admin_audit(conn, admin, "model.production_traffic_disabled", "model_serving_pointer",
                     market, {"artifact_id": str(pointer["artifact_id"]), "reason": reason})
        conn.commit()
        return {"status": "production_traffic_disabled", "market": market,
                "production_traffic_routed": False, "baseline_fallback": True}

    if pointer["registry_state"] != "production":
        raise HTTPException(status_code=409, detail="The selected model must first pass governance and enter production registry state.")
    if pointer["calibration_status"] not in {"passed", "waived_with_audit"}:
        raise HTTPException(status_code=409, detail="Production traffic requires passed calibration or an audited waiver.")
    if not request.comparison_id or not request.runtime_parity_passed or not request.fallback_test_passed or not request.rollback_test_passed:
        raise HTTPException(status_code=422, detail="Matched-cohort comparison, runtime parity, fallback and rollback evidence are all required.")
    if not request.staging_release_id or len(request.staging_release_id.strip()) > 160:
        raise HTTPException(status_code=422, detail="A verified staging release identifier is required.")
    evidence_hash = (request.evidence_report_sha256 or "").strip().lower()
    if len(evidence_hash) != 64 or any(ch not in "0123456789abcdef" for ch in evidence_hash):
        raise HTTPException(status_code=422, detail="evidence_report_sha256 must be a SHA-256 digest.")

    try:
        comparison_id = str(uuid.UUID(request.comparison_id))
    except (TypeError, ValueError, AttributeError) as exc:
        raise HTTPException(status_code=422, detail="comparison_id must be a valid UUID.") from exc
    comparison = conn.execute(
        """SELECT status,evidence FROM kfi_model_comparisons
           WHERE comparison_id=%s AND challenger_experiment_id=%s AND market=%s""",
        (comparison_id, pointer["registry_experiment_id"], market),
    ).fetchone()
    comparison_evidence = (comparison["evidence"] or {}) if comparison else {}
    if (not comparison or comparison["status"] != "evidence_passed"
            or comparison_evidence.get("cohort_match") is not True
            or int(comparison_evidence.get("n_test") or 0) < 100):
        raise HTTPException(status_code=409, detail="A passing matched-cohort comparison with at least 100 final-test rows is required.")

    telemetry = conn.execute(
        """SELECT COUNT(*) AS attempts,
                  COUNT(*) FILTER (WHERE market.value->>'status'='success') AS successful,
                  COUNT(*) FILTER (WHERE market.value->>'status'='unavailable') AS unavailable,
                  percentile_cont(0.95) WITHIN GROUP (
                      ORDER BY NULLIF(market.value->'prediction'->>'inference_latency_ms','')::double precision
                  ) FILTER (
                      WHERE market.value->>'status'='success'
                        AND NULLIF(market.value->'prediction'->>'inference_latency_ms','') IS NOT NULL
                  ) AS p95_latency_ms
           FROM kfi_prediction_ledger p
           CROSS JOIN LATERAL jsonb_each(
               CASE
                   WHEN jsonb_typeof(p.payload->'evidence_quality'->'shadow_model_inference'->'markets')='object'
                   THEN p.payload->'evidence_quality'->'shadow_model_inference'->'markets'
                   ELSE '{}'::jsonb
               END
           ) AS market
           WHERE market.key=%s
             AND market.value->>'artifact_sha256'=BTRIM(%s)
             AND NULLIF(p.payload->>'generated_at_utc','')::timestamptz >= NOW() - INTERVAL '30 days'""",
        (market, pointer["artifact_sha256"]),
    ).fetchone()
    attempts = int(telemetry["attempts"] or 0)
    successful = int(telemetry["successful"] or 0)
    unavailable = int(telemetry["unavailable"] or 0)
    p95_latency = float(telemetry["p95_latency_ms"]) if telemetry["p95_latency_ms"] is not None else None
    try:
        latency_limit = float(os.getenv("KFI_ONNX_MAX_P95_LATENCY_MS", "250"))
    except ValueError as exc:
        raise HTTPException(status_code=503, detail="KFI_ONNX_MAX_P95_LATENCY_MS is invalid.") from exc
    if latency_limit <= 0 or p95_latency is None or p95_latency > latency_limit:
        raise HTTPException(status_code=409, detail="Shadow inference p95 latency is missing or exceeds the configured production limit.")
    if attempts < 100 or successful < 100 or unavailable != 0:
        raise HTTPException(status_code=409, detail="Require at least 100 successful shadow inferences and zero unavailable results in the last 30 days.")

    readiness = assess_model_serving_pointer(dict(pointer))
    if not readiness.get("shadow_inference_ready"):
        raise HTTPException(status_code=409, detail={"message": "Serving pointer is not inference-ready.", "diagnostics": readiness})
    try:
        from src.kfi.onnx_serving import run_onnx_1x2, run_onnx_binary
        features = pointer["input_schema"]["imputation_values"]
        if market == "1x2":
            smoke = run_onnx_1x2(bytes(pointer["artifact_bytes"]), pointer["artifact_sha256"],
                                 features, pointer["input_schema"], pointer["output_schema"])
        else:
            smoke = run_onnx_binary(market, bytes(pointer["artifact_bytes"]), pointer["artifact_sha256"],
                                    features, pointer["input_schema"], pointer["output_schema"])
    except Exception as exc:
        raise HTTPException(status_code=409, detail=f"Final ONNX CPU smoke test failed: {type(exc).__name__}.") from exc

    conn.execute(
        """UPDATE kfi_model_serving_pointers
           SET traffic_enabled=TRUE, traffic_enabled_by=%s, traffic_enabled_at=NOW(),
               traffic_disabled_reason=NULL
           WHERE market=%s""",
        (admin.id, market),
    )
    details = {
        "traffic_enabled": True,
        "comparison_id": comparison_id,
        "cohort_match": True,
        "n_test": int(comparison_evidence.get("n_test") or 0),
        "shadow_attempts_30d": attempts,
        "shadow_successful_30d": successful,
        "shadow_unavailable_30d": unavailable,
        "shadow_p95_latency_ms": p95_latency,
        "configured_p95_latency_limit_ms": latency_limit,
        "runtime_parity_passed": request.runtime_parity_passed,
        "fallback_test_passed": request.fallback_test_passed,
        "rollback_test_passed": request.rollback_test_passed,
        "staging_release_id": request.staging_release_id,
        "evidence_report_sha256": evidence_hash,
        "smoke_inference_status": smoke.get("inference_status"),
    }
    conn.execute(
        """INSERT INTO kfi_model_serving_audit
           (market,prior_artifact_id,next_artifact_id,action,actor,reason,details)
           VALUES (%s,%s,%s,'activated',%s,%s,%s::jsonb)""",
        (market, pointer["artifact_id"], pointer["artifact_id"], admin.id, reason, json.dumps(details)),
    )
    _admin_audit(conn, admin, "model.production_traffic_enabled", "model_serving_pointer",
                 market, {"artifact_id": str(pointer["artifact_id"]), **details, "reason": reason})
    conn.commit()
    return {
        "status": "production_traffic_enabled",
        "market": market,
        "production_traffic_routed": True,
        "takes_effect_on_next_forecast_generation": True,
        "shadow_p95_latency_ms": p95_latency,
        "shadow_successful_30d": successful,
    }


@app.get("/v1/admin/models/{model_name}/{model_version}/{market}/history")
def model_registry_history(
    model_name: str, model_version: str, market: str,
    admin: UserContext = Depends(require_admin_roles("super_admin", "operations_admin")),
    conn=Depends(db_connection),
):
    rows = conn.execute(
        """SELECT audit_id, prior_state, new_state, actor, reason, created_at
           FROM kfi_model_registry_audit
           WHERE model_name=%s AND model_version=%s AND market=%s
           ORDER BY created_at DESC, audit_id DESC LIMIT 200""",
        (model_name, model_version, market.lower()),
    ).fetchall()
    return {"items": [dict(row) for row in rows]}


@app.post("/v1/admin/models/compare", status_code=201)
def compare_registered_model_experiments(
    request: ModelComparisonRequest,
    admin: UserContext = Depends(require_admin_roles("super_admin", "operations_admin")),
    conn=Depends(db_connection),
):
    if request.minimum_test_n < 1 or request.minimum_test_n > 100000:
        raise HTTPException(status_code=422, detail="minimum_test_n must be between 1 and 100000.")
    if not (0 <= request.minimum_brier_improvement <= 2):
        raise HTTPException(status_code=422, detail="minimum_brier_improvement must be between 0 and 2.")
    if not (0 <= request.maximum_log_loss_regression <= 20):
        raise HTTPException(status_code=422, detail="maximum_log_loss_regression must be between 0 and 20.")
    if request.champion_experiment_id == request.challenger_experiment_id:
        raise HTTPException(status_code=422, detail="Champion and challenger must be different experiments.")
    records = conn.execute(
        """SELECT experiment_id, market, model_name, model_version, holdout_start,
                  holdout_end, holdout_n, metrics, data_snapshot_hash,
                  feature_snapshot_hash, status
           FROM kfi_model_experiments WHERE experiment_id = ANY(%s)""",
        ([request.champion_experiment_id, request.challenger_experiment_id],),
    ).fetchall()
    by_id = {row["experiment_id"]: row for row in records}
    champion = by_id.get(request.champion_experiment_id)
    challenger = by_id.get(request.challenger_experiment_id)
    if not champion or not challenger:
        raise HTTPException(status_code=404, detail="Both persisted experiments must exist.")
    if champion["status"] != "completed" or challenger["status"] != "completed":
        raise HTTPException(status_code=409, detail="Both experiments must be completed.")
    if champion["market"] != challenger["market"]:
        raise HTTPException(status_code=409, detail="Experiments from different markets cannot be compared.")
    def cohort_hash(record):
        payload = {
            "market": record["market"],
            "holdout_start": record["holdout_start"].isoformat(),
            "holdout_end": record["holdout_end"].isoformat(),
            "holdout_n": int(record["holdout_n"]),
            "data_snapshot_hash": record["data_snapshot_hash"],
            "feature_snapshot_hash": record["feature_snapshot_hash"],
        }
        return hashlib.sha256(json.dumps(payload, sort_keys=True, default=str).encode("utf-8")).hexdigest()
    champion_metrics, challenger_metrics = champion["metrics"] or {}, challenger["metrics"] or {}
    from src.kfi.intelligence_contracts import assess_challenger
    try:
        evidence = assess_challenger(
            market=champion["market"],
            champion={
                "model_version": champion["model_version"],
                "brier_score": champion_metrics.get("brier_score"),
                "log_loss": champion_metrics.get("log_loss"),
                "n_test": champion["holdout_n"],
                "evaluation_id": cohort_hash(champion),
                "evaluation_end": champion["holdout_end"].isoformat(),
            },
            challenger={
                "model_version": challenger["model_version"],
                "brier_score": challenger_metrics.get("brier_score"),
                "log_loss": challenger_metrics.get("log_loss"),
                "n_test": challenger["holdout_n"],
                "evaluation_id": cohort_hash(challenger),
                "evaluation_end": challenger["holdout_end"].isoformat(),
            },
            minimum_test_n=request.minimum_test_n,
            minimum_brier_improvement=request.minimum_brier_improvement,
            maximum_log_loss_regression=request.maximum_log_loss_regression,
        )
    except (TypeError, ValueError) as exc:
        raise HTTPException(status_code=422, detail=f"Experiment metrics are incomplete or invalid: {exc}") from exc
    comparison_id = str(uuid.uuid4())
    cohort_match = cohort_hash(champion) == cohort_hash(challenger)
    evidence.update({
        "comparison_id": comparison_id,
        "champion_experiment_id": champion["experiment_id"],
        "challenger_experiment_id": challenger["experiment_id"],
        "cohort_match": cohort_match,
        "champion_data_snapshot_hash": champion["data_snapshot_hash"],
        "challenger_data_snapshot_hash": challenger["data_snapshot_hash"],
        "champion_feature_snapshot_hash": champion["feature_snapshot_hash"],
        "challenger_feature_snapshot_hash": challenger["feature_snapshot_hash"],
        "promotion_eligible": False,
    })
    conn.execute(
        """INSERT INTO kfi_model_comparisons
           (comparison_id, market, champion_experiment_id, challenger_experiment_id,
            evaluation_cohort_hash, status, evidence, created_by)
           VALUES (%s,%s,%s,%s,%s,%s,%s::jsonb,%s)""",
        (comparison_id, champion["market"], champion["experiment_id"],
         challenger["experiment_id"], cohort_hash(champion), evidence["status"],
         json.dumps(evidence, default=str), admin.id),
    )
    _admin_audit(conn, admin, "model.champion_challenger_compared", "model_comparison",
                 comparison_id, {"market": champion["market"], "status": evidence["status"],
                                 "champion_experiment_id": champion["experiment_id"],
                                 "challenger_experiment_id": challenger["experiment_id"]})
    conn.commit()
    return evidence



@app.post("/v1/admin/models/{market}/rollback")
def rollback_production_model(
    market: str,
    request: ModelRollbackRequest,
    admin: UserContext = Depends(require_admin_roles("super_admin")),
    conn=Depends(db_connection),
):
    reason = request.reason.strip()
    if not reason or len(reason) > 1000:
        raise HTTPException(status_code=422, detail="A documented rollback reason is required.")
    market = market.lower()
    incumbent = conn.execute(
        """SELECT model_name, model_version, market, state, experiment_id,
                  calibration_status
           FROM kfi_model_registry
           WHERE market=%s AND state='production' FOR UPDATE""",
        (market,),
    ).fetchone()
    target = conn.execute(
        """SELECT model_name, model_version, market, state, experiment_id,
                  calibration_status
           FROM kfi_model_registry
           WHERE model_name=%s AND model_version=%s AND market=%s
           FOR UPDATE""",
        (request.target_model_name, request.target_model_version, market),
    ).fetchone()
    if not incumbent:
        raise HTTPException(status_code=409, detail="There is no registered production model to roll back from.")
    if not target or target["state"] != "approved":
        raise HTTPException(status_code=409, detail="Rollback target must be an approved model version.")
    if not target["experiment_id"] or not incumbent["experiment_id"]:
        raise HTTPException(status_code=409, detail="Both versions must have persisted experiment records.")
    comparison = conn.execute(
        """SELECT status, evidence FROM kfi_model_comparisons
           WHERE comparison_id=%s AND champion_experiment_id=%s
             AND challenger_experiment_id=%s AND market=%s""",
        (request.comparison_id, incumbent["experiment_id"], target["experiment_id"], market),
    ).fetchone()
    evidence = comparison["evidence"] if comparison else {}
    if not comparison or comparison["status"] != "evidence_passed" or evidence.get("cohort_match") is not True or int(evidence.get("n_test") or 0) < 100:
        raise HTTPException(status_code=409, detail="Rollback requires a passing matched-cohort comparison against the current production model.")
    if target["calibration_status"] not in {"passed", "waived_with_audit"}:
        raise HTTPException(status_code=409, detail="Rollback target must have passed calibration or an audited waiver.")
    changed_at = datetime.now(timezone.utc).isoformat()
    from src.kfi.intelligence_contracts import validate_model_transition
    try:
        validate_model_transition(
            current_state=incumbent["state"], next_state="retired", actor=admin.id,
            changed_at=changed_at, calibration_status=incumbent["calibration_status"],
            evidence_status="evidence_passed",
        )
        validate_model_transition(
            current_state=target["state"], next_state="production", actor=admin.id,
            changed_at=changed_at, calibration_status=target["calibration_status"],
            evidence_status="evidence_passed",
        )
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    conn.execute(
        """UPDATE kfi_model_registry SET state='retired', updated_at=NOW(),
                  rollback_target=%s
           WHERE model_name=%s AND model_version=%s AND market=%s""",
        (f"{target['model_name']}:{target['model_version']}", incumbent["model_name"],
         incumbent["model_version"], market),
    )
    conn.execute(
        """UPDATE kfi_model_registry SET state='production', approval_actor=%s,
                  approval_at=NOW(), updated_at=NOW(), rollback_target=%s
           WHERE model_name=%s AND model_version=%s AND market=%s""",
        (admin.id, f"{incumbent['model_name']}:{incumbent['model_version']}",
         target["model_name"], target["model_version"], market),
    )
    prior_pointer = conn.execute(
        """SELECT artifact_id,traffic_enabled FROM kfi_model_serving_pointers
           WHERE market=%s FOR UPDATE""",
        (market,),
    ).fetchone()
    target_artifact = conn.execute(
        """SELECT artifact_id,artifact_sha256 FROM kfi_model_artifacts
           WHERE model_name=%s AND model_version=%s AND market=%s
             AND experiment_id=%s AND validation_status='validated'
           ORDER BY created_at DESC LIMIT 1""",
        (target["model_name"], target["model_version"], market, target["experiment_id"]),
    ).fetchone()
    # Rollback always disables live routing first. A validated target artifact,
    # if available, is selected for shadow revalidation only.
    if prior_pointer:
        conn.execute(
            """UPDATE kfi_model_serving_pointers
               SET traffic_enabled=FALSE,
                   traffic_disabled_reason=%s
               WHERE market=%s""",
            (f"Registry rollback requires shadow revalidation: {reason}", market),
        )
        conn.execute(
            """INSERT INTO kfi_model_serving_audit
               (market,prior_artifact_id,next_artifact_id,action,actor,reason,details)
               VALUES (%s,%s,%s,'deactivated',%s,%s,%s::jsonb)""",
            (market, prior_pointer["artifact_id"], prior_pointer["artifact_id"], admin.id,
             reason, json.dumps({"traffic_enabled": False, "rollback": True})),
        )
    if target_artifact:
        conn.execute(
            """INSERT INTO kfi_model_serving_pointers
               (market,artifact_id,model_name,model_version,artifact_sha256,
                activated_by,activated_at,reason,traffic_enabled,traffic_enabled_by,
                traffic_enabled_at,traffic_disabled_reason)
               VALUES (%s,%s,%s,%s,%s,%s,NOW(),%s,FALSE,NULL,NULL,%s)
               ON CONFLICT (market) DO UPDATE SET
                 artifact_id=EXCLUDED.artifact_id,
                 model_name=EXCLUDED.model_name,
                 model_version=EXCLUDED.model_version,
                 artifact_sha256=EXCLUDED.artifact_sha256,
                 activated_by=EXCLUDED.activated_by,
                 activated_at=NOW(),
                 reason=EXCLUDED.reason,
                 traffic_enabled=FALSE,
                 traffic_enabled_by=NULL,
                 traffic_enabled_at=NULL,
                 traffic_disabled_reason=EXCLUDED.traffic_disabled_reason""",
            (market, target_artifact["artifact_id"], target["model_name"], target["model_version"],
             target_artifact["artifact_sha256"], admin.id,
             f"Rollback target selected for shadow revalidation: {reason}",
             "Rollback target must pass shadow acceptance before traffic is re-enabled."),
        )
        conn.execute(
            """INSERT INTO kfi_model_serving_audit
               (market,prior_artifact_id,next_artifact_id,action,actor,reason,details)
               VALUES (%s,%s,%s,'activated',%s,%s,%s::jsonb)""",
            (market, prior_pointer["artifact_id"] if prior_pointer else None,
             target_artifact["artifact_id"], admin.id, reason,
             json.dumps({"mode": "shadow_only", "traffic_enabled": False, "rollback_target": True})),
        )
    for item, next_state, detail in (
        (incumbent, "retired", f"Atomic rollback: {reason}"),
        (target, "production", f"Atomic rollback target activated in registry: {reason}"),
    ):
        conn.execute(
            """INSERT INTO kfi_model_registry_audit
               (model_name, model_version, market, prior_state, new_state, actor, reason)
               VALUES (%s,%s,%s,%s,%s,%s,%s)""",
            (item["model_name"], item["model_version"], market, item["state"],
             next_state, admin.id, detail),
        )
    _admin_audit(conn, admin, "model.registry_rollback", "model_registry",
                 f"{market}:{target['model_name']}:{target['model_version']}",
                 {"retired_model": f"{incumbent['model_name']}:{incumbent['model_version']}",
                  "target_model": f"{target['model_name']}:{target['model_version']}",
                  "comparison_id": request.comparison_id, "serving_traffic_changed": False,
                  "traffic_disabled_for_shadow_revalidation": True,
                  "target_artifact_selected": bool(target_artifact),
                  "reason": reason})
    conn.commit()
    return {"status": "registry_rollback_recorded",
            "retired": f"{incumbent['model_name']}:{incumbent['model_version']}",
            "target": f"{target['model_name']}:{target['model_version']}",
            "serving_traffic_changed": False,
            "production_traffic_enabled": False,
            "target_artifact_selected_for_shadow": bool(target_artifact)}


def assess_model_serving_pointer(pointer: dict | None) -> dict:
    """Assess control-plane integrity without changing inference traffic."""
    if not pointer:
        return {
            "status": "no_serving_pointer",
            "control_plane_valid": False,
            "inference_adapter_enabled": False,
            "shadow_adapter_integrated": True,
            "production_traffic_routed": False,
            "traffic_changed": False,
            "checks": {"pointer_present": False},
        }

    artifact_bytes = pointer.get("artifact_bytes")
    actual_hash = hashlib.sha256(bytes(artifact_bytes)).hexdigest() if artifact_bytes is not None else None
    expected_hash = str(pointer.get("artifact_sha256") or "").strip().lower()
    checks = {
        "pointer_present": True,
        "artifact_present": artifact_bytes is not None,
        "artifact_sha256_matches": bool(actual_hash and expected_hash and actual_hash == expected_hash),
        "artifact_validation_passed": pointer.get("validation_status") == "validated",
        "registry_identity_matches": (
            pointer.get("pointer_model_name") == pointer.get("artifact_model_name")
            == pointer.get("registry_model_name")
            and pointer.get("pointer_model_version") == pointer.get("artifact_model_version")
            == pointer.get("registry_model_version")
            and pointer.get("pointer_market") == pointer.get("artifact_market")
            == pointer.get("registry_market")
        ),
        "registry_state_eligible": pointer.get("registry_state") in {"approved", "production"},
        "calibration_eligible": pointer.get("calibration_status") in {"passed", "waived_with_audit"},
        "experiment_completed": pointer.get("experiment_status") == "completed",
        "registry_experiment_matches": (
            bool(pointer.get("registry_experiment_id"))
            and pointer.get("registry_experiment_id") == pointer.get("artifact_experiment_id")
        ),
    }
    control_plane_valid = all(checks.values())
    market = str(pointer.get("pointer_market") or "").lower()
    expected_labels = {
        "1x2": ["home", "draw", "away"],
        "totals": ["over_2_5", "under_2_5"],
        "btts": ["yes", "no"],
    }.get(market)
    input_schema = pointer.get("input_schema")
    output_schema = pointer.get("output_schema")
    feature_names = input_schema.get("features") if isinstance(input_schema, dict) else None
    imputation_values = input_schema.get("imputation_values") if isinstance(input_schema, dict) else None
    try:
        imputation_values_valid = (
            isinstance(imputation_values, dict)
            and set(imputation_values) == set(feature_names or [])
            and all(math.isfinite(float(value)) for value in imputation_values.values())
        )
    except (TypeError, ValueError):
        imputation_values_valid = False
    adapter_contract_supported = bool(
        expected_labels
        and isinstance(feature_names, list)
        and feature_names
        and all(isinstance(name, str) and name for name in feature_names)
        and len(feature_names) == len(set(feature_names))
        and input_schema.get("feature_set") == "kfi_match_context"
        and str(input_schema.get("feature_set_version")) == "1.0.0"
        and input_schema.get("input_name")
        and input_schema.get("preprocessing") == "median_imputer_standard_scaler_logistic_regression"
        and imputation_values_valid
        and isinstance(output_schema, dict)
        and output_schema.get("output_name")
        and output_schema.get("labels") == expected_labels
    )
    runtime_available = importlib.util.find_spec("onnxruntime") is not None
    shadow_inference_ready = bool(
        control_plane_valid and adapter_contract_supported and runtime_available
    )
    return {
        "status": (
            "production_traffic_enabled"
            if shadow_inference_ready and pointer.get("traffic_enabled") is True
                and pointer.get("registry_state") == "production"
            else "shadow_inference_ready" if shadow_inference_ready else
            "control_plane_valid_adapter_contract_or_runtime_pending" if control_plane_valid else
            "control_plane_integrity_failed"
        ),
        "control_plane_valid": control_plane_valid,
        "adapter_contract_supported": adapter_contract_supported,
        "onnxruntime_available": runtime_available,
        "shadow_inference_ready": shadow_inference_ready,
        "inference_adapter_enabled": False,
        "shadow_adapter_integrated": True,
        "traffic_enabled": bool(pointer.get("traffic_enabled", False)),
        "production_traffic_routed": bool(
            pointer.get("traffic_enabled") is True and pointer.get("registry_state") == "production"
        ),
        "traffic_changed": False,
        "market": pointer.get("pointer_market"),
        "model_name": pointer.get("pointer_model_name"),
        "model_version": pointer.get("pointer_model_version"),
        "artifact_id": str(pointer.get("artifact_id")) if pointer.get("artifact_id") else None,
        "artifact_sha256": expected_hash or None,
        "artifact_size_bytes": len(bytes(artifact_bytes)) if artifact_bytes is not None else None,
        "registry_state": pointer.get("registry_state"),
        "calibration_status": pointer.get("calibration_status"),
        "experiment_status": pointer.get("experiment_status"),
        "checks": checks,
        "next_gate": (
            "Run the forecast worker and evaluate shadow outputs against the baseline."
            if shadow_inference_ready else
            "Register the exact market feature/output schemas and install ONNX Runtime."
            if control_plane_valid else
            "Resolve artifact integrity, registry approval, calibration and experiment gates."
        ),
    }


@app.get("/v1/admin/model-serving/{market}/diagnostics")
def model_serving_diagnostics(
    market: str,
    admin: UserContext = Depends(require_admin_roles("super_admin", "operations_admin")),
    conn=Depends(db_connection),
):
    """Read-only integrity diagnostics for a market serving pointer; never activates serving."""
    market = market.strip().lower()
    row = conn.execute(
        """SELECT
               p.market AS pointer_market,
               p.artifact_id,
               p.model_name AS pointer_model_name,
               p.model_version AS pointer_model_version,
               p.artifact_sha256,
               p.traffic_enabled,
               a.model_name AS artifact_model_name,
               a.model_version AS artifact_model_version,
               a.market AS artifact_market,
               a.experiment_id AS artifact_experiment_id,
               a.artifact_bytes,
               a.artifact_format,
               a.input_schema,
               a.output_schema,
               a.validation_status,
               r.model_name AS registry_model_name,
               r.model_version AS registry_model_version,
               r.market AS registry_market,
               r.experiment_id AS registry_experiment_id,
               r.state AS registry_state,
               r.calibration_status,
               e.status AS experiment_status
           FROM kfi_model_serving_pointers p
           LEFT JOIN kfi_model_artifacts a ON a.artifact_id = p.artifact_id
           LEFT JOIN kfi_model_registry r
             ON r.model_name = p.model_name
            AND r.model_version = p.model_version
            AND r.market = p.market
           LEFT JOIN kfi_model_experiments e
             ON e.experiment_id = a.experiment_id
           WHERE p.market = %s""",
        (market,),
    ).fetchone()
    return assess_model_serving_pointer(dict(row) if row else None)


@app.get("/v1/admin/model-comparisons")
def list_model_comparisons(
    market: str | None = Query(default=None, max_length=40),
    limit: int = Query(default=50, ge=1, le=200),
    admin: UserContext = Depends(require_admin_roles("super_admin", "operations_admin")),
    conn=Depends(db_connection),
):
    if market:
        rows = conn.execute(
            """SELECT comparison_id, market, champion_experiment_id, challenger_experiment_id,
                      status, evidence, created_by, created_at
               FROM kfi_model_comparisons WHERE market=%s
               ORDER BY created_at DESC LIMIT %s""",
            (market.lower(), limit),
        ).fetchall()
    else:
        rows = conn.execute(
            """SELECT comparison_id, market, champion_experiment_id, challenger_experiment_id,
                      status, evidence, created_by, created_at
               FROM kfi_model_comparisons ORDER BY created_at DESC LIMIT %s""",
            (limit,),
        ).fetchall()
    return {"items": [dict(row) for row in rows], "promotion_automatic": False}


@app.get("/v1/admin/models")
def list_registered_models(
    market: str | None = Query(default=None, max_length=40),
    state: str | None = Query(default=None, max_length=20),
    admin: UserContext = Depends(require_admin_roles("super_admin", "operations_admin")),
    conn=Depends(db_connection),
):
    filters, params = [], []
    if market:
        filters.append("r.market = %s"); params.append(market)
    if state:
        if state not in {"candidate", "approved", "production", "retired", "rejected"}:
            raise HTTPException(status_code=422, detail="Unsupported model state.")
        filters.append("r.state = %s"); params.append(state)
    where = (" WHERE " + " AND ".join(filters)) if filters else ""
    rows = conn.execute(
        """SELECT r.model_name, r.model_version, r.market, r.state,
                  r.experiment_id, r.calibration_status, r.approval_actor,
                  r.approval_at, r.rollback_target, r.created_at, r.updated_at,
                  e.metrics AS experiment_metrics, e.holdout_n, e.holdout_end
           FROM kfi_model_registry r
           LEFT JOIN kfi_model_experiments e ON e.experiment_id = r.experiment_id"""
        + where + " ORDER BY r.market, r.model_name, r.created_at DESC",
        tuple(params),
    ).fetchall()
    return {"items": [dict(row) for row in rows], "promotion_automatic": False}


@app.post("/v1/admin/models", status_code=201)
def register_candidate_model(
    request: ModelRegistryCreate,
    admin: UserContext = Depends(require_admin_roles("super_admin", "operations_admin")),
    conn=Depends(db_connection),
):
    name, version, market = (request.model_name.strip(), request.model_version.strip(), request.market.strip().lower())
    if not name or not version or not market or len(name) > 120 or len(version) > 80 or len(market) > 40:
        raise HTTPException(status_code=422, detail="Model name, version and market are required and must be within limits.")
    if request.calibration_status not in {"not_evaluated", "pending", "passed", "failed", "waived_with_audit"}:
        raise HTTPException(status_code=422, detail="Unsupported calibration status.")
    if request.experiment_id:
        experiment = conn.execute(
            "SELECT experiment_id, market, status FROM kfi_model_experiments WHERE experiment_id = %s",
            (request.experiment_id,),
        ).fetchone()
        if not experiment:
            raise HTTPException(status_code=422, detail="The referenced experiment does not exist.")
        if experiment["market"] != market or experiment["status"] != "completed":
            raise HTTPException(status_code=422, detail="Candidate experiment must be completed and match the market.")
    row = conn.execute(
        """INSERT INTO kfi_model_registry
           (model_name, model_version, market, state, experiment_id, calibration_status)
           VALUES (%s, %s, %s, 'candidate', %s, %s)
           ON CONFLICT (model_name, model_version, market) DO NOTHING
           RETURNING model_name, model_version, market, state, experiment_id, calibration_status, created_at""",
        (name, version, market, request.experiment_id, request.calibration_status),
    ).fetchone()
    if not row:
        raise HTTPException(status_code=409, detail="This model version is already registered for the market.")
    conn.execute(
        """INSERT INTO kfi_model_registry_audit
           (model_name, model_version, market, prior_state, new_state, actor, reason)
           VALUES (%s, %s, %s, NULL, 'candidate', %s, 'Candidate registered')""",
        (name, version, market, admin.id),
    )
    _admin_audit(conn, admin, "model.candidate_registered", "model_registry",
                 f"{name}:{version}:{market}", {"experiment_id": request.experiment_id})
    conn.commit()
    return dict(row)


@app.post("/v1/admin/models/{model_name}/{model_version}/{market}/transition")
def transition_registered_model(
    model_name: str,
    model_version: str,
    market: str,
    request: ModelRegistryTransition,
    admin: UserContext = Depends(require_admin_roles("super_admin")),
    conn=Depends(db_connection),
):
    from src.kfi.intelligence_contracts import validate_model_transition
    reason = request.reason.strip()
    if not reason or len(reason) > 1000:
        raise HTTPException(status_code=422, detail="A concise governance reason is required.")
    row = conn.execute(
        """SELECT model_name, model_version, market, state, experiment_id,
                  calibration_status, approval_actor, approval_at
           FROM kfi_model_registry
           WHERE model_name=%s AND model_version=%s AND market=%s
           FOR UPDATE""",
        (model_name, model_version, market.lower()),
    ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Registered model version not found.")
    evidence_status = "not_evaluated"
    evidence_id = request.evidence_experiment_id or row["experiment_id"]
    comparison = None
    if request.comparison_id and evidence_id:
        comparison = conn.execute(
            """SELECT c.comparison_id, c.challenger_experiment_id, c.market,
                      c.status, c.evidence, ce.model_name AS champion_model_name,
                      ce.model_version AS champion_model_version
               FROM kfi_model_comparisons c
               JOIN kfi_model_experiments ce ON ce.experiment_id=c.champion_experiment_id
               LEFT JOIN kfi_model_registry cr
                 ON cr.model_name=ce.model_name AND cr.model_version=ce.model_version
                AND cr.market=ce.market
               WHERE c.comparison_id=%s AND c.challenger_experiment_id=%s AND c.market=%s
                 AND (ce.model_name='KFI_Baseline_Poisson' OR cr.state IN ('approved','production'))""",
            (request.comparison_id, evidence_id, market.lower()),
        ).fetchone()
        if comparison:
            evidence_status = "evidence_passed" if (
                comparison["status"] == "evidence_passed"
                and (comparison["evidence"] or {}).get("cohort_match") is True
                and int((comparison["evidence"] or {}).get("n_test") or 0) >= 100
            ) else "evidence_not_passed"
    calibration = request.calibration_status or row["calibration_status"]
    if request.next_state == "production":
        incumbent = conn.execute(
            """SELECT model_name, model_version FROM kfi_model_registry
               WHERE market=%s AND state='production'
                 AND NOT (model_name=%s AND model_version=%s)
               LIMIT 1""",
            (market.lower(), model_name, model_version),
        ).fetchone()
        if incumbent:
            raise HTTPException(
                status_code=409,
                detail="Another model version is registered as production for this market. Retire it through an audited transition before promoting this version.",
            )
    try:
        decision = validate_model_transition(
            current_state=row["state"], next_state=request.next_state,
            actor=admin.id, changed_at=datetime.now(timezone.utc).isoformat(),
            calibration_status=calibration, evidence_status=evidence_status,
        )
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    if request.next_state in {"approved", "production"} and evidence_status != "evidence_passed":
        raise HTTPException(status_code=409, detail="Persisted champion/challenger evidence has not passed the governance gates.")
    if request.next_state in {"approved", "production"} and calibration not in {"passed", "waived_with_audit"}:
        raise HTTPException(
            status_code=409,
            detail="Model approval requires passed calibration or an audited waiver.",
        )
    if request.next_state == "production":
        serving = conn.execute(
            """SELECT p.market AS pointer_market, p.artifact_id,
                      p.model_name AS pointer_model_name, p.model_version AS pointer_model_version,
                      p.artifact_sha256, p.traffic_enabled,
                      a.model_name AS artifact_model_name, a.model_version AS artifact_model_version,
                      a.market AS artifact_market, a.experiment_id AS artifact_experiment_id,
                      a.artifact_bytes, a.input_schema, a.output_schema, a.validation_status,
                      r.model_name AS registry_model_name, r.model_version AS registry_model_version,
                      r.market AS registry_market, r.experiment_id AS registry_experiment_id,
                      r.state AS registry_state, r.calibration_status, e.status AS experiment_status
               FROM kfi_model_serving_pointers p
               JOIN kfi_model_artifacts a ON a.artifact_id=p.artifact_id
               JOIN kfi_model_registry r
                 ON r.model_name=p.model_name AND r.model_version=p.model_version
                AND r.market=p.market
               JOIN kfi_model_experiments e ON e.experiment_id=a.experiment_id
               WHERE p.market=%s AND p.model_name=%s AND p.model_version=%s""",
            (market.lower(), model_name, model_version),
        ).fetchone()
        if not serving:
            raise HTTPException(status_code=409, detail="Select and smoke-test a shadow serving pointer before production registry approval.")
        readiness = assess_model_serving_pointer(dict(serving))
        if not readiness.get("shadow_inference_ready"):
            raise HTTPException(status_code=409, detail={"message": "Serving pointer failed readiness checks.", "diagnostics": readiness})
    approval_fields = ""
    if request.next_state in {"approved", "production"}:
        approval_fields = ", approval_actor=%s, approval_at=NOW()"
    params = [request.next_state, calibration, model_name, model_version, market.lower()]
    if approval_fields:
        params = [request.next_state, calibration, admin.id, model_name, model_version, market.lower()]
    updated = conn.execute(
        f"""UPDATE kfi_model_registry
            SET state=%s, calibration_status=%s, updated_at=NOW(){approval_fields}
            WHERE model_name=%s AND model_version=%s AND market=%s
            RETURNING model_name, model_version, market, state, calibration_status, approval_actor, approval_at, updated_at""",
        tuple(params),
    ).fetchone()
    conn.execute(
        """INSERT INTO kfi_model_registry_audit
           (model_name, model_version, market, prior_state, new_state, actor, reason)
           VALUES (%s,%s,%s,%s,%s,%s,%s)""",
        (model_name, model_version, market.lower(), row["state"], request.next_state, admin.id, reason),
    )
    if request.next_state in {"retired", "rejected"}:
        active_pointer = conn.execute(
            """SELECT artifact_id FROM kfi_model_serving_pointers
               WHERE market=%s AND model_name=%s AND model_version=%s
                 AND traffic_enabled=TRUE FOR UPDATE""",
            (market.lower(), model_name, model_version),
        ).fetchone()
        if active_pointer:
            conn.execute(
                """UPDATE kfi_model_serving_pointers
                   SET traffic_enabled=FALSE, traffic_disabled_reason=%s
                   WHERE market=%s""",
                (f"Registry transition to {request.next_state}: {reason}", market.lower()),
            )
            conn.execute(
                """INSERT INTO kfi_model_serving_audit
                   (market,prior_artifact_id,next_artifact_id,action,actor,reason,details)
                   VALUES (%s,%s,%s,'deactivated',%s,%s,%s::jsonb)""",
                (market.lower(), active_pointer["artifact_id"], active_pointer["artifact_id"],
                 admin.id, reason, json.dumps({"traffic_enabled": False, "registry_state": request.next_state})),
            )
    _admin_audit(conn, admin, "model.state_transition", "model_registry",
                 f"{model_name}:{model_version}:{market.lower()}",
                 {"from": row["state"], "to": request.next_state, "reason": reason,
                  "evidence_experiment_id": evidence_id, "evidence_status": evidence_status,
                  "calibration_status": calibration})
    conn.commit()
    return {"model": dict(updated), "decision": decision, "promotion_automatic": False}

