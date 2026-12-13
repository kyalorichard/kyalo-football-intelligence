"""Idempotently migrate existing KFI CSV stores into PostgreSQL.

Usage:
  DATABASE_URL='postgresql://...' python scripts/migrate_csv_to_postgres.py
  python scripts/migrate_csv_to_postgres.py --data-dir ./data

The script copies rows into KFI's JSONB-backed tables. It never deletes or
modifies the source CSV files. Re-running it updates matching record keys.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

import pandas as pd


TABLES = {
    "fixtures.csv": ("kfi_fixtures", ["fixture_id"]),
    "team_match_stats.csv": ("kfi_team_match_stats", ["fixture_id", "team_id"]),
    "model_performance_history.csv": ("kfi_model_performance", ["model", "fixture_id", "date"]),
    "prediction_ledger.csv": ("kfi_prediction_ledger", ["prediction_id"]),
}


def migrate_file(path: Path, table: str, key_columns: list[str], connection_string: str) -> tuple[int, int]:
    if not path.exists():
        print(f"SKIP {path.name}: file not found")
        return 0, 0

    frame = pd.read_csv(path)
    if frame.empty:
        print(f"SKIP {path.name}: no rows")
        return 0, 0

    missing_columns = [column for column in key_columns if column not in frame.columns]
    if missing_columns:
        raise ValueError(f"{path.name} lacks required key columns: {missing_columns}")

    frame = frame.astype(object).where(pd.notna(frame), None)
    records = frame.to_dict(orient="records")
    missing_keys = [
        index for index, record in enumerate(records)
        if any(record.get(column) is None for column in key_columns)
    ]
    if missing_keys:
        raise ValueError(f"{path.name} has {len(missing_keys)} row(s) with null primary-key fields")

    import psycopg

    with psycopg.connect(connection_string) as conn:
        with conn.cursor() as cur:
            cur.execute(f"""CREATE TABLE IF NOT EXISTS {table} (
                record_key TEXT PRIMARY KEY,
                payload JSONB NOT NULL,
                updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
            )""")
            for record in records:
                record_key = "|".join(str(record[column]) for column in key_columns)
                cur.execute(
                    f"""INSERT INTO {table} (record_key, payload, updated_at)
                    VALUES (%s, %s::jsonb, NOW())
                    ON CONFLICT (record_key) DO UPDATE
                    SET payload = EXCLUDED.payload, updated_at = NOW()""",
                    (record_key, json.dumps(record, default=str)),
                )
            cur.execute(f"SELECT COUNT(*) FROM {table}")
            total = int(cur.fetchone()[0])

    print(f"OK {path.name}: migrated/upserted {len(records)} rows; {table} now contains {total} rows")
    return len(records), total


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", default="data", help="Directory containing KFI CSV files")
    args = parser.parse_args()

    connection_string = os.getenv("DATABASE_URL") or os.getenv("SUPABASE_DB_URL")
    if not connection_string:
        raise SystemExit("Set DATABASE_URL (or SUPABASE_DB_URL) before running migration.")

    data_dir = Path(args.data_dir).expanduser().resolve()
    if not data_dir.is_dir():
        raise SystemExit(f"Data directory does not exist: {data_dir}")

    migrated = 0
    for filename, (table, keys) in TABLES.items():
        count, _ = migrate_file(data_dir / filename, table, keys, connection_string)
        migrated += count

    print(f"Migration complete. {migrated} source rows processed. Original CSV files were retained.")


if __name__ == "__main__":
    main()
