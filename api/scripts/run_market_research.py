"""Persist reproducible market research experiments to the governed model registry.

This script writes experiment metadata only. It never promotes a model, changes
the serving model, or writes predictions. Writes are staging-only and require
an explicit environment opt-in and confirmation.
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
    parser.add_argument("--minimum-rows", type=int, default=120)
    parser.add_argument("--confirm-staging", action="store_true")
    args = parser.parse_args(argv)
    if args.minimum_rows < 30 or args.minimum_rows > 100000:
        parser.error("--minimum-rows must be between 30 and 100000")
    if os.getenv("KFI_ENVIRONMENT", "").strip().lower() != "staging":
        parser.error("Experiment persistence is restricted to KFI_ENVIRONMENT=staging.")
    if os.getenv("KFI_ALLOW_MODEL_EXPERIMENT_WRITES", "").strip().lower() not in {"1", "true", "yes"}:
        parser.error("Set KFI_ALLOW_MODEL_EXPERIMENT_WRITES=true explicitly.")
    if not args.confirm_staging:
        parser.error("Pass --confirm-staging after verifying the database target.")
    database_url = os.getenv("DATABASE_URL") or os.getenv("SUPABASE_DB_URL")
    if not database_url:
        parser.error("DATABASE_URL or SUPABASE_DB_URL is required.")

    from kfi.storage import load_fixtures, get_last_database_error
    from kfi.ai_intelligence import (
        train_experimental_market_models, build_market_experiment_records,
    )
    import psycopg
    from psycopg.types.json import Jsonb

    fixtures = load_fixtures()
    if get_last_database_error():
        parser.error("Fixture database read failed; refusing CSV fallback: " + get_last_database_error())
    if fixtures.empty:
        print(json.dumps({"status": "insufficient_data", "experiments_persisted": 0}))
        return 0

    evaluation = train_experimental_market_models(fixtures, minimum_rows=args.minimum_rows)
    records = build_market_experiment_records(fixtures, evaluation)
    if not records:
        print(json.dumps({
            "status": evaluation.get("status", "insufficient_data"),
            "rows": evaluation.get("rows", 0),
            "experiments_persisted": 0,
            "promotion_eligible": False,
            "note": evaluation.get("note"),
        }, indent=2))
        return 0

    inserted = 0
    with psycopg.connect(database_url, connect_timeout=10) as conn:
        with conn.cursor() as cur:
            for record in records:
                result = cur.execute(
                    """INSERT INTO kfi_model_experiments
                       (experiment_id, market, model_name, model_version,
                        train_start, train_end, holdout_start, holdout_end,
                        train_n, holdout_n, metrics, data_snapshot_hash,
                        feature_snapshot_hash, artifact_ref, status, promotion_eligible)
                       VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,FALSE)
                       ON CONFLICT (experiment_id) DO NOTHING""",
                    (
                        record["experiment_id"], record["market"], record["model_name"],
                        record["model_version"], record["train_start"], record["train_end"],
                        record["holdout_start"], record["holdout_end"], record["train_n"],
                        record["holdout_n"], Jsonb(record["metrics"]),
                        record["data_snapshot_hash"], record["feature_snapshot_hash"],
                        record.get("artifact_ref"), record["status"],
                    ),
                )
                inserted += int(result.rowcount == 1)
    print(json.dumps({
        "status": evaluation.get("status"),
        "experiments_generated": len(records),
        "experiments_inserted": inserted,
        "experiments_already_present": len(records) - inserted,
        "markets": [record["market"] for record in records],
        "training_window": {
            "start": evaluation.get("train_start"), "end": evaluation.get("train_end"),
        },
        "holdout_window": {
            "start": evaluation.get("holdout_start"), "end": evaluation.get("holdout_end"),
        },
        "promotion_eligible": False,
        "note": "Research evidence only. Human review, calibration and separate model governance remain mandatory.",
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
