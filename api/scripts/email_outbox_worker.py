"""Deliver queued KFI customer emails through Resend.

Required environment:
DATABASE_URL, SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY,
RESEND_API_KEY, EMAIL_FROM.

Schedule every 1-5 minutes. Email is sent only for rows explicitly placed
in kfi_email_outbox by application events. Retries use bounded exponential
backoff; this worker never sends payment requests or initiates charges.
"""
from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx
import psycopg
from psycopg.rows import dict_row

SHARED_SRC = str(Path(__file__).resolve().parents[2] / "src")
if SHARED_SRC not in sys.path:
    sys.path.insert(0, SHARED_SRC)

from kfi.operations import tracked_operation

MAX_ATTEMPTS = 5


def _html(subject: str, payload: dict, *, marketing: bool = False) -> str:
    # Escape all untrusted content before including it in an email.
    from html import escape
    message = escape(str(payload.get("message", ""))).replace("\n", "<br>")
    action_url = str(payload.get("action_url", "https://kfi.example/account"))
    if not action_url.startswith(("https://", "http://")):
        action_url = "https://kfi.example/account"
    unsubscribe_url = str(payload.get("unsubscribe_url", ""))
    unsubscribe_link = ""
    if marketing and unsubscribe_url.startswith(("https://", "http://")):
        unsubscribe_link = (
            '<p style="font-size:12px;color:#667">To stop receiving marketing emails, '
            + f'<a href="{escape(unsubscribe_url, quote=True)}">unsubscribe here</a>.</p>'
        )
    footer = (
        '<p style="color:#667">You are receiving this marketing email because you opted in to KFI updates.</p>'
        if marketing else
        '<p style="color:#667">You received this message because of activity on your KFI account.</p>'
    )
    return (
        '<div style="font-family:Arial,sans-serif;max-width:600px;margin:auto">'
        + '<h2>Kyalo Football Intelligence</h2>'
        + f'<h3>{escape(subject)}</h3><p>{message}</p>'
        + f'<p><a href="{escape(action_url, quote=True)}">Open your KFI account</a></p>'
        + footer + unsubscribe_link + '</div>'
    )

@tracked_operation("email_outbox_delivery")
def deliver_batch(conn, client: httpx.Client, *, api_key: str, sender: str,
                  supabase_url: str, service_role_key: str, limit: int = 25) -> dict:
    rows = conn.execute(
        """SELECT o.id, o.user_id, o.recipient_email, o.subject, o.payload,
                  o.attempts, o.template_key, o.marketing_campaign_id,
                  c.status AS campaign_status, c.starts_at, c.ends_at,
                  COALESCE(p.email_marketing_opt_in,FALSE) AS email_marketing_opt_in,
                  COALESCE(ap.email_enabled,FALSE) AS alert_email_enabled,
                  COALESCE(ap.match_status,TRUE) AS alert_match_status,
                  COALESCE(ap.match_kickoff,TRUE) AS alert_match_kickoff,
                  COALESCE(ap.prediction_updates,TRUE) AS alert_prediction_updates,
                  COALESCE(ap.settlement_updates,TRUE) AS alert_settlement_updates
           FROM kfi_email_outbox o
           LEFT JOIN kfi_marketing_campaigns c ON c.id=o.marketing_campaign_id
           LEFT JOIN kfi_marketing_preferences p ON p.user_id=o.user_id
           LEFT JOIN kfi_user_alert_preferences ap ON ap.user_id=o.user_id
           WHERE (
                 o.status IN ('queued','failed')
                 OR (o.status='sending' AND o.updated_at < NOW()-INTERVAL '15 minutes')
             )
             AND o.attempts < %s
             AND o.next_attempt_at <= NOW()
             AND (o.marketing_campaign_id IS NULL OR
                  (c.status='active'
                   AND (c.starts_at IS NULL OR c.starts_at<=NOW())
                   AND (c.ends_at IS NULL OR c.ends_at>NOW())))
           ORDER BY o.created_at LIMIT %s FOR UPDATE OF o SKIP LOCKED""",
        (MAX_ATTEMPTS, limit),
    ).fetchall()
    if not rows:
        conn.commit()
        return {"sent": 0, "failed": 0, "skipped": 0, "processed": 0}

    # Claim the batch before making network calls. The short transaction releases
    # row locks immediately; updated_at acts as a lease timestamp so abandoned
    # 'sending' rows can be recovered after 15 minutes.
    conn.execute(
        """UPDATE kfi_email_outbox
           SET status='sending', updated_at=NOW()
           WHERE id = ANY(%s)""",
        ([row["id"] for row in rows],),
    )
    conn.commit()

    sent = failed = skipped = 0
    for row in rows:
        alert_preferences = {
            "match_alert": row.get("alert_match_status", True),
            "kickoff_alert": row.get("alert_match_kickoff", True),
            "prediction_alert": row.get("alert_prediction_updates", True),
            "settlement_update": row.get("alert_settlement_updates", True),
            "settlement_correction": row.get("alert_settlement_updates", True),
            # Operations/system notices are sent only while the administrator's
            # explicit email-alert preference remains enabled.
            "system": row.get("alert_email_enabled", False),
        }
        if row.get("template_key") in alert_preferences and (
            not row.get("alert_email_enabled", False)
            or not alert_preferences[row["template_key"]]
        ):
            conn.execute(
                """UPDATE kfi_email_outbox SET status='failed', attempts=%s,
                   last_error='Customer alert email preference disabled before delivery',
                   updated_at=NOW() WHERE id=%s""",
                (MAX_ATTEMPTS, row["id"]),
            )
            skipped += 1
            continue
        if row.get("marketing_campaign_id"):
            consent = conn.execute(
                "SELECT email_marketing_opt_in FROM kfi_marketing_preferences WHERE user_id=%s FOR UPDATE",
                (row["user_id"],),
            ).fetchone()
            campaign = conn.execute(
                "SELECT status,starts_at,ends_at FROM kfi_marketing_campaigns WHERE id=%s FOR SHARE",
                (row["marketing_campaign_id"],),
            ).fetchone()
            if not consent or not consent["email_marketing_opt_in"]:
                conn.execute(
                    """UPDATE kfi_email_outbox SET status='failed',attempts=%s,
                       last_error='Marketing consent withdrawn before delivery',updated_at=NOW()
                       WHERE id=%s""", (MAX_ATTEMPTS,row["id"]),
                )
                skipped += 1
                continue
            now = datetime.now(timezone.utc)
            if (not campaign or campaign["status"] != "active"
                or (campaign["starts_at"] and campaign["starts_at"] > now)
                or (campaign["ends_at"] and campaign["ends_at"] <= now)):
                conn.execute(
                    """UPDATE kfi_email_outbox SET next_attempt_at=NOW()+INTERVAL '5 minutes',
                       updated_at=NOW() WHERE id=%s""", (row["id"],),
                )
                skipped += 1
                continue
        recipient = row["recipient_email"]
        if not recipient:
            auth = client.get(
                f"{supabase_url.rstrip('/')}/auth/v1/admin/users/{row['user_id']}",
                headers={"Authorization": f"Bearer {service_role_key}",
                         "apikey": service_role_key},
            )
            if auth.status_code == 200:
                recipient = (auth.json().get("user") or auth.json()).get("email")
        if not recipient:
            conn.execute(
                """UPDATE kfi_email_outbox SET status='failed', attempts=attempts+1,
                   last_error='Customer email could not be resolved', updated_at=NOW(),
                   next_attempt_at=NOW()+INTERVAL '1 day' WHERE id=%s""",
                (row["id"],),
            )
            skipped += 1
            continue
        payload = row["payload"] if isinstance(row["payload"], dict) else json.loads(row["payload"] or "{}")
        try:
            response = client.post(
                "https://api.resend.com/emails",
                headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
                json={"from": sender, "to": [recipient], "subject": row["subject"],
                      "html": _html(row["subject"], payload, marketing=row["template_key"] == "marketing_campaign")},
            )
            if response.status_code >= 300:
                raise RuntimeError(f"Resend returned HTTP {response.status_code}")
            conn.execute(
                """UPDATE kfi_email_outbox SET recipient_email=%s,status='sent',
                   attempts=attempts+1,sent_at=NOW(),updated_at=NOW(),last_error=NULL
                   WHERE id=%s""", (recipient, row["id"]),
            )
            if row.get("marketing_campaign_id"):
                conn.execute(
                    """INSERT INTO kfi_marketing_events
                       (campaign_id,event_type,event_key,user_id,channel,metadata)
                       VALUES (%s,'sent',%s,%s,'email',%s::jsonb)
                       ON CONFLICT (event_key) DO NOTHING""",
                    (row["marketing_campaign_id"], f"marketing-email-sent:{row['id']}",
                     row["user_id"], json.dumps({"outbox_id": str(row["id"])})),
                )
            sent += 1
        except (httpx.HTTPError, RuntimeError, ValueError) as exc:
            attempts = int(row["attempts"]) + 1
            delay_minutes = min(1440, 2 ** attempts * 5)
            conn.execute(
                """UPDATE kfi_email_outbox SET recipient_email=%s,status='failed',
                   attempts=%s,last_error=%s,next_attempt_at=%s,updated_at=NOW()
                   WHERE id=%s""",
                (recipient, attempts, str(exc)[:500],
                 datetime.now(timezone.utc) + timedelta(minutes=delay_minutes), row["id"]),
            )
            failed += 1
    conn.commit()
    return {"sent": sent, "failed": failed, "skipped": skipped, "processed": len(rows)}


def main() -> int:
    required = ["DATABASE_URL", "SUPABASE_URL", "SUPABASE_SERVICE_ROLE_KEY", "RESEND_API_KEY", "EMAIL_FROM"]
    missing = [key for key in required if not os.environ.get(key)]
    if missing:
        print("Missing required environment variables: " + ", ".join(missing), file=sys.stderr)
        return 2
    with psycopg.connect(os.environ["DATABASE_URL"], connect_timeout=10, row_factory=dict_row) as conn:
        preferences_table = conn.execute(
            "SELECT to_regclass('kfi_user_alert_preferences') AS table_name"
        ).fetchone()
        if not preferences_table or not preferences_table.get("table_name"):
            print("Customer alert preference migration is not applied; skipping email delivery.")
            return 0
        with httpx.Client(timeout=20) as client:
            result = deliver_batch(
                conn, client, api_key=os.environ["RESEND_API_KEY"], sender=os.environ["EMAIL_FROM"],
                supabase_url=os.environ["SUPABASE_URL"],
                service_role_key=os.environ["SUPABASE_SERVICE_ROLE_KEY"],
            )
    print(result)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
