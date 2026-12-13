"""Competition and team intelligence derived from completed match results."""
from __future__ import annotations

import re
import pandas as pd


def _team_key(value):
    return re.sub(r"[^a-z0-9]+", " ", str(value).lower()).strip()


def completed_matches(fixtures: pd.DataFrame) -> pd.DataFrame:
    required = {"home_team", "away_team", "home_goals", "away_goals", "date"}
    if fixtures.empty or not required.issubset(fixtures.columns):
        return pd.DataFrame(columns=list(required))
    data = fixtures.copy()
    data["home_goals"] = pd.to_numeric(data["home_goals"], errors="coerce")
    data["away_goals"] = pd.to_numeric(data["away_goals"], errors="coerce")
    if "status" in data:
        data = data[data["status"].astype(str).str.upper().isin(["FT", "AET", "PEN"])]
    data = data.dropna(subset=["home_team", "away_team", "home_goals", "away_goals", "date"])
    data["date"] = pd.to_datetime(data["date"], errors="coerce", utc=True)
    return data.dropna(subset=["date"]).sort_values("date", kind="stable")


def build_competition_table(fixtures: pd.DataFrame) -> pd.DataFrame:
    """Build points table from completed scores; does not mix competitions."""
    matches = completed_matches(fixtures)
    if matches.empty:
        return pd.DataFrame(columns=["Team", "P", "W", "D", "L", "GF", "GA", "GD", "Pts"])
    rows = []
    for match in matches.itertuples(index=False):
        hg, ag = int(match.home_goals), int(match.away_goals)
        if hg > ag:
            hp, ap, hr, ar = 3, 0, "W", "L"
        elif hg < ag:
            hp, ap, hr, ar = 0, 3, "L", "W"
        else:
            hp, ap, hr, ar = 1, 1, "D", "D"
        rows.extend([
            {"Team": str(match.home_team), "P": 1, "W": int(hr == "W"), "D": int(hr == "D"),
             "L": int(hr == "L"), "GF": hg, "GA": ag, "Pts": hp},
            {"Team": str(match.away_team), "P": 1, "W": int(ar == "W"), "D": int(ar == "D"),
             "L": int(ar == "L"), "GF": ag, "GA": hg, "Pts": ap},
        ])
    table = pd.DataFrame(rows).groupby("Team", as_index=False).sum()
    table["GD"] = table["GF"] - table["GA"]
    return table.sort_values(["Pts", "GD", "GF", "Team"], ascending=[False, False, False, True]).reset_index(drop=True)


def build_team_match_history(fixtures: pd.DataFrame, team_name: str) -> pd.DataFrame:
    """Return a team's completed matches, newest first, with team-relative outcomes."""
    matches = completed_matches(fixtures)
    if matches.empty:
        return pd.DataFrame()
    target = _team_key(team_name)
    home = matches["home_team"].map(_team_key) == target
    away = matches["away_team"].map(_team_key) == target
    h = matches.loc[home].copy()
    h["Venue"] = "Home"
    h["Opponent"] = h["away_team"]
    h["GF"], h["GA"] = h["home_goals"], h["away_goals"]
    a = matches.loc[away].copy()
    a["Venue"] = "Away"
    a["Opponent"] = a["home_team"]
    a["GF"], a["GA"] = a["away_goals"], a["home_goals"]
    history = pd.concat([h, a], ignore_index=True)
    if history.empty:
        return history
    history["GF"] = pd.to_numeric(history["GF"], errors="coerce")
    history["GA"] = pd.to_numeric(history["GA"], errors="coerce")
    history["Result"] = "D"
    history.loc[history["GF"] > history["GA"], "Result"] = "W"
    history.loc[history["GF"] < history["GA"], "Result"] = "L"
    history["Points"] = history["Result"].map({"W": 3, "D": 1, "L": 0})
    history["Clean sheet"] = history["GA"].eq(0)
    history["BTTS"] = history["GF"].gt(0) & history["GA"].gt(0)
    history["Over 2.5"] = (history["GF"] + history["GA"]) > 2.5
    return history.sort_values("date", ascending=False, kind="stable").reset_index(drop=True)


def team_form_summary(history: pd.DataFrame, windows=(5, 10, 20)) -> pd.DataFrame:
    rows = []
    for n in windows:
        sample = history.head(n)
        count = len(sample)
        rows.append({
            "Window": f"Last {n}", "Matches": count,
            "Wins": int(sample["Result"].eq("W").sum()) if count else 0,
            "Draws": int(sample["Result"].eq("D").sum()) if count else 0,
            "Losses": int(sample["Result"].eq("L").sum()) if count else 0,
            "Points": int(sample["Points"].sum()) if count else 0,
            "Points per match": round(float(sample["Points"].mean()), 3) if count else None,
            "Goals for": int(sample["GF"].sum()) if count else 0,
            "Goals against": int(sample["GA"].sum()) if count else 0,
            "Clean sheets": int(sample["Clean sheet"].sum()) if count else 0,
            "BTTS": int(sample["BTTS"].sum()) if count else 0,
            "Over 2.5": int(sample["Over 2.5"].sum()) if count else 0,
        })
    return pd.DataFrame(rows)
