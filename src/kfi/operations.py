"""Persistent operational telemetry for scheduled KFI jobs.

The table is created idempotently by the job runner. No existing application
tables are modified. Error summaries are truncated and must never contain
credentials or full environment values.
"""
from __future__ import annotations

from functools import wraps
import json
import logging
import time
from datetime import datetime, timezone

LOG = logging.getLogger("kfi.operations")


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
                error_summary = f"{type(exc).__name__}: {str(exc)[:1200]}"
                raise
            finally:
                duration_ms = int((time.monotonic() - monotonic_started) * 1000)
                details = {}
                records_processed = None
                if isinstance(result, dict):
                    details = result
                    records_processed = result.get("records_processed")
                elif isinstance(result, (int, float)):
                    records_processed = int(result)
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
                                        status TEXT NOT NULL CHECK (status IN ('success','failed')),
                                        started_at TIMESTAMPTZ NOT NULL,
                                        finished_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                                        duration_ms BIGINT NOT NULL DEFAULT 0,
                                        records_processed BIGINT,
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
                                    json.dumps(details, default=str)[:12000], error_summary
                                ))
                except Exception:
                    LOG.exception("Could not persist operational telemetry for %s", operation)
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
        safe_error = (error_summary or "")[:500] or None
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
                      json.dumps(details or {}, default=str)[:12000]))
    except Exception:
        LOG.exception("Could not persist provider telemetry for %s", provider)
