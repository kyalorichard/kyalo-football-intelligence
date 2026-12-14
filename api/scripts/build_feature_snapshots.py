"""Build, persist or audit leakage-aware pre-match feature snapshots.

Writes are restricted to an explicitly confirmed staging database. --report-only
performs a read-only audit of already persisted snapshots and needs no write flag.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit", type=int, default=500, help="Maximum fixtures/snapshots to inspect (1–5000)")
    parser.add_argument("--report-only", action="store_true", help="Read-only audit of existing snapshots")
    parser.add_argument("--confirm-staging", action="store_true")
    args = parser.parse_args(argv)
    if not 1 <= args.limit <= 5000:
        parser.error("--limit must be between 1 and 5000")
    database_url = os.getenv("DATABASE_URL") or os.getenv("SUPABASE_DB_URL")
    if not database_url:
        parser.error("DATABASE_URL or SUPABASE_DB_URL is required.")

    import psycopg
    from psycopg.rows import dict_row
    from kfi.feature_store import (
        audit_feature_snapshot, build_fixture_feature_snapshot,
        persist_feature_snapshot, summarize_feature_snapshot_audits,
    )

    if args.report_only:
        with psycopg.connect(database_url, row_factory=dict_row, connect_timeout=10) as conn:
            rows = conn.execute(
                """SELECT snapshot_hash, feature_set, feature_set_version, entity_id,
                          as_of, kickoff_at, feature_values, source_refs
                   FROM kfi_feature_snapshots
                   ORDER BY computed_at DESC LIMIT %s""",
                (args.limit,),
            ).fetchall()
        audits = [audit_feature_snapshot({
            "snapshot_hash": row["snapshot_hash"],
            "feature_set": row["feature_set"],
            "feature_set_version": row["feature_set_version"],
            "entity_id": row["entity_id"],
            "as_of": row["as_of"].isoformat(),
            "kickoff_at": row["kickoff_at"].isoformat(),
            "feature_values": row["feature_values"],
            "source_refs": row["source_refs"],
        }) for row in rows]
        print(json.dumps({
            "mode": "read_only_audit",
            "summary": summarize_feature_snapshot_audits(audits),
            "items": audits,
        }, default=str, indent=2))
        return 0

    if os.getenv("KFI_ENVIRONMENT", "").strip().lower() != "staging":
        parser.error("Feature snapshot writes are restricted to KFI_ENVIRONMENT=staging.")
    if os.getenv("KFI_ALLOW_FEATURE_SNAPSHOT_WRITES", "").strip().lower() not in {"1", "true", "yes"}:
        parser.error("Set KFI_ALLOW_FEATURE_SNAPSHOT_WRITES=true explicitly.")
    if not args.confirm_staging:
        parser.error("Pass --confirm-staging after verifying the database target.")

    from kfi.storage import load_fixtures, get_last_database_error
    fixtures = load_fixtures()
    if get_last_database_error():
        parser.error("Fixture database read failed; refusing CSV fallback: " + get_last_database_error())
    if fixtures.empty:
        print(json.dumps({"status": "no_fixtures", "snapshots_written": 0}))
        return 0
    required = {"fixture_id", "date", "home_id", "away_id"}
    missing = sorted(required - set(fixtures.columns))
    if missing:
        parser.error("Fixture table is missing required fields: " + ", ".join(missing))

    # Critical: retain the full loaded catalogue as feature history. Only the
    # target list is bounded; using a sliced target frame as history would
    # silently remove older matches and degrade/leak the training snapshots.
    history = fixtures.copy()
    targets = fixtures.dropna(subset=["fixture_id", "date", "home_id", "away_id"]).copy()
    targets = targets.sort_values("date", kind="stable").tail(args.limit)
    snapshots, audits = [], []
    for row in targets.to_dict(orient="records"):
        snapshot = build_fixture_feature_snapshot(row, history)
        snapshots.append(snapshot)
        audits.append(audit_feature_snapshot(snapshot))

    inserted = 0
    with psycopg.connect(database_url, connect_timeout=10) as conn:
        for snapshot in snapshots:
            inserted += int(persist_feature_snapshot(conn, snapshot))
    print(json.dumps({
        "mode": "staging_write",
        "feature_set": "kfi_match_context",
        "feature_set_version": "1.0.0",
        "fixtures_in_history": len(history),
        "fixtures_processed": len(snapshots),
        "snapshots_inserted": inserted,
        "snapshots_already_present": len(snapshots) - inserted,
        "diagnostics": summarize_feature_snapshot_audits(audits),
        "note": "Source availability timestamps are reported only when present in source provenance.",
    }, default=str, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
