"""Read-only staging acceptance audit for the KFI integrated platform."""
from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

def summarize_experiment_groups(rows):
    """Aggregate grouped experiment rows without dropping repeated status groups."""
    status_counts = {}
    total = 0
    for row in rows:
        state = str(row["status"]).strip().lower()
        count = int(row["n"])
        status_counts[state] = status_counts.get(state, 0) + count
        total += count
    return total, status_counts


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


def main():
    if os.getenv("KFI_ENVIRONMENT", "").strip().lower() != "staging":
        raise SystemExit("Refusing audit: set KFI_ENVIRONMENT=staging.")
    database_url = os.getenv("DATABASE_URL") or os.getenv("SUPABASE_DB_URL")
    if not database_url:
        raise SystemExit("DATABASE_URL or SUPABASE_DB_URL is required.")
    import psycopg
    from psycopg.rows import dict_row
    from kfi.feature_store import audit_feature_snapshot, summarize_feature_snapshot_audits

    report = {
        "environment": "staging",
        "audited_at_utc": datetime.now(timezone.utc).isoformat(),
        "read_only": True,
        "checks": {},
        "warnings": [],
    }
    with psycopg.connect(database_url, row_factory=dict_row, connect_timeout=10) as conn:
        existing = {
            row["table_name"] for row in conn.execute(
                """SELECT table_name FROM information_schema.tables
                   WHERE table_schema='public' AND table_name = ANY(%s)""",
                (list(REQUIRED_TABLES),),
            ).fetchall()
        }
        missing = sorted(set(REQUIRED_TABLES) - existing)
        report["checks"]["required_schema"] = {
            "status": "pass" if not missing else "fail",
            "required_tables": len(REQUIRED_TABLES),
            "present_tables": len(existing),
            "missing_tables": missing,
        }
        if missing:
            report["warnings"].append("Apply the missing numbered migrations before continuing.")
            print(json.dumps(report, indent=2, default=str))
            return 2

        def count(table):
            return int(conn.execute(f"SELECT COUNT(*) AS n FROM {table}").fetchone()["n"])

        fixtures = count("kfi_fixtures")
        predictions = count("kfi_prediction_ledger")
        coverage = conn.execute(
            """SELECT
                   COUNT(DISTINCT NULLIF(payload->>'country', '')) AS countries,
                   COUNT(DISTINCT COALESCE(NULLIF(payload->>'league', ''),
                                           NULLIF(payload->>'competition', ''))) AS competitions,
                   COUNT(DISTINCT NULLIF(payload->>'season', '')) AS seasons,
                   COUNT(DISTINCT (
                       COALESCE(NULLIF(payload->>'league', ''),
                                NULLIF(payload->>'competition', '')) || '|' ||
                       NULLIF(payload->>'season', '')
                   )) FILTER (
                       WHERE NULLIF(payload->>'season', '') IS NOT NULL
                         AND COALESCE(NULLIF(payload->>'league', ''),
                                      NULLIF(payload->>'competition', '')) IS NOT NULL
                   ) AS competition_season_pairs
               FROM kfi_fixtures"""
        ).fetchone()
        season_count = int(coverage["seasons"] or 0)
        coverage_status = (
            "attention_required" if fixtures == 0 else
            "historical_depth_required" if season_count < 2 else "pass"
        )
        report["checks"]["data_volume"] = {
            "status": coverage_status,
            "fixtures": fixtures,
            "prediction_records": predictions,
            "countries": int(coverage["countries"] or 0),
            "competitions": int(coverage["competitions"] or 0),
            "distinct_seasons": season_count,
            "competition_season_pairs": int(coverage["competition_season_pairs"] or 0),
            "minimum_historical_seasons": 2,
            "competition_season_completeness": "review_required",
            "acceptance_note": "Two or more seasons are a minimum historical-depth signal, not proof of complete global league coverage. Review each competition-season against its expected fixture count.",
        }
        competition_season_rows = conn.execute(
            """SELECT
                   COALESCE(NULLIF(payload->>'country', ''), 'unknown') AS country,
                   COALESCE(NULLIF(payload->>'league', ''),
                            NULLIF(payload->>'competition', ''), 'unknown') AS competition,
                   COALESCE(NULLIF(payload->>'season', ''), 'unknown') AS season,
                   COUNT(*) AS fixtures,
                   COUNT(*) FILTER (
                       WHERE UPPER(COALESCE(payload->>'status', '')) IN ('FT','AET','PEN')
                   ) AS completed_fixtures,
                   MIN(NULLIF(payload->>'date', '')::timestamptz) AS first_kickoff,
                   MAX(NULLIF(payload->>'date', '')::timestamptz) AS last_kickoff
               FROM kfi_fixtures
               GROUP BY 1,2,3
               ORDER BY 1,2,3"""
        ).fetchall()
        report["checks"]["competition_season_coverage"] = {
            "status": "inventory_reconciliation_required",
            "represented_pairs": len(competition_season_rows),
            "items": [dict(row) for row in competition_season_rows],
            "note": "These are represented database cohorts, not proof of expected source completeness. Compare each cohort with the provider's published inventory before accepting coverage.",
        }
        if fixtures == 0:
            report["warnings"].append("Fixture catalogue is empty; provider ingestion must run before functional acceptance.")
        elif season_count < 2:
            report["warnings"].append("Only one or zero distinct seasons are represented; historical expansion remains incomplete.")
        else:
            report["warnings"].append("Competition-season cohorts are reported; expected-versus-observed source inventory reconciliation remains required.")

        recovery = conn.execute(
            """SELECT status, COUNT(*) AS n FROM kfi_historical_recovery_jobs
               GROUP BY status ORDER BY status"""
        ).fetchall()
        recovery_runs = conn.execute(
            """SELECT status, COUNT(*) AS n FROM kfi_historical_recovery_dataset_runs
               GROUP BY status ORDER BY status"""
        ).fetchall()
        recovery_counts = {str(row["status"]).strip().lower(): int(row["n"]) for row in recovery}
        run_counts = {str(row["status"]).strip().lower(): int(row["n"]) for row in recovery_runs}
        successful_states = {"complete", "completed", "success", "succeeded"}
        failed_states = {"failed", "error", "cancelled", "canceled"}
        successful_runs = sum(n for status, n in run_counts.items() if status in successful_states)
        failed_runs = sum(n for status, n in run_counts.items() if status in failed_states)
        total_runs = sum(run_counts.values())
        if not recovery and not recovery_runs:
            recovery_status = "evidence_required"
        elif failed_runs or any(status in failed_states for status in recovery_counts):
            recovery_status = "failed_runs_require_recovery"
        elif total_runs == 0 or successful_runs == 0:
            recovery_status = "execution_evidence_required"
        elif successful_runs < total_runs:
            recovery_status = "incomplete_runs_require_review"
        else:
            recovery_status = "completed_runs_require_coverage_review"
        report["checks"]["historical_recovery"] = {
            "campaigns": [dict(row) for row in recovery],
            "dataset_runs": [dict(row) for row in recovery_runs],
            "campaign_count": sum(recovery_counts.values()),
            "dataset_run_count": total_runs,
            "successful_dataset_runs": successful_runs,
            "failed_dataset_runs": failed_runs,
            "status": recovery_status,
            "acceptance_note": "Successful run statuses prove execution only; competition-season coverage and checkpoint completeness still require review.",
        }

        rows = conn.execute(
            """SELECT snapshot_hash, feature_set, feature_set_version, entity_id,
                      as_of, kickoff_at, feature_values, source_refs
               FROM kfi_feature_snapshots ORDER BY computed_at DESC LIMIT 500"""
        ).fetchall()
        audits = [audit_feature_snapshot({
            "snapshot_hash": row["snapshot_hash"], "feature_set": row["feature_set"],
            "feature_set_version": row["feature_set_version"], "entity_id": row["entity_id"],
            "as_of": row["as_of"].isoformat(), "kickoff_at": row["kickoff_at"].isoformat(),
            "feature_values": row["feature_values"], "source_refs": row["source_refs"],
        }) for row in rows]
        feature_summary = summarize_feature_snapshot_audits(audits)
        report["checks"]["feature_store"] = {
            "status": "pass" if audits and feature_summary["temporal_order_violations"] == 0 else "attention_required",
            **feature_summary,
        }
        if feature_summary["source_availability_unknown_snapshots"]:
            report["warnings"].append("Some feature snapshots lack source publication/retrieval timestamps; availability-time lineage remains unknown.")

        experiments = conn.execute(
            """SELECT market, status, COUNT(*) AS n,
                      MIN(train_start) AS earliest_train_start,
                      MAX(holdout_end) AS latest_holdout_end,
                      BOOL_AND(promotion_eligible=FALSE) AS all_research_only
               FROM kfi_model_experiments GROUP BY market,status ORDER BY market,status"""
        ).fetchall()
        experiment_count, experiment_counts = summarize_experiment_groups(experiments)
        experiment_detail = conn.execute(
            """SELECT market, status, model_name, model_version,
                      train_start, train_end, holdout_start, holdout_end,
                      train_n, holdout_n, metrics, data_snapshot_hash,
                      feature_snapshot_hash, promotion_eligible
               FROM kfi_model_experiments
               ORDER BY market, model_name, model_version"""
        ).fetchall()
        report["checks"]["model_experiments"] = {
            "items": [dict(row) for row in experiments],
            "experiment_count": experiment_count,
            "status_counts": experiment_counts,
            "evaluation_details": [dict(row) for row in experiment_detail],
            "markets_represented": sorted({str(row["market"]) for row in experiment_detail}),
            "status": "review_required" if experiments else "no_experiments",
            "acceptance_note": "Review each market's training/holdout sample sizes, raw and calibrated metrics, snapshot hashes and promotion eligibility. Experiment records alone do not establish calibration or release readiness.",
        }
        artifacts = count("kfi_model_artifacts")
        pointers = conn.execute(
            """SELECT market, model_name, model_version, artifact_sha256,
                      activated_by, activated_at, traffic_enabled,
                      traffic_enabled_by, traffic_enabled_at, traffic_disabled_reason
               FROM kfi_model_serving_pointers ORDER BY market"""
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
                      ) AS p95_latency_ms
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
               GROUP BY market.key ORDER BY market.key"""
        ).fetchall()
        report["checks"]["model_serving"] = {
            "validated_artifact_count": artifacts,
            "serving_pointers": [dict(row) for row in pointers],
            "shadow_inference_adapter": "integrated_for_1x2_totals_btts",
            "shadow_inference_telemetry": [dict(row) for row in shadow_rows],
            "production_traffic_routed": False,
            "status": "review_required" if pointers or artifacts else "no_artifacts_staged",
            "acceptance_note": "Shadow inference is integrated; inspect actual artifact contracts, per-market inference success/failure, calibration and matched-cohort evidence. This audit never activates production traffic.",
        }

        ai_table = conn.execute(
            "SELECT to_regclass('public.kfi_ai_events') IS NOT NULL AS available"
        ).fetchone()["available"]
        ai_events = count("kfi_ai_events") if ai_table else 0
        ai_aliases = count("kfi_ai_team_aliases")
        report["checks"]["gpt_match_intelligence"] = {
            "event_store_available": bool(ai_table),
            "persisted_events": ai_events,
            "approved_team_aliases": ai_aliases,
            "status": "records_present" if ai_table and ai_events else "not_configured_or_no_events",
        }

        payment_orders = conn.execute(
            "SELECT COUNT(*) AS n FROM kfi_payment_orders"
        ).fetchone()["n"]
        report["checks"]["payments"] = {
            "payments_enabled": os.getenv("PAYMENTS_ENABLED", "false").strip().lower() in {"1", "true", "yes"},
            "payment_orders": int(payment_orders),
            "status": "sandbox_verification_required",
            "release_gate": "keep_disabled_until_sandbox_matrix_passes",
        }

        coverage_alerts = conn.execute(
            """SELECT COUNT(*) AS total_alerts,
                      COUNT(*) FILTER (WHERE resolved_at IS NULL) AS active_alerts,
                      COUNT(*) FILTER (WHERE resolved_at IS NULL AND severity='critical') AS active_critical,
                      COUNT(*) FILTER (WHERE resolved_at IS NULL AND severity='warning') AS active_warnings,
                      MAX(last_seen_at) AS latest_observed_at,
                      MAX(last_notified_at) AS latest_notification_queued_at
               FROM kfi_coverage_alert_state"""
        ).fetchone()
        report["checks"]["coverage_operations"] = {
            "total_alert_episodes": int(coverage_alerts["total_alerts"] or 0),
            "active_alerts": int(coverage_alerts["active_alerts"] or 0),
            "active_critical": int(coverage_alerts["active_critical"] or 0),
            "active_warnings": int(coverage_alerts["active_warnings"] or 0),
            "latest_observed_at": coverage_alerts["latest_observed_at"],
            "latest_notification_queued_at": coverage_alerts["latest_notification_queued_at"],
            "status": "alerts_require_review" if int(coverage_alerts["active_alerts"] or 0) else "no_active_alerts",
            "acceptance_note": "A zero-alert state is not proof of provider health unless recent provider runs and coverage evidence are also present.",
        }

        subscription_states = conn.execute(
            """SELECT status, COUNT(*) AS n FROM kfi_subscriptions
               GROUP BY status ORDER BY status"""
        ).fetchall()
        payment_states = conn.execute(
            """SELECT status, COUNT(*) AS n FROM kfi_payment_orders
               GROUP BY status ORDER BY status"""
        ).fetchall()
        email_states = conn.execute(
            """SELECT status, COUNT(*) AS n FROM kfi_email_outbox
               GROUP BY status ORDER BY status"""
        ).fetchall()
        admin_roles = conn.execute(
            """SELECT role, status, COUNT(*) AS n FROM kfi_admin_users
               GROUP BY role, status ORDER BY role, status"""
        ).fetchall()
        campaign_states = conn.execute(
            """SELECT status, COUNT(*) AS n FROM kfi_ad_campaigns
               GROUP BY status ORDER BY status"""
        ).fetchall()
        pending_alerts = conn.execute(
            """SELECT COUNT(*) AS total,
                      COUNT(*) FILTER (WHERE deliver_after <= NOW()) AS due_now,
                      MIN(deliver_after) AS next_delivery_at
               FROM kfi_pending_alerts"""
        ).fetchone()
        report["checks"]["commercial_operations"] = {
            "subscription_states": [dict(row) for row in subscription_states],
            "payment_order_states": [dict(row) for row in payment_states],
            "email_outbox_states": [dict(row) for row in email_states],
            "admin_role_states": [dict(row) for row in admin_roles],
            "advert_campaign_states": [dict(row) for row in campaign_states],
            "deferred_alerts": {
                "total": int(pending_alerts["total"] or 0),
                "due_now": int(pending_alerts["due_now"] or 0),
                "next_delivery_at": pending_alerts["next_delivery_at"],
            },
            "status": "review_required",
            "acceptance_note": "These are aggregate staging records only. Verify transaction callbacks, entitlement transitions, role-scoped actions, consent and actual email delivery separately.",
        }

        operation_run_summary = conn.execute(
            """SELECT service, operation, status, COUNT(*) AS runs,
                      MAX(started_at) AS latest_started_at,
                      MAX(finished_at) AS latest_finished_at
               FROM kfi_operation_runs
               GROUP BY service, operation, status
               ORDER BY operation, status"""
        ).fetchall()
        latest_operation_runs = conn.execute(
            """SELECT service, operation, status, started_at, finished_at,
                      duration_ms, records_processed, error_summary
               FROM kfi_operation_runs
               ORDER BY started_at DESC LIMIT 50"""
        ).fetchall()
        report["checks"]["worker_execution_telemetry"] = {
            "available": True,
            "operation_groups": [dict(row) for row in operation_run_summary],
            "latest_runs": [dict(row) for row in latest_operation_runs],
            "status": "records_present" if latest_operation_runs else "awaiting_first_run",
            "acceptance_note": "An empty history means no tracked worker execution has yet been recorded; verify each scheduled job independently.",
        }

    # Only core database evidence can be assessed by this read-only utility.
    # A green schema/data audit must never be represented as full release acceptance.
    core_checks = ("required_schema", "data_volume", "feature_store")
    core_ready = all(report["checks"].get(key, {}).get("status") == "pass" for key in core_checks)
    report["overall_status"] = (
        "schema_ready_needs_acceptance" if core_ready else "attention_required"
    )
    report["release_acceptance"] = {
        "status": "not_accepted",
        "reason": "This database-only audit cannot verify browser journeys, provider freshness, scheduled workers, security testing, payment sandbox transactions, or backup restoration.",
        "required_external_gates": [
            "provider refresh and measured competition-season coverage",
            "coverage operations alert episodes and administrator notification queue review",
            "historical recovery execution and checkpoint verification",
            "feature snapshot and market experiment evidence review",
            "GPT feed execution, extraction evaluation and entity-conflict review",
            "approved model inference adapter and safe fallback validation",
            "authentication, entitlement and administrator browser journeys",
            "payment sandbox success, pending, failure, duplicate notification and reversal tests",
            "scheduled worker execution telemetry, delivery evidence and backup restore rehearsal",
            "security checks and explicit release decision",
        ],
    }
    report["note"] = (
        "This read-only database audit is not a substitute for browser journeys, "
        "authorization/security testing, provider freshness verification, payment sandbox tests, "
        "scheduled worker evidence or a backup restore rehearsal."
    )
    print(json.dumps(report, indent=2, default=str))
    return 0 if report["overall_status"] == "schema_ready_needs_acceptance" else 1


if __name__ == "__main__":
    raise SystemExit(main())
