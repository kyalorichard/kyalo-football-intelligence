"""Build and persist versioned pre-match feature snapshots on staging."""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit", type=int, default=500, help="Maximum fixtures to process (1–5000)")
    parser.add_argument("--confirm-staging", action="store_true")
    args = parser.parse_args(argv)
    if not 1 <= args.limit <= 5000:
        parser.error("--limit must be between 1 and 5000")
    if os.getenv("KFI_ENVIRONMENT", "").strip().lower() != "staging":
        parser.error("Feature snapshot writes are restricted to KFI_ENVIRONMENT=staging.")
    if os.getenv("KFI_ALLOW_FEATURE_SNAPSHOT_WRITES", "").strip().lower() not in {"1", "true", "yes"}:
        parser.error("Set KFI_ALLOW_FEATURE_SNAPSHOT_WRITES=true explicitly.")
    if not args.confirm_staging:
        parser.error("Pass --confirm-staging after verifying the database target.")
    database_url = os.getenv("DATABASE_URL") or os.getenv("SUPABASE_DB_URL")
    if not database_url:
        parser.error("DATABASE_URL or SUPABASE_DB_URL is required.")

    from kfi.storage import load_fixtures, get_last_database_error
    from kfi.feature_store import build_fixture_feature_snapshot, persist_feature_snapshot
    import psycopg

    fixtures = load_fixtures()
    if get_last_database_error():
        parser.error("Fixture database read failed; refusing CSV fallback: " + get_last_database_error())
    if fixtures.empty:
        print("No fixtures available; no snapshots written.")
        return 0
    required = {"fixture_id", "date", "home_id", "away_id"}
    missing = sorted(required - set(fixtures.columns))
    if missing:
        parser.error("Fixture table is missing required fields: " + ", ".join(missing))
    fixtures = fixtures.dropna(subset=["fixture_id", "date", "home_id", "away_id"]).copy()
    fixtures = fixtures.sort_values("date", kind="stable").tail(args.limit)
    snapshots = []
    for row in fixtures.to_dict(orient="records"):
        snapshot = build_fixture_feature_snapshot(row, load_history)
        snapshots.append(snapshot)
    inserted = 0
    with psycopg.connect(database_url) as conn:
        for snapshot in snapshots:
            inserted += int(persist_feature_snapshot(conn, snapshot))
    print({
        "feature_set": "kfi_match_context",
        "feature_set_version": "1.0.0",
        "fixtures_processed": len(snapshots),
        "snapshots_inserted": inserted,
        "snapshots_already_present": len(snapshots) - inserted,
    })
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
