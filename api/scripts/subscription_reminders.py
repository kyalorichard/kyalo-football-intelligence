"""Process subscription expiry, in-app reminders and queued email events.

Run once daily in UTC:
    DATABASE_URL=... PYTHONPATH=api python api/scripts/subscription_reminders.py

This job does not charge customers or automatically renew subscriptions.
Expiry emails are queued for the separate email_outbox_worker.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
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

REMINDER_DAYS = (7, 3, 1)


@tracked_operation("subscription_lifecycle_reminders")
def create_expiry_reminders(conn, now: datetime | None = None) -> int:
    """Insert due reminders and return the number newly created.

    A distinct event key per subscription period and lead time makes retries
    safe, while allowing reminders for a later renewed billing period.
    """
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        raise ValueError("now must be timezone-aware")
    today_utc = now.astimezone(timezone.utc).date()
    # Expire ended terms explicitly so operational reports and admin queues agree
    # with the access checks, which already deny expired periods.
    expired_rows = conn.execute(
        """UPDATE kfi_subscriptions
           SET status='inactive', updated_at=NOW()
           WHERE status='active' AND current_period_end IS NOT NULL
             AND current_period_end <= %s
           RETURNING id,user_id,plan,current_period_end""",
        (now,),
    ).fetchall()
    for expired in expired_rows:
        event_key = f"subscription-expired:{expired['id']}:{expired['current_period_end'].isoformat()}"
        message = f"Your {expired['plan']} membership has expired. Choose a plan to restore premium access."
        conn.execute(
            """INSERT INTO kfi_notifications
               (user_id,notification_type,title,message,href,event_key)
               VALUES (%s,'subscription_expiry','Membership expired',%s,'/subscribe',%s)
               ON CONFLICT (event_key) DO NOTHING""",
            (expired["user_id"],message,event_key),
        )
        conn.execute(
            """INSERT INTO kfi_email_outbox
               (user_id,template_key,subject,payload,event_key)
               VALUES (%s,'subscription_expiry','Your KFI membership has expired',%s::jsonb,%s)
               ON CONFLICT (event_key) DO NOTHING""",
            (expired["user_id"],
             json.dumps({"message":message,"action_url":os.environ.get("KFI_WEB_BASE_URL","https://kfi.example").rstrip("/")+"/subscribe"}),
             f"email:{event_key}"),
        )
    target_dates = [today_utc + timedelta(days=days) for days in REMINDER_DAYS]
    rows = conn.execute(
        """SELECT id, user_id, plan, current_period_end
           FROM kfi_subscriptions
           WHERE status = 'active'
             AND current_period_end IS NOT NULL
             AND (current_period_end AT TIME ZONE 'UTC')::date = ANY(%s::date[])
           ORDER BY current_period_end""",
        (target_dates,),
    ).fetchall()

    created = 0
    for row in rows:
        expiry = row["current_period_end"]
        if expiry.tzinfo is None:
            expiry = expiry.replace(tzinfo=timezone.utc)
        expiry_date = expiry.astimezone(timezone.utc).date()
        days_left = (expiry_date - today_utc).days
        if days_left not in REMINDER_DAYS:
            continue
        period_key = expiry.astimezone(timezone.utc).isoformat()
        reminder_title = "Membership expiry reminder"
        reminder_message = (
            f"Your {row['plan']} membership is scheduled to expire on "
            f"{expiry_date.isoformat()}. Renew before expiry to maintain access."
        )
        reminder_key = f"subscription-expiry:{row['id']}:{period_key}:{days_left}d"
        result = conn.execute(
            """INSERT INTO kfi_notifications
               (user_id, notification_type, title, message, href, event_key)
               VALUES (%s, 'subscription_expiry', %s, %s, '/account', %s)
               ON CONFLICT (event_key) DO NOTHING""",
            (row["user_id"], reminder_title, reminder_message, reminder_key),
        )
        conn.execute(
            """INSERT INTO kfi_email_outbox
               (user_id,template_key,subject,payload,event_key)
               VALUES (%s,'subscription_expiry',%s,%s::jsonb,%s)
               ON CONFLICT (event_key) DO NOTHING""",
            (row["user_id"],reminder_title,
             json.dumps({"message":reminder_message,
                         "action_url":os.environ.get("KFI_WEB_BASE_URL","https://kfi.example").rstrip("/")+"/subscribe"}),
             f"email:{reminder_key}"),
        )
        created += max(0, result.rowcount)
    conn.commit()
    return created


def main() -> int:
    database_url = os.environ.get("DATABASE_URL", "").strip()
    if not database_url:
        print("DATABASE_URL is required.", file=sys.stderr)
        return 2
    with psycopg.connect(database_url, connect_timeout=10, row_factory=dict_row) as conn:
        created = create_expiry_reminders(conn)
    print(f"Created {created} subscription expiry reminder(s).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
