"""Dispatch idempotent match-status, prediction-refresh and settlement-correction alerts.

The worker only notifies users who saved a matching team or competition.
It respects per-user in-app/email channel preferences. It does not initiate
payments or send marketing messages.
"""
from __future__ import annotations

import json
import os
import sys
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import psycopg
from psycopg.rows import dict_row

SHARED_SRC = str(Path(__file__).resolve().parents[2] / "src")
if SHARED_SRC not in sys.path:
    sys.path.insert(0, SHARED_SRC)

from kfi.operations import tracked_operation


def _entity_keys(fixture: dict) -> tuple[set[str], set[str]]:
    teams = {
        str(fixture.get(key)).strip()
        for key in ("home_id", "away_id", "home_team", "away_team")
        if fixture.get(key) not in (None, "")
    }
    competitions = {
        str(fixture.get(key)).strip()
        for key in ("league_id", "competition_id", "league", "competition")
        if fixture.get(key) not in (None, "")
    }
    return teams, competitions


def _kickoff_datetime(fixture: dict) -> datetime | None:
    raw = fixture.get("date") or fixture.get("fixture_date") or fixture.get("kickoff_utc")
    if raw:
        try:
            parsed = datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
            if parsed.tzinfo is not None:
                return parsed.astimezone(timezone.utc)
        except ValueError:
            pass
    local_date = fixture.get("date") or fixture.get("fixture_date")
    local_time = fixture.get("kickoff_time_local")
    zone_name = fixture.get("kickoff_timezone") or fixture.get("timezone")
    if local_date and local_time and zone_name:
        try:
            day = date.fromisoformat(str(local_date)[:10])
            clock = time.fromisoformat(str(local_time))
            return datetime.combine(day, clock, tzinfo=ZoneInfo(str(zone_name))).astimezone(timezone.utc)
        except (ValueError, ZoneInfoNotFoundError):
            return None
    return None


def _subscribers(conn, fixture: dict) -> list[dict]:
    teams, competitions = _entity_keys(fixture)
    rows = conn.execute(
        """SELECT DISTINCT w.user_id,
                  COALESCE(p.in_app_enabled, TRUE) AS in_app_enabled,
                  COALESCE(p.email_enabled, FALSE) AS email_enabled,
                  COALESCE(p.match_status, TRUE) AS match_status,
                  COALESCE(p.match_kickoff, TRUE) AS match_kickoff,
                  COALESCE(p.prediction_updates, TRUE) AS prediction_updates,
                  COALESCE(p.settlement_updates, TRUE) AS settlement_updates,
                  COALESCE(p.quiet_hours_enabled, FALSE) AS quiet_hours_enabled,
                  p.quiet_hours_start, p.quiet_hours_end,
                  COALESCE(p.timezone, 'UTC') AS timezone
           FROM kfi_user_watchlist w
           LEFT JOIN kfi_user_alert_preferences p ON p.user_id = w.user_id
           WHERE (w.entity_type = 'team' AND w.entity_key = ANY(%s))
              OR (w.entity_type = 'competition' AND w.entity_key = ANY(%s))""",
        (list(teams), list(competitions)),
    ).fetchall()
    return [dict(row) for row in rows]


def _quiet_until(user: dict, now: datetime | None = None) -> datetime | None:
    if not user.get("quiet_hours_enabled"):
        return None
    start_value, end_value = user.get("quiet_hours_start"), user.get("quiet_hours_end")
    if not start_value or not end_value:
        return None
    start = start_value if isinstance(start_value, time) else time.fromisoformat(str(start_value))
    end = end_value if isinstance(end_value, time) else time.fromisoformat(str(end_value))
    if start == end:
        return None
    now = now or datetime.now(timezone.utc)
    zone_name = str(user.get("timezone") or "UTC")
    try:
        zone = ZoneInfo(zone_name)
    except ZoneInfoNotFoundError:
        zone = ZoneInfo("UTC")
    local_now = now.astimezone(zone)
    local_time = local_now.timetz().replace(tzinfo=None)
    quiet_end = None
    if start < end and start <= local_time < end:
        quiet_end = datetime.combine(local_now.date(), end, tzinfo=zone)
    elif start > end and local_time >= start:
        quiet_end = datetime.combine(local_now.date() + timedelta(days=1), end, tzinfo=zone)
    elif start > end and local_time < end:
        quiet_end = datetime.combine(local_now.date(), end, tzinfo=zone)
    return quiet_end.astimezone(timezone.utc) if quiet_end else None


def _notify(conn, user: dict, *, kind: str, title: str, message: str,
            event_key: str, href: str = "/account") -> bool:
    deliver_after = _quiet_until(user)
    if deliver_after and (user.get("in_app_enabled", True) or user.get("email_enabled", False)):
        conn.execute(
            """INSERT INTO kfi_pending_alerts
               (user_id, notification_type, title, message, href, event_key,
                in_app_enabled, email_enabled, deliver_after)
               VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)
               ON CONFLICT (event_key) DO NOTHING""",
            (user["user_id"], kind, title, message, href, event_key,
             user.get("in_app_enabled", True), user.get("email_enabled", False),
             deliver_after),
        )
        return False
    inserted = False
    if user.get("in_app_enabled", True):
        row = conn.execute(
            """INSERT INTO kfi_notifications
               (user_id, notification_type, title, message, href, event_key)
               VALUES (%s, %s, %s, %s, %s, %s)
               ON CONFLICT (event_key) DO NOTHING
               RETURNING id""",
            (user["user_id"], kind, title, message, href, event_key),
        ).fetchone()
        inserted = bool(row)
    if user.get("email_enabled", False):
        conn.execute(
            """INSERT INTO kfi_email_outbox
               (user_id, template_key, subject, payload, event_key)
               VALUES (%s, %s, %s, %s::jsonb, %s)
               ON CONFLICT (event_key) DO NOTHING""",
            (user["user_id"], kind, title,
             json.dumps({"message": message, "action_url": os.getenv(
                 "KFI_WEB_BASE_URL", "https://richardkyalo.com"
             ).rstrip("/") + href}),
             f"email:{event_key}"),
        )
    return inserted


def process_kickoff_reminders(conn, *, window_minutes: int = 15) -> int:
    now = datetime.now(timezone.utc)
    fixtures = conn.execute(
        """SELECT payload FROM kfi_fixtures
           WHERE UPPER(COALESCE(payload->>'status','')) IN ('NS','TBD','SCHEDULED','TIMED')
           ORDER BY updated_at DESC LIMIT 50000"""
    ).fetchall()
    sent = 0
    for record in fixtures:
        fixture = dict(record["payload"])
        fixture_id = str(fixture.get("fixture_id") or "")
        kickoff = _kickoff_datetime(fixture)
        if not fixture_id or not kickoff:
            continue
        minutes = (kickoff - now).total_seconds() / 60
        if minutes < 0 or minutes > window_minutes:
            continue
        label = f"{fixture.get('home_team', 'Home')} vs {fixture.get('away_team', 'Away')}"
        for user in _subscribers(conn, fixture):
            if not user.get("match_kickoff", True):
                continue
            state = conn.execute(
                """INSERT INTO kfi_user_kickoff_alert_state(user_id,fixture_id,kickoff_at)
                   VALUES (%s,%s,%s) ON CONFLICT DO NOTHING RETURNING user_id""",
                (user["user_id"], fixture_id, kickoff),
            ).fetchone()
            if not state:
                continue
            key = f"match-kickoff:{user['user_id']}:{fixture_id}:{kickoff.isoformat()}"
            sent += int(_notify(
                conn, user, kind="kickoff_alert", title="Kickoff reminder",
                message=f"{label} is scheduled to kick off in about {max(1, round(minutes))} minutes.",
                event_key=key, href=f"/matches/{fixture_id}",
            ))
    conn.commit()
    return sent


def process_match_statuses(conn) -> int:
    sent = 0
    fixtures = conn.execute(
        "SELECT payload FROM kfi_fixtures ORDER BY updated_at DESC LIMIT 50000"
    ).fetchall()
    for record in fixtures:
        fixture = dict(record["payload"])
        fixture_id = str(fixture.get("fixture_id") or "")
        status = str(fixture.get("status") or "").upper()
        if not fixture_id or not status:
            continue
        score = f"{fixture.get('home_goals')}:{fixture.get('away_goals')}"
        prior = conn.execute(
            "SELECT last_status, last_score FROM kfi_fixture_alert_state WHERE fixture_id=%s FOR UPDATE",
            (fixture_id,),
        ).fetchone()
        if not prior:
            conn.execute(
                """INSERT INTO kfi_fixture_alert_state(fixture_id,last_status,last_score)
                   VALUES (%s,%s,%s) ON CONFLICT (fixture_id) DO NOTHING""",
                (fixture_id, status, score),
            )
            continue
        if prior["last_status"] == status and prior["last_score"] == score:
            continue
        conn.execute(
            """UPDATE kfi_fixture_alert_state
               SET last_status=%s,last_score=%s,updated_at=NOW()
               WHERE fixture_id=%s""",
            (status, score, fixture_id),
        )
        for user in _subscribers(conn, fixture):
            if not user.get("match_status", True):
                continue
            label = f"{fixture.get('home_team', 'Home')} vs {fixture.get('away_team', 'Away')}"
            message = f"{label}: match status/result updated to {status} ({score})."
            event = f"match-status:{user['user_id']}:{fixture_id}:{status}:{score}"
            sent += int(_notify(
                conn, user, kind="match_alert", title="Match update",
                message=message, event_key=event,
                href=f"/matches/{fixture_id}",
            ))
    conn.commit()
    return sent


def process_prediction_updates(conn) -> int:
    sent = 0
    rows = conn.execute(
        """SELECT DISTINCT ON (payload->>'fixture_id') payload
           FROM kfi_prediction_ledger
           WHERE COALESCE(payload->>'fixture_id','') <> ''
           ORDER BY payload->>'fixture_id', payload->>'generated_at_utc' DESC"""
    ).fetchall()
    for record in rows:
        prediction = dict(record["payload"])
        fixture_id = str(prediction.get("fixture_id"))
        fixture_row = conn.execute(
            "SELECT payload FROM kfi_fixtures WHERE payload->>'fixture_id'=%s LIMIT 1",
            (fixture_id,),
        ).fetchone()
        if not fixture_row:
            continue
        fixture = dict(fixture_row["payload"])
        prediction_id = str(prediction.get("prediction_id") or prediction.get("generated_at_utc") or "")
        if not prediction_id:
            continue
        for user in _subscribers(conn, fixture):
            if not user.get("prediction_updates", True):
                continue
            prior = conn.execute(
                """SELECT prediction_id FROM kfi_user_prediction_alert_state
                   WHERE user_id=%s AND fixture_id=%s FOR UPDATE""",
                (user["user_id"], fixture_id),
            ).fetchone()
            if prior and prior["prediction_id"] == prediction_id:
                continue
            conn.execute(
                """INSERT INTO kfi_user_prediction_alert_state(user_id,fixture_id,prediction_id)
                   VALUES (%s,%s,%s)
                   ON CONFLICT (user_id,fixture_id) DO UPDATE
                   SET prediction_id=EXCLUDED.prediction_id,updated_at=NOW()""",
                (user["user_id"], fixture_id, prediction_id),
            )
            if prior:
                label = f"{fixture.get('home_team', 'Home')} vs {fixture.get('away_team', 'Away')}"
                event = f"prediction-update:{user['user_id']}:{fixture_id}:{prediction_id}"
                sent += int(_notify(
                    conn, user, kind="prediction_alert", title="Prediction updated",
                    message=f"A new KFI forecast is available for {label}.",
                    event_key=event, href=f"/matches/{fixture_id}",
                ))
    conn.commit()
    return sent


def process_settlement_corrections(conn) -> int:
    exists = conn.execute(
        "SELECT to_regclass('kfi_settlement_history') AS table_name"
    ).fetchone()
    if not exists or not exists.get("table_name"):
        return 0
    events = conn.execute(
        """SELECT payload FROM kfi_settlement_history
           WHERE payload->>'event_type' IN ('settled','corrected')
           ORDER BY updated_at DESC LIMIT 5000"""
    ).fetchall()
    sent = 0
    for record in events:
        event = dict(record["payload"])
        fixture_id = str(event.get("fixture_id") or "")
        fixture_row = conn.execute(
            "SELECT payload FROM kfi_fixtures WHERE payload->>'fixture_id'=%s LIMIT 1",
            (fixture_id,),
        ).fetchone()
        if not fixture_row:
            continue
        fixture = dict(fixture_row["payload"])
        current = event.get("current_actuals") or {}
        label = f"{fixture.get('home_team', 'Home')} vs {fixture.get('away_team', 'Away')}"
        for user in _subscribers(conn, fixture):
            if not user.get("settlement_updates", True):
                continue
            corrected = event.get("event_type") == "corrected"
            kind = "settlement_correction" if corrected else "settlement_update"
            title = "Match result corrected" if corrected else "Prediction settled"
            verb = "was corrected to" if corrected else "was settled as"
            key = f"{kind}:{user['user_id']}:{event.get('event_key')}"
            sent += int(_notify(
                conn, user, kind=kind, title=title,
                message=f"The recorded result for {label} {verb} "
                        f"{current.get('actual_home_goals', '?')}-{current.get('actual_away_goals', '?')}.",
                event_key=key, href=f"/matches/{fixture_id}",
            ))
    conn.commit()
    return sent


def process_pending_alerts(conn) -> int:
    rows = conn.execute(
        """SELECT q.id, q.user_id, q.notification_type, q.title, q.message, q.href,
                  q.event_key,
                  (q.in_app_enabled AND COALESCE(p.in_app_enabled, TRUE)
                    AND CASE q.notification_type
                      WHEN 'match_alert' THEN COALESCE(p.match_status, TRUE)
                      WHEN 'kickoff_alert' THEN COALESCE(p.match_kickoff, TRUE)
                      WHEN 'prediction_alert' THEN COALESCE(p.prediction_updates, TRUE)
                      WHEN 'settlement_update' THEN COALESCE(p.settlement_updates, TRUE)
                      WHEN 'settlement_correction' THEN COALESCE(p.settlement_updates, TRUE)
                      ELSE TRUE END) AS in_app_enabled,
                  (q.email_enabled AND COALESCE(p.email_enabled, FALSE)
                    AND CASE q.notification_type
                      WHEN 'match_alert' THEN COALESCE(p.match_status, TRUE)
                      WHEN 'kickoff_alert' THEN COALESCE(p.match_kickoff, TRUE)
                      WHEN 'prediction_alert' THEN COALESCE(p.prediction_updates, TRUE)
                      WHEN 'settlement_correction' THEN COALESCE(p.settlement_updates, TRUE)
                      ELSE TRUE END) AS email_enabled
           FROM kfi_pending_alerts q
           LEFT JOIN kfi_user_alert_preferences p ON p.user_id=q.user_id
           WHERE q.deliver_after <= NOW()
           ORDER BY q.deliver_after, q.created_at
           LIMIT 200 FOR UPDATE OF q SKIP LOCKED"""
    ).fetchall()
    delivered = 0
    for row in rows:
        item = dict(row)
        if item["in_app_enabled"]:
            conn.execute(
                """INSERT INTO kfi_notifications
                   (user_id, notification_type, title, message, href, event_key)
                   VALUES (%s,%s,%s,%s,%s,%s)
                   ON CONFLICT (event_key) DO NOTHING""",
                (item["user_id"], item["notification_type"], item["title"],
                 item["message"], item["href"], item["event_key"]),
            )
        if item["email_enabled"]:
            conn.execute(
                """INSERT INTO kfi_email_outbox
                   (user_id, template_key, subject, payload, event_key)
                   VALUES (%s,%s,%s,%s::jsonb,%s)
                   ON CONFLICT (event_key) DO NOTHING""",
                (item["user_id"], item["notification_type"], item["title"],
                 json.dumps({"message": item["message"], "action_url": os.getenv(
                     "KFI_WEB_BASE_URL", "https://richardkyalo.com"
                 ).rstrip("/") + item["href"]}),
                 f"email:{item['event_key']}"),
            )
        conn.execute("DELETE FROM kfi_pending_alerts WHERE id=%s", (item["id"],))
        delivered += 1
    conn.commit()
    return delivered


@tracked_operation("match_alert_dispatch")
def run_alert_cycle(conn) -> dict:
    results = {
        "pending_alerts_delivered": process_pending_alerts(conn),
        "kickoff_reminders": process_kickoff_reminders(conn),
        "match_status_notifications": process_match_statuses(conn),
        "prediction_notifications": process_prediction_updates(conn),
        "settlement_correction_notifications": process_settlement_corrections(conn),
    }
    results["records_processed"] = sum(results.values())
    return results


def main() -> int:
    database_url = os.getenv("DATABASE_URL")
    if not database_url:
        print("DATABASE_URL is required.", file=sys.stderr)
        return 2
    with psycopg.connect(database_url, connect_timeout=15, row_factory=dict_row) as conn:
        schema = conn.execute(
            """SELECT to_regclass('kfi_user_watchlist') AS watchlist,
                      to_regclass('kfi_user_alert_preferences') AS preferences,
                      to_regclass('kfi_fixture_alert_state') AS fixture_state,
                      to_regclass('kfi_user_prediction_alert_state') AS prediction_state,
                      to_regclass('kfi_pending_alerts') AS pending_alerts,
                      to_regclass('kfi_user_kickoff_alert_state') AS kickoff_state"""
        ).fetchone()
        if not schema or not all(schema.values()):
            print("Customer alert migrations are not fully applied; skipping this scheduled run.")
            return 0
        result = run_alert_cycle(conn)
    print(result)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
