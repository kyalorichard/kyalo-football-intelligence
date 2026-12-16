"""Production-safe, aggregate-only KFI database audit.

This utility enforces a PostgreSQL READ ONLY transaction and executes SELECTs only.
It deliberately excludes customer-level data and never changes production state.
"""
from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timezone

REQUIRED_TABLES = (
    "kfi_fixtures", "kfi_prediction_ledger", "kfi_fixture_adjudications",
    "kfi_feature_snapshots", "kfi_model_experiments", "kfi_model_registry",
    "kfi_model_registry_audit", "kfi_model_comparisons", "kfi_model_artifacts",
    "kfi_model_serving_audit", "kfi_model_serving_pointers",
    "kfi_historical_recovery_jobs", "kfi_historical_recovery_dataset_runs",
    "kfi_subscriptions", "kfi_payment_orders", "kfi_payment_events",
    "kfi_payment_reconciliations", "kfi_admin_users", "kfi_admin_audit_log",
    "kfi_ad_campaigns", "kfi_ad_events", "kfi_advertiser_invoices",
    "kfi_user_watchlist", "kfi_user_alert_preferences",
    "kfi_fixture_alert_state", "kfi_user_prediction_alert_state",
    "kfi_pending_alerts", "kfi_user_kickoff_alert_state",
    "kfi_user_saved_predictions", "kfi_notifications", "kfi_email_outbox",
    "kfi_ai_team_aliases", "kfi_coverage_alert_state", "kfi_operation_runs",
)
COUNT_TABLES = (
    "kfi_fixtures", "kfi_prediction_ledger", "kfi_feature_snapshots",
    "kfi_model_experiments", "kfi_model_registry", "kfi_model_artifacts",
    "kfi_subscriptions", "kfi_payment_orders", "kfi_payment_events",
    "kfi_admin_users", "kfi_ad_campaigns", "kfi_email_outbox",
    "kfi_pending_alerts", "kfi_operation_runs",
)


def main() -> int:
    environment = os.getenv("KFI_ENVIRONMENT", "").strip().lower()
    if environment != "production":
        raise SystemExit("Refusing production audit: KFI_ENVIRONMENT must equal production.")
    database_url = os.getenv("DATABASE_URL", "").strip()
    if not database_url:
        raise SystemExit("DATABASE_URL is required; configure the existing production DB secret.")
    if os.getenv("KFI_AUDIT_ACKNOWLEDGE_READ_ONLY") != "true":
        raise SystemExit("Set KFI_AUDIT_ACKNOWLEDGE_READ_ONLY=true to confirm this read-only audit.")

    import psycopg
    from psycopg.rows import dict_row

    report = {
        "environment": "production",
        "audited_at_utc": datetime.now(timezone.utc).isoformat(),
        "execution_mode": "postgresql_read_only_transaction",
        "customer_level_data_included": False,
        "checks": {},
        "warnings": [],
    }

    with psycopg.connect(database_url, row_factory=dict_row, connect_timeout=10) as conn:
        # Must be the first command in the transaction. PostgreSQL rejects writes
        # for the entire transaction, even if a later code change is introduced.
        conn.execute("SET TRANSACTION READ ONLY")
        conn.execute("SET LOCAL statement_timeout = '20s'")
        conn.execute("SET LOCAL lock_timeout = '3s'")
        read_only = conn.execute("SHOW transaction_read_only").fetchone()["transaction_read_only"]
        if str(read_only).lower() not in {"on", "true", "1"}:
            raise RuntimeError("Database did not confirm a read-only transaction.")

        existing = {
            row["table_name"] for row in conn.execute(
                """SELECT table_name FROM information_schema.tables
                   WHERE table_schema='public' AND table_name = ANY(%s)""",
                (list(REQUIRED_TABLES),),
            ).fetchall()
        }
        missing = sorted(set(REQUIRED_TABLES) - existing)
        report["checks"]["schema"] = {
            "status": "pass" if not missing else "attention_required",
            "required_tables": len(REQUIRED_TABLES),
            "present_tables": len(existing),
            "missing_tables": missing,
        }

        counts = {}
        for table in COUNT_TABLES:
            if table in existing:
                counts[table] = int(conn.execute(
                    f'SELECT COUNT(*) AS n FROM public."{table}"'
                ).fetchone()["n"])
        report["checks"]["table_volumes"] = counts

        if "kfi_fixtures" in existing:
            fixture_row = conn.execute(
                """SELECT COUNT(*) AS fixtures,
                          COUNT(DISTINCT NULLIF(payload->>'season','')) AS seasons,
                          COUNT(DISTINCT COALESCE(NULLIF(payload->>'league',''),
                                                  NULLIF(payload->>'competition',''))) AS competitions,
                          COUNT(DISTINCT NULLIF(payload->>'country','')) AS countries
                   FROM public.kfi_fixtures"""
            ).fetchone()
            fixtures = int(fixture_row["fixtures"] or 0)
            seasons = int(fixture_row["seasons"] or 0)
            report["checks"]["fixture_coverage"] = {
                **{k: int(v or 0) for k, v in fixture_row.items()},
                "status": "attention_required" if fixtures == 0 else (
                    "historical_depth_required" if seasons < 2 else "coverage_reconciliation_required"
                ),
                "note": "Season count is a depth indicator, not proof of complete global league coverage.",
            }
        else:
            report["checks"]["fixture_coverage"] = {"status": "unavailable_missing_table"}

        # Aggregate state counts only; never select user IDs, emails or payment details.
        for key, table in (
            ("subscriptions_by_status", "kfi_subscriptions"),
            ("payment_orders_by_status", "kfi_payment_orders"),
            ("email_outbox_by_status", "kfi_email_outbox"),
            ("admin_roles_by_status", "kfi_admin_users"),
            ("campaigns_by_status", "kfi_ad_campaigns"),
        ):
            if table in existing:
                columns = {
                    row["column_name"] for row in conn.execute(
                        """SELECT column_name FROM information_schema.columns
                           WHERE table_schema='public' AND table_name=%s""", (table,)
                    ).fetchall()
                }
                group_columns = [c for c in ("role", "status") if c in columns] if key == "admin_roles_by_status" else (
                    ["status"] if "status" in columns else []
                )
                if group_columns:
                    select_cols = ", ".join(f'"{c}"' for c in group_columns)
                    group_sql = ", ".join(f'"{c}"' for c in group_columns)
                    rows = conn.execute(
                        f'SELECT {select_cols}, COUNT(*) AS records FROM public."{table}" GROUP BY {group_sql} ORDER BY {group_sql}'
                    ).fetchall()
                    report["checks"][key] = [dict(row) for row in rows]
                else:
                    report["checks"][key] = {"status": "status_column_unavailable"}

        if "kfi_historical_recovery_jobs" in existing:
            rows = conn.execute(
                """SELECT status, COUNT(*) AS records
                   FROM public.kfi_historical_recovery_jobs
                   GROUP BY status ORDER BY status"""
            ).fetchall()
            report["checks"]["historical_recovery_jobs"] = [dict(row) for row in rows]
        if "kfi_historical_recovery_dataset_runs" in existing:
            rows = conn.execute(
                """SELECT status, COUNT(*) AS records
                   FROM public.kfi_historical_recovery_dataset_runs
                   GROUP BY status ORDER BY status"""
            ).fetchall()
            report["checks"]["historical_recovery_runs"] = [dict(row) for row in rows]

        if "kfi_model_serving_pointers" in existing:
            columns = {
                row["column_name"] for row in conn.execute(
                    """SELECT column_name FROM information_schema.columns
                       WHERE table_schema='public' AND table_name='kfi_model_serving_pointers'"""
                ).fetchall()
            }
            required_traffic_columns = {
                "traffic_enabled", "traffic_enabled_by",
                "traffic_enabled_at", "traffic_disabled_reason",
            }
            missing_traffic_columns = sorted(required_traffic_columns - columns)
            report["checks"]["model_serving_traffic_approval"] = {
                "status": "pass" if not missing_traffic_columns else "attention_required",
                "required_columns": sorted(required_traffic_columns),
                "missing_columns": missing_traffic_columns,
                "note": "Traffic approval is a schema gate only; this audit never enables production model traffic.",
            }
            safe_fields = [c for c in (
                "market", "traffic_enabled", "activated_at", "traffic_enabled_at"
            ) if c in columns]
            if safe_fields:
                fields = ", ".join(f'"{c}"' for c in safe_fields)
                report["checks"]["model_serving_pointers"] = [
                    dict(row) for row in conn.execute(
                        f'SELECT {fields} FROM public.kfi_model_serving_pointers ORDER BY market'
                    ).fetchall()
                ]

        if "kfi_operation_runs" in existing:
            columns = {
                row["column_name"] for row in conn.execute(
                    """SELECT column_name FROM information_schema.columns
                       WHERE table_schema='public' AND table_name='kfi_operation_runs'"""
                ).fetchall()
            }
            required = {"service", "operation", "status", "started_at"}
            if required.issubset(columns):
                fields = ["service", "operation", "status", "COUNT(*) AS runs",
                          "MAX(started_at) AS latest_started_at"]
                if "finished_at" in columns:
                    fields.append("MAX(finished_at) AS latest_finished_at")
                report["checks"]["worker_execution"] = [
                    dict(row) for row in conn.execute(
                        f'SELECT {", ".join(fields)} FROM public.kfi_operation_runs '
                        'GROUP BY service, operation, status ORDER BY operation, status'
                    ).fetchall()
                ]

        report["checks"]["payments"] = {
            "payments_enabled": os.getenv("PAYMENTS_ENABLED", "false").strip().lower() in {"1", "true", "yes"},
            "release_note": "Configuration is reported only; no payment is initiated or modified.",
        }
        report["database_read_only_confirmed"] = True

    schema_complete = not report["checks"]["schema"]["missing_tables"]
    traffic_schema_complete = (
        report["checks"].get("model_serving_traffic_approval", {}).get("status") == "pass"
    )
    report["overall_status"] = (
        "schema_complete_needs_operational_review"
        if schema_complete and traffic_schema_complete
        else "attention_required"
    )
    report["limitations"] = [
        "This audit is aggregate-only and read-only; it does not run provider refreshes, workers, migrations or test payments.",
        "Database evidence does not prove API/browser health, provider freshness, backup restoration, authorization or payment gateway correctness.",
        "No production model traffic or payment settings are changed.",
    ]
    print(json.dumps(report, indent=2, default=str))
    return 0 if report["overall_status"] == "schema_complete_needs_operational_review" else 2


if __name__ == "__main__":
    sys.exit(main())
