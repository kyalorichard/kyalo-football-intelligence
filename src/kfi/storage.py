from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
DATA.mkdir(exist_ok=True)
FIXTURES = DATA / "fixtures.csv"
STATS = DATA / "team_match_stats.csv"


def save_fixtures(rows):
    incoming = pd.DataFrame(rows)
    if incoming.empty:
        return 0
    old = pd.read_csv(FIXTURES) if FIXTURES.exists() else pd.DataFrame()
    merged = pd.concat([old, incoming], ignore_index=True).drop_duplicates("fixture_id", keep="last")

    # Reconcile exact cross-provider match keys. Prefer the row with the most
    # reliable kickoff precision while preserving the contributing sources.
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

    merged.to_csv(FIXTURES, index=False)
    return len(incoming)


def load_fixtures():
    columns = [
        "fixture_id", "date", "status", "league_id", "league", "country", "season",
        "home_id", "home_team", "away_id", "away_team", "home_goals", "away_goals",
    ]
    return pd.read_csv(FIXTURES) if FIXTURES.exists() else pd.DataFrame(columns=columns)


def save_stats(rows):
    incoming = pd.DataFrame(rows)
    if incoming.empty:
        return 0
    old = pd.read_csv(STATS) if STATS.exists() else pd.DataFrame()
    merged = pd.concat([old, incoming], ignore_index=True).drop_duplicates(
        ["fixture_id", "team_id"], keep="last"
    )
    merged.to_csv(STATS, index=False)
    return len(incoming)


def load_stats():
    return pd.read_csv(STATS) if STATS.exists() else pd.DataFrame()


# Backtest history is stored locally for convenience. Streamlit Community Cloud
# files are ephemeral; use a managed database for durable production tracking.
PERFORMANCE = DATA / "model_performance_history.csv"


def save_performance_records(records):
    incoming = pd.DataFrame(records)
    if incoming.empty:
        return 0
    old = pd.read_csv(PERFORMANCE) if PERFORMANCE.exists() else pd.DataFrame()
    merged = pd.concat([old, incoming], ignore_index=True)
    keys = [c for c in ["model", "fixture_id", "date"] if c in merged.columns]
    if keys:
        merged = merged.drop_duplicates(keys, keep="last")
    merged.to_csv(PERFORMANCE, index=False)
    return len(incoming)


def load_performance_records():
    return pd.read_csv(PERFORMANCE) if PERFORMANCE.exists() else pd.DataFrame()


# User-generated forecast snapshots. CSV is convenient for the prototype; it is
# not durable on Streamlit Community Cloud and should later move to PostgreSQL.
PREDICTIONS = DATA / "prediction_ledger.csv"


def save_prediction_records(records):
    incoming = pd.DataFrame(records)
    if incoming.empty:
        return 0
    required = {"prediction_id", "fixture_id", "generated_at_utc", "model_version"}
    missing = required - set(incoming.columns)
    if missing:
        raise ValueError(f"Prediction records are missing required fields: {sorted(missing)}")
    old = pd.read_csv(PREDICTIONS) if PREDICTIONS.exists() else pd.DataFrame()
    merged = pd.concat([old, incoming], ignore_index=True)
    merged = merged.drop_duplicates("prediction_id", keep="last")
    merged.to_csv(PREDICTIONS, index=False)
    return len(incoming)


def load_prediction_records():
    return pd.read_csv(PREDICTIONS) if PREDICTIONS.exists() else pd.DataFrame()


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
    merged.to_csv(PREDICTIONS, index=False)
    return newly_settled
