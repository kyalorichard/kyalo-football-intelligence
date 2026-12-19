from pathlib import Path
import ast
import json
import hashlib
import os
from datetime import datetime, timezone
import threading
import time

import pandas as pd

from .identity import fixture_identity_key, legacy_fixture_match_keys


_LAST_DATABASE_ERROR = None
FIXTURE_ADVISORY_LOCK_KEY = 71420361
DB_WRITE_BATCH_SIZE = 250
_FIXTURE_WRITE_LOCK = threading.RLock()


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
                    # Runtime roles are intentionally denied CREATE privileges.
                    # Tables must be provisioned by numbered migrations.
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
    """Write records in bounded batches under a transaction-scoped lock."""
    url = _database_url()
    if not url:
        frame.to_csv(path, index=False)
        return
    try:
        import psycopg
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
            cur.execute("SET LOCAL statement_timeout = '120s'")
            cur.execute("SET LOCAL lock_timeout = '8s'")
            cur.execute("SET LOCAL idle_in_transaction_session_timeout = '30s'")
            if advisory_lock_key is not None:
                cur.execute("SELECT pg_advisory_xact_lock(%s)", (advisory_lock_key,))
            # Runtime roles are intentionally denied CREATE privileges.
            # Tables must be provisioned by numbered migrations.
            for start in range(0, len(values), DB_WRITE_BATCH_SIZE):
                batch = values[start:start + DB_WRITE_BATCH_SIZE]
                cur.executemany(
                    f"""INSERT INTO {table} (record_key, payload, updated_at)
                    VALUES (%s, %s::jsonb, NOW())
                    ON CONFLICT (record_key) DO UPDATE
                    SET payload = EXCLUDED.payload, updated_at = NOW()""",
                    batch,
                )




ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
DATA.mkdir(exist_ok=True)
FIXTURES = DATA / "fixtures.csv"
STATS = DATA / "team_match_stats.csv"


def _canonicalize_fixture_keys(frame):
    """Upgrade legacy name/date keys to competition-scoped identity keys in memory."""
    if frame is None or frame.empty:
        return frame.copy() if frame is not None else pd.DataFrame()
    data = frame.copy()
    for index, row in data.iterrows():
        if not all(pd.notna(row.get(field)) for field in ("date", "home_team", "away_team")):
            continue
        current_version = row.get("identity_version")
        if current_version == "kfi-identity-v1" and pd.notna(row.get("match_key")):
            continue
        old_key = row.get("match_key")
        if old_key is not None and pd.notna(old_key):
            data.at[index, "legacy_match_key"] = str(old_key)
        data.at[index, "match_key"] = fixture_identity_key(
            row.get("date"), row.get("home_team"), row.get("away_team"),
            row.get("country"), row.get("league"),
        )
        data.at[index, "identity_version"] = "kfi-identity-v1"
    return data


def _merge_fixture_frames(old, incoming):
    """Merge only the supplied fixture subset, preserving source provenance."""
    old = _canonicalize_fixture_keys(old)
    incoming = _canonicalize_fixture_keys(incoming)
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
                sources, urls, retrievals, source_provenance = set(), set(), [], {}
                for _, row in group.iterrows():
                    for field in ("data_sources", "data_source"):
                        value = row.get(field)
                        if pd.notna(value):
                            sources.update(part for part in str(value).split(";") if part and part != "nan")
                    for field in ("source_urls", "source_url"):
                        value = row.get(field)
                        if pd.notna(value):
                            urls.update(part for part in str(value).split(";") if part and part != "nan")
                    raw_source_provenance = row.get("_kfi_source_provenance", [])
                    if isinstance(raw_source_provenance, str):
                        try:
                            raw_source_provenance = ast.literal_eval(raw_source_provenance)
                        except (ValueError, SyntaxError):
                            raw_source_provenance = []
                    if not isinstance(raw_source_provenance, (list, tuple)):
                        raw_source_provenance = []
                    for item in raw_source_provenance:
                        if isinstance(item, dict):
                            key = (item.get("provider_id"), item.get("source_id"), item.get("source_payload_hash"))
                            source_provenance[key] = item
                    retrieved = row.get("retrieved_at_utc")
                    if pd.notna(retrieved):
                        retrievals.append(str(retrieved))
                provenance[match_key] = (
                    ";".join(sorted(sources)), ";".join(sorted(urls)),
                    max(retrievals) if retrievals else None
                )

            rank = {"datetime": 3, "local_time_timezone_unknown": 2, "date": 1}
            keyed = merged.loc[keyed_mask].copy()
            merged_rows = []
            for match_key, group in keyed.groupby("match_key", sort=False):
                group = group.copy()
                group["_precision_rank"] = group.get(
                    "kickoff_precision", pd.Series("", index=group.index)
                ).map(rank).fillna(0)
                group = group.sort_values("_precision_rank", kind="stable")
                records = group.drop(columns="_precision_rank").to_dict(orient="records")
                best = dict(records[-1])
                secondary = records[-2::-1]

                # Enrich the selected row with non-empty metadata from every
                # provider record, rather than losing country/season on a
                # higher-precision but metadata-poor record.
                metadata_fields = (
                    "country", "season", "league", "round", "venue",
                    "kickoff_time_local", "kickoff_timezone", "home_logo",
                    "away_logo", "league_logo", "country_flag", "identity_version",
                    "competition_identity_key", "home_identity_key", "away_identity_key",
                )
                for field in metadata_fields:
                    if best.get(field) in (None, ""):
                        for candidate in secondary:
                            if candidate.get(field) not in (None, ""):
                                best[field] = candidate[field]
                                break

                finished_statuses = {"FT", "AET", "PEN"}
                finished = next((
                    row for row in reversed(records)
                    if str(row.get("status") or "").upper() in finished_statuses
                    and row.get("home_goals") is not None
                    and row.get("away_goals") is not None
                ), None)
                if finished is not None:
                    best["status"] = finished["status"]
                    best["home_goals"] = finished["home_goals"]
                    best["away_goals"] = finished["away_goals"]
                else:
                    live_statuses = {"LIVE", "IN_PLAY", "1H", "2H", "HT", "ET", "P"}
                    scheduled_statuses = {"NS", "TBD", "SCHEDULED", "TIMED", ""}
                    prior_live = next((
                        row for row in reversed(records[:-1])
                        if str(row.get("status") or "").upper() in live_statuses
                    ), None)
                    if prior_live is not None and str(best.get("status") or "").upper() in scheduled_statuses:
                        best["status"] = prior_live["status"]
                        for field in ("home_goals", "away_goals"):
                            if prior_live.get(field) is not None:
                                best[field] = prior_live[field]
                    for field in ("home_goals", "away_goals"):
                        if best.get(field) is None:
                            for candidate in secondary:
                                if candidate.get(field) is not None:
                                    best[field] = candidate[field]
                                    break

                best["data_sources"] = provenance[match_key][0]
                best["source_urls"] = provenance[match_key][1]
                best["retrieved_at_utc"] = provenance[match_key][2]
                if source_provenance:
                    best["_kfi_source_provenance"] = list(source_provenance.values())
                merged_rows.append(best)
            keyed = pd.DataFrame(merged_rows)
            merged = pd.concat(
                [merged.loc[~keyed_mask], keyed],
                ignore_index=True,
            )
    return merged


def _save_fixture_rows_postgres_once(incoming):
    """Merge fixture records outside a transaction, then persist atomically.

    A session-level advisory lock serializes KFI fixture writers while allowing
    the read transaction to commit before the CPU-intensive pandas merge. This
    prevents large historical catalogues from sitting idle in an open
    PostgreSQL transaction long enough to hit idle_in_transaction_session_timeout.
    """
    import psycopg

    incoming_records = incoming.astype(object).where(pd.notna(incoming), None).to_dict(orient="records")
    fixture_ids = [str(row["fixture_id"]) for row in incoming_records if row.get("fixture_id") is not None]
    match_keys = sorted({
        str(row["match_key"]) for row in incoming_records
        if row.get("match_key") not in (None, "", "nan")
    })
    legacy_match_keys = sorted({
        key
        for row in incoming_records
        if row.get("date") and row.get("home_team") and row.get("away_team")
        for key in legacy_fixture_match_keys(
            row.get("date"), row.get("home_team"), row.get("away_team")
        )
    })

    values = []
    with psycopg.connect(
        _database_url(), connect_timeout=20, application_name="kfi-fixture-ingest"
    ) as conn:
        # Session-level lock survives commits, protecting the read/merge/write
        # sequence without holding an open transaction during pandas work.
        with conn.cursor() as cur:
            cur.execute("SELECT pg_advisory_lock(%s)", (FIXTURE_ADVISORY_LOCK_KEY,))
        conn.commit()
        try:
            with conn.cursor() as cur:
                cur.execute("SET LOCAL statement_timeout = '300s'")
                cur.execute("SET LOCAL idle_in_transaction_session_timeout = '60s'")
                # kfi_fixtures is provisioned by migration 029; the runtime
                # application role must not attempt schema DDL.
                cur.execute(
                    """SELECT record_key, payload FROM kfi_fixtures
                       WHERE record_key = ANY(%s)
                          OR (payload->>'match_key') = ANY(%s)
                          OR (payload->>'match_key') = ANY(%s)""",
                    (fixture_ids, match_keys, legacy_match_keys),
                )
                existing_rows = cur.fetchall()
            conn.commit()

            # CPU-heavy canonicalization, provenance reconciliation and JSON
            # serialization happen with no transaction open.
            existing_record_keys = [row[0] for row in existing_rows]
            existing = pd.DataFrame([row[1] for row in existing_rows])
            merged = _merge_fixture_frames(existing, incoming)
            records = merged.astype(object).where(pd.notna(merged), None).to_dict(orient="records")
            for record in records:
                if record.get("fixture_id") is None:
                    raise ValueError("kfi_fixtures record missing fixture_id")
                values.append((str(record["fixture_id"]), json.dumps(record, default=str)))

            with conn.cursor() as cur:
                cur.execute("SET LOCAL statement_timeout = '300s'")
                cur.execute("SET LOCAL lock_timeout = '60s'")
                cur.execute("SET LOCAL idle_in_transaction_session_timeout = '60s'")
                if existing_record_keys:
                    cur.execute(
                        "DELETE FROM kfi_fixtures WHERE record_key = ANY(%s)",
                        (existing_record_keys,),
                    )
                for batch_start in range(0, len(values), DB_WRITE_BATCH_SIZE):
                    cur.executemany(
                        """INSERT INTO kfi_fixtures (record_key, payload, updated_at)
                           VALUES (%s, %s::jsonb, NOW())
                           ON CONFLICT (record_key) DO UPDATE
                           SET payload = EXCLUDED.payload, updated_at = NOW()""",
                        values[batch_start:batch_start + DB_WRITE_BATCH_SIZE],
                    )
            conn.commit()
        finally:
            # Recover from any failed transaction before releasing the
            # session-level lock, otherwise subsequent writers could block.
            conn.rollback()
            with conn.cursor() as cur:
                cur.execute("SELECT pg_advisory_unlock(%s)", (FIXTURE_ADVISORY_LOCK_KEY,))
            conn.commit()
    return len(incoming)

def _save_fixture_rows_postgres(incoming, *, max_attempts=8):
    """Retry the entire atomic fixture transaction when PostgreSQL reports transient contention."""
    global _LAST_DATABASE_ERROR
    import psycopg
    import random

    retryable = (
        psycopg.errors.LockNotAvailable,
        psycopg.errors.DeadlockDetected,
        psycopg.errors.SerializationFailure,
    )
    for attempt in range(1, max_attempts + 1):
        try:
            return _save_fixture_rows_postgres_once(incoming)
        except retryable as exc:
            if attempt >= max_attempts:
                raise
            delay = min(2 ** attempt, 30) + random.uniform(0, 1.0)
            _LAST_DATABASE_ERROR = (
                f"PostgreSQL fixture write contention ({type(exc).__name__}); "
                f"retry {attempt}/{max_attempts} in {delay:.1f}s"
            )
            time.sleep(delay)


def save_fixtures(rows):
    """Persist only changed fixtures in PostgreSQL; retain full merge in CSV mode."""
    incoming = pd.DataFrame(rows)
    if incoming.empty:
        return 0

    with _FIXTURE_WRITE_LOCK:
        if _database_url():
            return _save_fixture_rows_postgres(incoming)

        old = _read_csv_fallback(FIXTURES)
        merged = _merge_fixture_frames(old, incoming)
        _write_table(merged, FIXTURES, "kfi_fixtures", ["fixture_id"])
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
    """Settle completed match outcomes and supported goal markets in the forecast ledger."""
    ledger = load_prediction_records()
    if ledger.empty or fixtures is None or fixtures.empty:
        return 0
    required = {"fixture_id", "status", "home_goals", "away_goals"}
    if not required.issubset(fixtures.columns):
        return 0

    # Keep optional match-stat columns so additional markets can be settled only
    # when the provider actually supplied the corresponding observations.
    optional_stats = [
        column for column in (
            "home_corners", "away_corners", "home_yellow_cards",
            "away_yellow_cards", "home_red_cards", "away_red_cards",
        ) if column in fixtures.columns
    ]
    result_columns = ["fixture_id", "status", "home_goals", "away_goals", *optional_stats]
    results = fixtures[result_columns].copy()
    results["fixture_id"] = pd.to_numeric(results["fixture_id"], errors="coerce")
    for column in ("home_goals", "away_goals", *optional_stats):
        results[column] = pd.to_numeric(results[column], errors="coerce")
    results["status"] = results["status"].astype(str).str.upper()
    results = results[
        results["status"].isin(["FT", "AET", "PEN"])
        & results["fixture_id"].notna()
        & results["home_goals"].notna()
        & results["away_goals"].notna()
    ].drop_duplicates("fixture_id", keep="last")
    if results.empty:
        return 0

    ledger["fixture_id"] = pd.to_numeric(ledger["fixture_id"], errors="coerce")
    actual_columns = [
        column for column in ledger.columns
        if column.startswith("actual_")
    ]
    previous_by_prediction = {}
    for _, old_row in ledger.iterrows():
        prediction_id = old_row.get("prediction_id")
        if prediction_id is not None:
            previous_by_prediction[str(prediction_id)] = {
                key: old_row.get(key) for key in actual_columns
                if pd.notna(old_row.get(key))
            }
    merged = ledger.drop(columns=actual_columns, errors="ignore").merge(
        results.drop(columns=["status"]), on="fixture_id", how="left"
    )
    settled = merged["home_goals"].notna() & merged["away_goals"].notna()
    home, away = merged["home_goals"], merged["away_goals"]
    total = home + away

    merged["actual_home_goals"] = home.where(settled)
    merged["actual_away_goals"] = away.where(settled)
    merged["actual_total_goals"] = total.where(settled)
    merged["actual_1x2"] = pd.Series(pd.NA, index=merged.index, dtype="object")
    merged.loc[settled & (home > away), "actual_1x2"] = "Home"
    merged.loc[settled & (home == away), "actual_1x2"] = "Draw"
    merged.loc[settled & (home < away), "actual_1x2"] = "Away"
    merged["actual_double_chance_1x"] = merged["actual_1x2"].isin(["Home", "Draw"]).where(settled)
    merged["actual_double_chance_x2"] = merged["actual_1x2"].isin(["Draw", "Away"]).where(settled)
    merged["actual_double_chance_12"] = merged["actual_1x2"].isin(["Home", "Away"]).where(settled)
    merged["actual_btts_yes"] = ((home > 0) & (away > 0)).where(settled)
    merged["actual_btts_no"] = ((home == 0) | (away == 0)).where(settled)
    merged["actual_correct_score"] = (
        home.astype("Int64").astype("string") + "-" +
        away.astype("Int64").astype("string")
    ).where(settled)

    for threshold in (0.5, 1.5, 2.5, 3.5, 4.5, 5.5):
        suffix = str(threshold).replace(".", "_")
        merged[f"actual_over_{suffix}"] = (total > threshold).where(settled)
        merged[f"actual_under_{suffix}"] = (total < threshold).where(settled)

    if {"home_corners", "away_corners"}.issubset(merged.columns):
        corners = merged["home_corners"] + merged["away_corners"]
        corners_settled = settled & merged["home_corners"].notna() & merged["away_corners"].notna()
        merged["actual_total_corners"] = corners.where(corners_settled)
    if {"home_yellow_cards", "away_yellow_cards"}.issubset(merged.columns):
        yellows = merged["home_yellow_cards"] + merged["away_yellow_cards"]
        cards_settled = settled & merged["home_yellow_cards"].notna() & merged["away_yellow_cards"].notna()
        merged["actual_total_yellow_cards"] = yellows.where(cards_settled)
    if {"home_red_cards", "away_red_cards"}.issubset(merged.columns):
        reds = merged["home_red_cards"] + merged["away_red_cards"]
        red_settled = settled & merged["home_red_cards"].notna() & merged["away_red_cards"].notna()
        merged["actual_total_red_cards"] = reds.where(red_settled)

    merged = merged.drop(
        columns=["home_goals", "away_goals", *optional_stats], errors="ignore"
    )
    now = datetime.now(timezone.utc).isoformat()
    history_events = []
    newly_settled = 0
    for index, row in merged.loc[settled].iterrows():
        prediction_id = str(row.get("prediction_id"))
        previous = previous_by_prediction.get(prediction_id, {})
        previous_clean = {
            key: (None if pd.isna(value) else value)
            for key, value in previous.items()
        }
        # Preserve previously observed optional statistics when a later provider
        # refresh omits them; absence is not evidence that the actual changed.
        for key, value in previous_clean.items():
            if key not in merged.columns:
                merged[key] = pd.NA
            if pd.isna(merged.at[index, key]):
                merged.at[index, key] = value
        snapshot = {
            key: (None if pd.isna(merged.at[index, key]) else merged.at[index, key])
            for key in merged.columns if key.startswith("actual_")
        }
        current_clean = {key: value for key, value in snapshot.items() if value is not None}
        settled_at = (
            merged.at[index, "settled_at_utc"]
            if "settled_at_utc" in merged.columns else None
        )
        if not previous_clean:
            event_type = "settled"
            newly_settled += 1
            merged.at[index, "settlement_status"] = "settled"
            if settled_at is None or pd.isna(settled_at):
                merged.at[index, "settled_at_utc"] = now
        elif any(
            previous_clean[key] != current_clean[key]
            for key in previous_clean.keys() & current_clean.keys()
        ):
            event_type = "corrected"
            merged.at[index, "settlement_status"] = "corrected"
            if settled_at is None or pd.isna(settled_at):
                merged.at[index, "settled_at_utc"] = now
        else:
            event_type = None
            current_status = (
                merged.at[index, "settlement_status"]
                if "settlement_status" in merged.columns else None
            )
            if current_status is None or pd.isna(current_status):
                merged.at[index, "settlement_status"] = "settled"
        if event_type:
            event_payload = {
                "prediction_id": prediction_id,
                "fixture_id": str(row.get("fixture_id")),
                "event_type": event_type,
                "previous_actuals": previous_clean or None,
                "current_actuals": snapshot,
                "source": "fixture_reconciliation",
                "detected_at_utc": now,
            }
            fingerprint = hashlib.sha256(
                json.dumps(event_payload, sort_keys=True, default=str).encode("utf-8")
            ).hexdigest()
            event_payload["event_key"] = f"{prediction_id}:{fingerprint}"
            history_events.append(event_payload)
    if history_events:
        history_path = DATA / "settlement_history.csv"
        prior_history = _read_table(history_path, "kfi_settlement_history")
        combined_history = pd.concat(
            [prior_history, pd.DataFrame(history_events)], ignore_index=True
        ).drop_duplicates("event_key", keep="last")
        _write_table(
            combined_history, history_path,
            "kfi_settlement_history", ["event_key"]
        )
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

def load_active_serving_artifacts(markets=None):
    """Load only governed, calibrated per-market ONNX pointers for shadow inference.

    This is intentionally database-only: a missing database or schema never
    falls back to a local artifact or changes the existing prediction engine.
    """
    global _LAST_DATABASE_ERROR
    url = _database_url()
    if not url:
        return {}
    requested = list(markets or ("1x2", "totals", "btts"))
    if not requested:
        return {}
    try:
        import psycopg
        from psycopg.rows import dict_row
        with psycopg.connect(url, connect_timeout=8, row_factory=dict_row) as conn:
            rows = conn.execute(
                """SELECT p.market, p.model_name, p.model_version, p.artifact_sha256,
                          p.traffic_enabled, p.traffic_enabled_by, p.traffic_enabled_at,
                          a.artifact_bytes, a.input_schema, a.output_schema,
                          a.validation_status, r.state AS registry_state,
                          r.calibration_status, e.status AS experiment_status,
                          a.artifact_id
                   FROM kfi_model_serving_pointers p
                   JOIN kfi_model_artifacts a ON a.artifact_id = p.artifact_id
                   JOIN kfi_model_registry r
                     ON r.model_name = p.model_name
                    AND r.model_version = p.model_version
                    AND r.market = p.market
                   JOIN kfi_model_experiments e ON e.experiment_id = a.experiment_id
                   WHERE p.market = ANY(%s)
                     AND a.validation_status = 'validated'
                     AND r.state IN ('approved', 'production')
                     AND r.calibration_status IN ('passed', 'waived_with_audit')
                     AND e.status = 'completed'""",
                (requested,),
            ).fetchall()
        _LAST_DATABASE_ERROR = None
        return {str(row["market"]).lower(): dict(row) for row in rows}
    except Exception as exc:
        _LAST_DATABASE_ERROR = f"{type(exc).__name__}: {exc}"
        return {}

