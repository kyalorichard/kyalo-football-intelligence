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



def _history_metrics(history: pd.DataFrame) -> dict:
    """Compact, JSON-safe summary for a chronological team-relative sample."""
    sample = history.copy()
    n = len(sample)
    if not n:
        return {"matches": 0, "wins": 0, "draws": 0, "losses": 0,
                "points": 0, "points_per_match": None, "goals_for": 0,
                "goals_against": 0, "clean_sheets": 0, "btts": 0,
                "over_2_5": 0}
    return {
        "matches": int(n),
        "wins": int(sample["Result"].eq("W").sum()),
        "draws": int(sample["Result"].eq("D").sum()),
        "losses": int(sample["Result"].eq("L").sum()),
        "points": int(sample["Points"].sum()),
        "points_per_match": round(float(sample["Points"].mean()), 3),
        "goals_for": int(sample["GF"].sum()),
        "goals_against": int(sample["GA"].sum()),
        "clean_sheets": int(sample["Clean sheet"].sum()),
        "btts": int(sample["BTTS"].sum()),
        "over_2_5": int(sample["Over 2.5"].sum()),
    }


def build_historical_team_intelligence(
    fixtures: pd.DataFrame,
    home_team: str,
    away_team: str,
    windows=(5, 10, 15),
) -> dict:
    """Build pre-match form, venue splits, H2H and table context from completed scores.

    The caller must pass fixtures restricted to the relevant competition/season
    and, for a pre-match view, only results available before the target kickoff.
    """
    if not windows or any(int(n) < 1 for n in windows):
        raise ValueError("windows must contain positive match counts.")
    matches = completed_matches(fixtures)
    home_history = build_team_match_history(matches, home_team)
    away_history = build_team_match_history(matches, away_team)

    def venue_sample(history, venue):
        if history.empty or "Venue" not in history.columns:
            return _history_metrics(pd.DataFrame())
        return _history_metrics(history[history["Venue"].eq(venue)].head(max(windows)))

    home_key, away_key = _team_key(home_team), _team_key(away_team)
    h2h_mask = (
        matches["home_team"].map(_team_key).isin([home_key, away_key])
        & matches["away_team"].map(_team_key).isin([home_key, away_key])
        & (matches["home_team"].map(_team_key) != matches["away_team"].map(_team_key))
    )
    h2h = matches.loc[h2h_mask].copy().sort_values("date", ascending=False, kind="stable")
    h2h_rows = []
    for row in h2h.head(10).itertuples(index=False):
        hg, ag = int(row.home_goals), int(row.away_goals)
        if _team_key(row.home_team) == home_key:
            home_goals, away_goals = hg, ag
        else:
            home_goals, away_goals = ag, hg
        h2h_rows.append({
            "date": row.date.isoformat(),
            "home_team_goals": home_goals,
            "away_team_goals": away_goals,
            "total_goals": home_goals + away_goals,
            "result_for_home_team": (
                "W" if home_goals > away_goals else
                "L" if home_goals < away_goals else "D"
            ),
        })

    table = build_competition_table(matches)
    rank_lookup = {
        str(row.Team): int(index + 1)
        for index, row in table.iterrows()
    }
    exact_rank = {_team_key(team): rank for team, rank in rank_lookup.items()}

    return {
        "source_matches": int(len(matches)),
        "home_team": {
            "team": str(home_team),
            "form": {int(n): _history_metrics(home_history.head(int(n))) for n in windows},
            "home_form": venue_sample(home_history, "Home"),
            "away_form": venue_sample(home_history, "Away"),
            "league_position": exact_rank.get(home_key),
        },
        "away_team": {
            "team": str(away_team),
            "form": {int(n): _history_metrics(away_history.head(int(n))) for n in windows},
            "home_form": venue_sample(away_history, "Home"),
            "away_form": venue_sample(away_history, "Away"),
            "league_position": exact_rank.get(away_key),
        },
        "head_to_head": {
            "matches_available": int(len(h2h)),
            "recent_matches": h2h_rows,
            "home_team_wins": int(sum(x["result_for_home_team"] == "W" for x in h2h_rows)),
            "draws": int(sum(x["result_for_home_team"] == "D" for x in h2h_rows)),
            "away_team_wins": int(sum(x["result_for_home_team"] == "L" for x in h2h_rows)),
        },
        "standings": table.to_dict(orient="records"),
        "data_limitations": [
            "Only completed scorelines are used.",
            "No xG, shots, possession or player availability data are inferred.",
            "Standings and form are only as complete as the supplied fixture history.",
            "The caller is responsible for competition, season and pre-kickoff filtering.",
        ],
    }
