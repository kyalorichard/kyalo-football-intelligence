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

import httpx
import psycopg
from psycopg.rows import dict_row

MAX_ATTEMPTS = 5


def _html(subject: str, payload: dict) -> str:
    # Escape all untrusted content before including it in an email.
    from html import escape
    message = escape(str(payload.get("message", ""))).replace("\n", "<br>")
    action_url = str(payload.get("action_url", "https://kfi.example/account"))
    if not action_url.startswith(("https://", "http://")):
        action_url = "https://kfi.example/account"
    return (
        '<div style="font-family:Arial,sans-serif;max-width:600px;margin:auto">'
        '<h2>Kyalo Football Intelligence</h2>'
        f'<h3>{escape(subject)}</h3><p>{message}</p>'
        f'<p><a href="{escape(action_url, quote=True)}">Open your KFI account</a></p>'
        '<p style="color:#667">You received this message because of activity on your KFI account.</p>'
        '</div>'
    )


def deliver_batch(conn, client: httpx.Client, *, api_key: str, sender: str,
                  supabase_url: str, service_role_key: str, limit: int = 25) -> dict:
    rows = conn.execute(
        """SELECT id, user_id, recipient_email, subject, payload, attempts
           FROM kfi_email_outbox
           WHERE status IN ('queued','failed') AND attempts < %s
             AND next_attempt_at <= NOW()
           ORDER BY created_at FOR UPDATE SKIP LOCKED LIMIT %s""",
        (MAX_ATTEMPTS, limit),
    ).fetchall()
    sent = failed = skipped = 0
    for row in rows:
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
                      "html": _html(row["subject"], payload)},
            )
            if response.status_code >= 300:
                raise RuntimeError(f"Resend returned HTTP {response.status_code}")
            conn.execute(
                """UPDATE kfi_email_outbox SET recipient_email=%s,status='sent',
                   attempts=attempts+1,sent_at=NOW(),updated_at=NOW(),last_error=NULL
                   WHERE id=%s""", (recipient, row["id"]),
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
