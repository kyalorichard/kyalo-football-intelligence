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
