"""Persistent operational telemetry for scheduled KFI jobs.

The table is created idempotently by the job runner. No existing application
tables are modified. Error summaries are truncated and must never contain
credentials or full environment values.
"""
from __future__ import annotations

from functools import wraps
import json
import math
import logging
import re
import time
from datetime import datetime, timezone

LOG = logging.getLogger("kfi.operations")

SAFE_DETAIL_KEYS = {
    "records_processed", "fixtures_processed", "fixtures_returned",
    "datasets_processed", "alerts_created", "alerts_resolved",
    "queued", "sent", "failed", "skipped", "duration_ms",
    "status", "provider", "operation", "diagnostics",
}


def _safe_telemetry_details(details: dict | None) -> dict:
    """Keep only small operational counters and non-sensitive labels."""
    if not isinstance(details, dict):
        return {}
    safe = {}
    for key, value in details.items():
        normalized = str(key).strip().lower()
        if normalized not in SAFE_DETAIL_KEYS:
            continue
        if isinstance(value, bool):
            safe[normalized] = value
        elif isinstance(value, (int, float)) and not isinstance(value, bool):
            if math.isfinite(float(value)):
                safe[normalized] = max(0, value)
        elif normalized in {"status", "provider", "operation"} and isinstance(value, str):
            safe[normalized] = value[:80]
        elif normalized == "diagnostics" and isinstance(value, str):
            safe[normalized] = value[:2400]
    return safe


def _redact_telemetry_error(value: str | None, limit: int = 500) -> str | None:
    """Remove common credential-bearing values before persisting exception text."""
    if not value:
        return None
    safe = str(value)
    safe = re.sub(r"(?i)(postgres(?:ql)?://)\S+", r"\1[redacted]", safe)
    safe = re.sub(r"(?i)\bBearer\s+\S+", "Bearer [redacted]", safe)
    safe = re.sub(
        r"(?i)\b([\w.-]*(?:password|secret|token|key|authorization))\b\s*[:=]\s*\S+",
        r"\1=[redacted]", safe,
    )
    return safe[:limit] or None


def tracked_operation(operation: str):
    """Record one job execution in PostgreSQL without masking job failures."""
    def decorate(function):
        @wraps(function)
        def wrapped(*args, **kwargs):
            started = datetime.now(timezone.utc)
            monotonic_started = time.monotonic()
            status = "success"
            error_summary = None
            result = None
            try:
                result = function(*args, **kwargs)
                return result
            except Exception as exc:
                status = "failed"
                error_summary = _redact_telemetry_error(f"{type(exc).__name__}: {exc}", 500)
                raise
            finally:
                duration_ms = int((time.monotonic() - monotonic_started) * 1000)
                details = {}
                records_processed = None
                if isinstance(result, dict):
                    details = _safe_telemetry_details(result)
                    candidate_count = result.get("records_processed")
                    if (
                        isinstance(candidate_count, (int, float))
                        and not isinstance(candidate_count, bool)
                        and math.isfinite(float(candidate_count))
                    ):
                        records_processed = max(0, int(candidate_count))
                elif (
                    isinstance(result, (int, float))
                    and not isinstance(result, bool)
                    and math.isfinite(float(result))
                ):
                    records_processed = max(0, int(result))
                try:
                    import os
                    import psycopg
                    url = os.getenv("DATABASE_URL") or os.getenv("SUPABASE_DB_URL")
                    if url:
                        with psycopg.connect(url, connect_timeout=8) as conn:
                            with conn.cursor() as cur:
                                cur.execute("""
                                    CREATE TABLE IF NOT EXISTS kfi_operation_runs (
                                        id BIGSERIAL PRIMARY KEY,
                                        service TEXT NOT NULL,
                                        operation TEXT NOT NULL,
                                        status TEXT NOT NULL CONSTRAINT kfi_operation_runs_status_check CHECK (status IN ('success','failed')),
                                        started_at TIMESTAMPTZ NOT NULL,
                                        finished_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                                        duration_ms BIGINT NOT NULL DEFAULT 0 CONSTRAINT kfi_operation_runs_duration_nonnegative CHECK (duration_ms >= 0),
                                        records_processed BIGINT CONSTRAINT kfi_operation_runs_records_nonnegative CHECK (records_processed IS NULL OR records_processed >= 0),
                                        details JSONB NOT NULL DEFAULT '{}'::jsonb,
                                        error_summary TEXT
                                    )
                                """)
                                cur.execute("""
                                    INSERT INTO kfi_operation_runs
                                      (service, operation, status, started_at, finished_at,
                                       duration_ms, records_processed, details, error_summary)
                                    VALUES ('github-actions', %s, %s, %s, NOW(), %s, %s, %s::jsonb, %s)
                                """, (
                                    operation, status, started, duration_ms, records_processed,
                                    json.dumps(details, default=str)[:4000], error_summary
                                ))
                except Exception:
                    LOG.warning("Could not persist operational telemetry for %s; the worker result is unchanged.", operation)
        return wrapped
    return decorate


def record_provider_run(provider: str, operation: str, status: str, started_at,
                        duration_ms: int, fixtures_returned: int = 0,
                        error_summary: str | None = None, details: dict | None = None):
    """Persist provider request telemetry; never store credentials or raw responses."""
    try:
        import os
        import psycopg
        url = os.getenv("DATABASE_URL") or os.getenv("SUPABASE_DB_URL")
        if not url:
            return
        safe_error = _redact_telemetry_error(error_summary, 500)
        with psycopg.connect(url, connect_timeout=8) as conn:
            with conn.cursor() as cur:
                cur.execute("""
                    CREATE TABLE IF NOT EXISTS kfi_provider_runs (
                        id BIGSERIAL PRIMARY KEY,
                        provider TEXT NOT NULL,
                        operation TEXT NOT NULL,
                        status TEXT NOT NULL CHECK (status IN ('success','partial','failed')),
                        started_at TIMESTAMPTZ NOT NULL,
                        finished_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                        duration_ms BIGINT NOT NULL DEFAULT 0,
                        fixtures_returned BIGINT NOT NULL DEFAULT 0,
                        error_summary TEXT,
                        details JSONB NOT NULL DEFAULT '{}'::jsonb
                    )
                """)
                cur.execute("""
                    INSERT INTO kfi_provider_runs
                      (provider, operation, status, started_at, finished_at,
                       duration_ms, fixtures_returned, error_summary, details)
                    VALUES (%s,%s,%s,%s,NOW(),%s,%s,%s,%s::jsonb)
                """, (provider, operation, status, started_at, max(0, int(duration_ms)),
                      max(0, int(fixtures_returned)), safe_error,
                      json.dumps(_safe_telemetry_details(details), default=str)[:4000]))
    except Exception:
        LOG.warning("Could not persist provider telemetry for %s; ingestion result is unchanged.", provider)
