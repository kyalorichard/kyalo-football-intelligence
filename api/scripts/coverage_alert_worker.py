"""Create idempotent operations alerts from KFI provider and catalogue coverage.

This worker writes only to KFI's internal notification and email outbox tables.
It does not send email directly. The existing email_outbox_worker handles
delivery after opt-in and provider configuration are verified.
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
from pathlib import Path

import psycopg
from psycopg.rows import dict_row

SHARED_SRC = str(Path(__file__).resolve().parents[2] / "src")
if SHARED_SRC not in sys.path:
    sys.path.insert(0, SHARED_SRC)

from kfi.operations import tracked_operation

OPS_ROLES = ("super_admin", "operations_admin")
FAILED_DATASET_STATES = {"download_failed", "parse_failed"}
WARNING_DATASET_STATES = {"missing", "empty", "no_fixture_records"}


def _fingerprint(payload: dict) -> str:
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()[:24]


def build_coverage_alerts(coverage: dict) -> list[dict]:
    """Convert coverage telemetry into stable, actionable alert records."""
    alerts = []
    for provider in coverage.get("provider_health", []):
        severity = provider.get("alert_status")
        if severity not in {"critical", "warning"}:
            continue
        name = str(provider.get("provider") or "unknown").strip()
        reasons = sorted(set(provider.get("alert_reasons") or []))
        status = str(provider.get("latest_status") or "unknown")
        details = {
            "provider": name,
            "severity": severity,
            "latest_status": status,
            "alert_reasons": reasons,
        }
        title = f"Provider {name}: {severity.upper()} health alert"
        reason_text = ", ".join(reasons) if reasons else "provider health requires review"
        message = (
            f"{name} reported {status}; {reason_text}. "
            f"Latest error: {provider.get('latest_error') or 'not supplied'}"
        )
        key = f"provider:{name.lower().replace(' ', '_')}"
        alerts.append({
            "alert_key": key,
            "fingerprint": _fingerprint(details),
            "severity": severity,
            "title": title[:160],
            "message": message[:1000],
            "href": "/coverage",
        })

    for dataset in coverage.get("catalogue_coverage", []):
        status = str(dataset.get("status") or "").lower()
        if status not in FAILED_DATASET_STATES | WARNING_DATASET_STATES:
            continue
        severity = "critical" if status in FAILED_DATASET_STATES else "warning"
        season = str(dataset.get("season") or "unknown")
        code = str(dataset.get("competition_code") or "unknown")
        dataset_url = str(dataset.get("dataset_url") or "")
        details = {
            "dataset_url": dataset_url,
            "status": status,
            "error_type": dataset.get("error_type"),
        }
        key_hash = hashlib.sha256(dataset_url.encode("utf-8")).hexdigest()[:20]
        key = f"dataset:{key_hash}"
        title = f"Historical dataset {status.replace('_', ' ')}"
        message = (
            f"OpenFootball dataset {code} ({season}) reported {status}. "
            f"Error type: {dataset.get('error_type') or 'not supplied'}. "
            "Review the source run and historical fixture coverage."
        )
        alerts.append({
            "alert_key": key,
            "fingerprint": _fingerprint(details),
            "severity": severity,
            "title": title[:160],
            "message": message[:1000],
            "href": "/coverage",
        })
    return sorted(alerts, key=lambda item: item["alert_key"])


def _notify_admins(conn, admins: list[dict], alert: dict, *, recovered: bool = False) -> int:
    title = (
        f"Coverage recovered: {alert['title']}"
        if recovered else alert["title"]
    )[:160]
    message = (
        f"The issue is no longer present in the latest coverage snapshot. "
        f"Previous alert: {alert['message']}"
        if recovered else alert["message"]
    )[:1000]
    event_prefix = "coverage-recovered" if recovered else "coverage-alert"
    event_key = f"{event_prefix}:{alert['alert_key']}:{alert['fingerprint']}:{alert['episode_id']}"
    queued = 0
    web_base = os.getenv("KFI_WEB_BASE_URL", "http://localhost:3000").rstrip("/")
    for admin in admins:
        user_id = admin["user_id"]
        if admin.get("in_app_enabled", True):
            conn.execute(
                """INSERT INTO kfi_notifications
                   (user_id, notification_type, title, message, href, event_key)
                   VALUES (%s, 'system', %s, %s, %s, %s)
                   ON CONFLICT (event_key) DO NOTHING""",
                (user_id, title, message, alert.get("href", "/coverage"), f"{event_key}:{user_id}"),
            )
            queued += 1
        if admin.get("email_enabled", False):
            conn.execute(
                """INSERT INTO kfi_email_outbox
                   (user_id, template_key, subject, payload, event_key)
                   VALUES (%s, 'system', %s, %s::jsonb, %s)
                   ON CONFLICT (event_key) DO NOTHING""",
                (
                    user_id, title,
                    json.dumps({
                        "message": message,
                        "action_url": f"{web_base}{alert.get('href', '/coverage')}",
                    }),
                    f"email:{event_key}:{user_id}",
                ),
            )
            queued += 1
    return queued


def dispatch_coverage_alerts(conn, coverage: dict) -> dict:
    """Persist active alert state, notify on new/changed issues, and send recovery notices."""
    admins = conn.execute(
        """SELECT a.user_id,
                  COALESCE(p.in_app_enabled, TRUE) AS in_app_enabled,
                  COALESCE(p.email_enabled, FALSE) AS email_enabled
           FROM kfi_admin_users a
           LEFT JOIN kfi_user_alert_preferences p ON p.user_id=a.user_id
           WHERE a.status='active' AND a.role = ANY(%s)
           ORDER BY a.user_id""",
        (list(OPS_ROLES),),
    ).fetchall()
    admins = [dict(row) for row in admins]
    current = {item["alert_key"]: item for item in build_coverage_alerts(coverage)}
    prior_rows = conn.execute(
        """SELECT alert_key, fingerprint, episode_id, severity, title, message, href, last_notified_at
           FROM kfi_coverage_alert_state
           WHERE resolved_at IS NULL
           FOR UPDATE"""
    ).fetchall()
    prior = {row["alert_key"]: dict(row) for row in prior_rows}
    notified = 0
    opened = changed = recovered = 0

    for key, alert in current.items():
        previous = prior.get(key)
        is_new_version = (
            previous is None
            or previous["fingerprint"] != alert["fingerprint"]
        )
        should_notify = is_new_version or (
            previous is not None and previous.get("last_notified_at") is None
        )
        state_row = conn.execute(
            """INSERT INTO kfi_coverage_alert_state
               (alert_key, fingerprint, severity, title, message, href,
                first_seen_at, last_seen_at, resolved_at, last_notified_at)
               VALUES (%s,%s,%s,%s,%s,%s,NOW(),NOW(),NULL,%s)
               ON CONFLICT (alert_key) DO UPDATE SET
                 fingerprint=EXCLUDED.fingerprint,
                 episode_id=CASE
                   WHEN kfi_coverage_alert_state.resolved_at IS NOT NULL
                     OR kfi_coverage_alert_state.fingerprint <> EXCLUDED.fingerprint
                   THEN gen_random_uuid() ELSE kfi_coverage_alert_state.episode_id END,
                 severity=EXCLUDED.severity,
                 title=EXCLUDED.title,
                 message=EXCLUDED.message,
                 href=EXCLUDED.href,
                 first_seen_at=CASE
                   WHEN kfi_coverage_alert_state.resolved_at IS NOT NULL
                     OR kfi_coverage_alert_state.fingerprint <> EXCLUDED.fingerprint
                   THEN NOW() ELSE kfi_coverage_alert_state.first_seen_at END,
                 last_seen_at=NOW(),
                 resolved_at=NULL,
                 last_notified_at=CASE
                   WHEN kfi_coverage_alert_state.resolved_at IS NOT NULL
                     OR kfi_coverage_alert_state.fingerprint <> EXCLUDED.fingerprint
                   THEN EXCLUDED.last_notified_at
                   ELSE COALESCE(kfi_coverage_alert_state.last_notified_at,
                                  EXCLUDED.last_notified_at) END
               RETURNING episode_id""",
            (
                key, alert["fingerprint"], alert["severity"], alert["title"],
                alert["message"], alert["href"],
                # Set only after a notification is queued below.
                previous.get("last_notified_at") if previous and not is_new_version else None,
            ),
        ).fetchone()
        alert_for_episode = {**alert, "episode_id": state_row["episode_id"]}
        if should_notify:
            if previous is None:
                opened += 1
            elif previous["fingerprint"] != alert["fingerprint"]:
                changed += 1
            if admins:
                queued_for_alert = _notify_admins(conn, admins, alert_for_episode)
                notified += queued_for_alert
                if queued_for_alert:
                    conn.execute(
                        """UPDATE kfi_coverage_alert_state
                           SET last_notified_at=NOW() WHERE alert_key=%s""",
                        (key,),
                    )

    for key, previous in prior.items():
        if key in current:
            continue
        conn.execute(
            """UPDATE kfi_coverage_alert_state
               SET resolved_at=NOW(), last_seen_at=NOW()
               WHERE alert_key=%s AND resolved_at IS NULL""",
            (key,),
        )
        recovered += 1
        if admins:
            notified += _notify_admins(conn, admins, previous, recovered=True)

    conn.commit()
    return {
        "active_alerts": len(current),
        "new_alerts": opened,
        "changed_alerts": changed,
        "recovered_alerts": recovered,
        "admin_notifications_queued": notified,
        "active_operations_admins": len(admins),
    }


@tracked_operation("coverage_operations_alerts")
def run_coverage_cycle(conn, coverage_reader) -> dict:
    snapshot = coverage_reader(conn=conn)
    result = dispatch_coverage_alerts(conn, snapshot)
    return {
        **result,
        "records_processed": (
            int(result.get("new_alerts", 0))
            + int(result.get("changed_alerts", 0))
            + int(result.get("recovered_alerts", 0))
        ),
    }


def main() -> int:
    environment = os.getenv("KFI_ENVIRONMENT", "local").strip().lower()
    if environment in {"prod", "production"} and os.getenv("KFI_ALLOW_PRODUCTION_COVERAGE_ALERTS") != "true":
        print("Refusing production execution without KFI_ALLOW_PRODUCTION_COVERAGE_ALERTS=true.", file=sys.stderr)
        return 3
    database_url = os.getenv("DATABASE_URL")
    if not database_url:
        print("DATABASE_URL is required.", file=sys.stderr)
        return 2
    from app.main import coverage

    with psycopg.connect(database_url, connect_timeout=15, row_factory=dict_row) as conn:
        migration = conn.execute(
            "SELECT to_regclass('public.kfi_coverage_alert_state') AS table_name"
        ).fetchone()
        if not migration or not migration.get("table_name"):
            print("Coverage operations migration is not applied; no alerts queued.")
            return 0
        lock = conn.execute(
            "SELECT pg_try_advisory_lock(hashtext('kfi_coverage_alert_worker')) AS acquired"
        ).fetchone()
        if not lock or not lock.get("acquired"):
            print("Another coverage operations worker is already running; skipping.")
            return 0
        try:
            result = run_coverage_cycle(conn, coverage)
        finally:
            conn.execute(
                "SELECT pg_advisory_unlock(hashtext('kfi_coverage_alert_worker'))"
            )
            conn.commit()
    print(result)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
