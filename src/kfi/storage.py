from pathlib import Path
import json
import os
import time

import pandas as pd


_LAST_DATABASE_ERROR = None
FIXTURE_ADVISORY_LOCK_KEY = 71420361
DB_WRITE_BATCH_SIZE = 500


def _database_url():
    return os.getenv("DATABASE_URL") or os.getenv("SUPABASE_DB_URL")


def get_last_database_error():
    """Return the last connection/read error without exposing credentials."""
    return _LAST_DATABASE_ERROR


def _read_csv_fallback(path):
    return pd.read_csv(path) if path.exists() else pd.DataFrame()


def _read_table(path, table):
    global _LAST_DATABASE_ERROR
    url = _database_url()
    if url:
        try:
            import psycopg
            with psycopg.connect(url, connect_timeout=8) as conn:
                with conn.cursor() as cur:
                    cur.execute(f"""CREATE TABLE IF NOT EXISTS {table} (
                        record_key TEXT PRIMARY KEY, payload JSONB NOT NULL,
                        updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW())""")
                    cur.execute(f"SELECT payload FROM {table}")
                    rows = [row[0] for row in cur.fetchall()]
            _LAST_DATABASE_ERROR = None
            return pd.DataFrame(rows)
        except Exception as exc:
            # Keep the dashboard available while the database configuration is
            # corrected. Never silently write to CSV while DATABASE_URL is set.
            _LAST_DATABASE_ERROR = f"{type(exc).__name__}: {exc}"
            return _read_csv_fallback(path)
    return _read_csv_fallback(path)


def _write_table(frame, path, table, key_columns, *, advisory_lock_key=None):
    """Write records in batches under a short transaction.

    A transaction-scoped advisory lock serializes writers for a logical KFI
    table, preventing overlapping Streamlit and scheduler imports from
    contending on the same primary-key index. Batch upserts reduce round trips
    and keep the lock duration bounded.
    """
    url = _database_url()
    if not url:
        frame.to_csv(path, index=False)
        return
    try:
        import psycopg
        from psycopg.extras import execute_values
    except ImportError as exc:
        raise RuntimeError("DATABASE_URL is set but psycopg is not installed.") from exc

    records = frame.astype(object).where(pd.notna(frame), None).to_dict(orient="records")
    if not records:
        return

    values = []
    for record in records:
        missing = [key for key in key_columns if record.get(key) is None]
        if missing:
            raise ValueError(f"{table} record missing key fields: {missing}")
        record_key = "|".join(str(record[key]) for key in key_columns)
        values.append((record_key, json.dumps(record, default=str)))

    with psycopg.connect(url, connect_timeout=15) as conn:
        with conn.cursor() as cur:
            # Wait briefly for another KFI writer; do not sit on the database
            # indefinitely. The advisory lock is released automatically at
            # transaction end, including on exceptions.
            cur.execute("SET LOCAL statement_timeout = '120s'")
            cur.execute("SET LOCAL lock_timeout = '8s'")
            if advisory_lock_key is not None:
                cur.execute("SELECT pg_advisory_xact_lock(%s)", (advisory_lock_key,))
            cur.execute(f"""CREATE TABLE IF NOT EXISTS {table} (
                record_key TEXT PRIMARY KEY, payload JSONB NOT NULL,
                updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW())""")
            for start in range(0, len(values), DB_WRITE_BATCH_SIZE):
                batch = values[start:start + DB_WRITE_BATCH_SIZE]
                execute_values(
                    cur,
                    f"""INSERT INTO {table} (record_key, payload, updated_at)
                    VALUES %s
                    ON CONFLICT (record_key) DO UPDATE
                    SET payload = EXCLUDED.payload, updated_at = NOW()""",
                    [(key, psycopg.types.json.Jsonb(json.loads(payload)),) for key, payload in batch],
                    template="(%s, %s, NOW())",
                    page_size=DB_WRITE_BATCH_SIZE,
                )


ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
DATA.mkdir(exist_ok=True)
FIXTURES = DATA / "fixtures.csv"
STATS = DATA / "team_match_stats.csv"


def save_fixtures(rows):
    """Merge provider records and persist them with a serialized, batched upsert."""
    incoming = pd.DataFrame(rows)
    if incoming.empty:
        return 0

    # Serialize fixture read/merge/write operations. In PostgreSQL the lock
    # must cover the read/merge as well as the write; the transaction-level
    # advisory lock in _write_table protects the actual database write. Use a
    # process lock for local CSV mode only.
    old = _read_table(FIXTURES, "kfi_fixtures")
    merged = pd.concat([old, incoming], ignore_index=True)
    if "fixture_id" in merged.columns:
        merged = merged.drop_duplicates("fixture_id", keep="last")

    if "match_key" in merged.columns:
        keyed_mask = (
            merged["match_key"].notna()
            & merged["match_key"].astype(str).ne("")
            & merged["match_key"].astype(str).ne("nan")
        )
        if keyed_mask.any():
            provenance = {}
            for match_key, group in merged.loc[keyed_mask].groupby("match_key", sort=False):
                sources, urls, retrievals = set(), set(), []
                for _, row in group.iterrows():
                    for field in ("data_sources", "data_source"):
                        value = row.get(field)
                        if pd.notna(value):
                            sources.update(part for part in str(value).split(";") if part)
                    for field in ("source_urls", "source_url"):
                        value = row.get(field)
                        if pd.notna(value):
                            urls.update(part for part in str(value).split(";") if part)
                    retrieved = row.get("retrieved_at_utc")
                    if pd.notna(retrieved):
                        retrievals.append(str(retrieved))
                provenance[match_key] = (
                    ";".join(sorted(sources)), ";".join(sorted(urls)),
                    max(retrievals) if retrievals else None
                )

            rank = {"datetime": 3, "local_time_timezone_unknown": 2, "date": 1}
            keyed = merged.loc[keyed_mask].copy()
            keyed["_precision_rank"] = keyed.get(
                "kickoff_precision", pd.Series("", index=keyed.index)
            ).map(rank).fillna(0)
            keyed = keyed.sort_values("_precision_rank", kind="stable").drop_duplicates(
                "match_key", keep="last"
            )
            keyed["data_sources"] = keyed["match_key"].map(lambda key: provenance[key][0])
            keyed["source_urls"] = keyed["match_key"].map(lambda key: provenance[key][1])
            keyed["retrieved_at_utc"] = keyed["match_key"].map(lambda key: provenance[key][2])
            merged = pd.concat([merged.loc[~keyed_mask], keyed.drop(columns="_precision_rank")],
                               ignore_index=True)

    _write_table(
        merged, FIXTURES, "kfi_fixtures", ["fixture_id"],
        advisory_lock_key=FIXTURE_ADVISORY_LOCK_KEY,
    )
    return len(incoming)


def load_fixtures():
    columns = [
        "fixture_id", "date", "status", "league_id", "league", "country", "season",
        "home_id", "home_team", "away_id", "away_team", "home_goals", "away_goals",
    ]
    data = _read_table(FIXTURES, "kfi_fixtures")
    return data if not data.empty or len(data.columns) else pd.DataFrame(columns=columns)


def save_stats(rows):
    incoming = pd.DataFrame(rows)
    if incoming.empty:
        return 0
    old = _read_table(STATS, "kfi_team_match_stats")
    merged = pd.concat([old, incoming], ignore_index=True).drop_duplicates(
        ["fixture_id", "team_id"], keep="last"
    )
    _write_table(merged, STATS, "kfi_team_match_stats", ["fixture_id", "team_id"])
    return len(incoming)


def load_stats():
    return _read_table(STATS, "kfi_team_match_stats")


PERFORMANCE = DATA / "model_performance_history.csv"


def save_performance_records(records):
    incoming = pd.DataFrame(records)
    if incoming.empty:
        return 0
    old = _read_table(PERFORMANCE, "kfi_model_performance")
    merged = pd.concat([old, incoming], ignore_index=True)
    keys = [c for c in ["model", "fixture_id", "date"] if c in merged.columns]
    if keys:
        merged = merged.drop_duplicates(keys, keep="last")
    _write_table(merged, PERFORMANCE, "kfi_model_performance", keys or ["model", "fixture_id", "date"])
    return len(incoming)


def load_performance_records():
    return _read_table(PERFORMANCE, "kfi_model_performance")


PREDICTIONS = DATA / "prediction_ledger.csv"


def save_prediction_records(records):
    incoming = pd.DataFrame(records)
    if incoming.empty:
        return 0
    required = {"prediction_id", "fixture_id", "generated_at_utc", "model_version"}
    missing = required - set(incoming.columns)
    if missing:
        raise ValueError(f"Prediction records are missing required fields: {sorted(missing)}")
    old = _read_table(PREDICTIONS, "kfi_prediction_ledger")
    merged = pd.concat([old, incoming], ignore_index=True)
    merged = merged.drop_duplicates("prediction_id", keep="last")
    _write_table(merged, PREDICTIONS, "kfi_prediction_ledger", ["prediction_id"])
    return len(incoming)


def load_prediction_records():
    return _read_table(PREDICTIONS, "kfi_prediction_ledger")


def reconcile_prediction_records(fixtures):
    """Attach completed scores to saved forecasts; never infer results for unfinished fixtures."""
    ledger = load_prediction_records()
    if ledger.empty or fixtures is None or fixtures.empty:
        return 0
    required = {"fixture_id", "status", "home_goals", "away_goals"}
    if not required.issubset(fixtures.columns):
        return 0
    results = fixtures[list(required)].copy()
    results["fixture_id"] = pd.to_numeric(results["fixture_id"], errors="coerce")
    results["home_goals"] = pd.to_numeric(results["home_goals"], errors="coerce")
    results["away_goals"] = pd.to_numeric(results["away_goals"], errors="coerce")
    results["status"] = results["status"].astype(str).str.upper()
    results = results[
        results["status"].isin(["FT", "AET", "PEN"])
        & results["home_goals"].notna()
        & results["away_goals"].notna()
    ].drop_duplicates("fixture_id", keep="last")
    if results.empty:
        return 0
    ledger["fixture_id"] = pd.to_numeric(ledger["fixture_id"], errors="coerce")
    before = ledger.get("actual_home_goals", pd.Series(index=ledger.index, dtype=float)).notna()
    merged = ledger.drop(columns=["actual_home_goals", "actual_away_goals", "actual_1x2",
                                  "actual_over_2_5", "actual_btts_yes"], errors="ignore")
    merged = merged.merge(results[["fixture_id", "home_goals", "away_goals"]],
                          on="fixture_id", how="left")
    settled = merged["home_goals"].notna() & merged["away_goals"].notna()
    merged["actual_home_goals"] = merged["home_goals"].where(settled)
    merged["actual_away_goals"] = merged["away_goals"].where(settled)
    merged["actual_1x2"] = pd.Series(pd.NA, index=merged.index, dtype="object")
    merged.loc[settled & (merged["home_goals"] > merged["away_goals"]), "actual_1x2"] = "Home"
    merged.loc[settled & (merged["home_goals"] == merged["away_goals"]), "actual_1x2"] = "Draw"
    merged.loc[settled & (merged["home_goals"] < merged["away_goals"]), "actual_1x2"] = "Away"
    merged["actual_over_2_5"] = ((merged["home_goals"] + merged["away_goals"]) > 2.5).where(settled)
    merged["actual_btts_yes"] = ((merged["home_goals"] > 0) & (merged["away_goals"] > 0)).where(settled)
    merged = merged.drop(columns=["home_goals", "away_goals"], errors="ignore")
    newly_settled = int((settled & ~before.reindex(merged.index, fill_value=False)).sum())
    _write_table(merged, PREDICTIONS, "kfi_prediction_ledger", ["prediction_id"])
    return newly_settled


def check_database_connection():
    """Test configured PostgreSQL connectivity without exposing credentials."""
    if not _database_url():
        return {"configured": False, "connected": False, "message": "DATABASE_URL is not configured."}
    try:
        import psycopg
        with psycopg.connect(_database_url(), connect_timeout=8) as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT current_database(), current_user, NOW()")
                database, role, checked_at = cur.fetchone()
                tables = []
                for table in (
                    "kfi_fixtures", "kfi_team_match_stats",
                    "kfi_model_performance", "kfi_prediction_ledger"
                ):
                    cur.execute(
                        "SELECT EXISTS (SELECT 1 FROM information_schema.tables "
                        "WHERE table_schema = current_schema() AND table_name = %s)",
                        (table,),
                    )
                    if cur.fetchone()[0]:
                        tables.append(table)
        return {
            "configured": True, "connected": True, "database": database,
            "role": role, "checked_at_utc": checked_at.isoformat(),
            "tables_found": tables,
            "message": "PostgreSQL connection successful."
        }
    except Exception as exc:
        return {
            "configured": True, "connected": False,
            "message": f"{type(exc).__name__}: {exc}"
        }
