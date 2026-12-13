"""Competition-adjusted team performance analytics from completed scorelines.

These are descriptive indicators. They do not use xG, shots, possession or
other event statistics, and should not be interpreted as calibrated forecasts.
"""
from __future__ import annotations

import math
import pandas as pd

from .competition import completed_matches


def _wilson_interval(successes: int, n: int, z: float = 1.96):
    if n <= 0:
        return (None, None)
    p = successes / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    margin = z * math.sqrt((p * (1 - p) + z * z / (4 * n)) / n) / denom
    return max(0.0, centre - margin), min(1.0, centre + margin)


def team_match_rows(fixtures: pd.DataFrame) -> pd.DataFrame:
    """Expand completed fixtures into two team-relative observations per match."""
    matches = completed_matches(fixtures)
    columns = [
        "Team", "Opponent", "Venue", "Date", "GF", "GA", "Goal difference",
        "Result", "Points", "Clean sheet", "BTTS", "Over 2.5",
    ]
    if matches.empty:
        return pd.DataFrame(columns=columns)
    rows = []
    for row in matches.itertuples(index=False):
        hg, ag = int(row.home_goals), int(row.away_goals)
        common = {"Date": row.date}
        for team, opponent, venue, gf, ga in (
            (str(row.home_team), str(row.away_team), "Home", hg, ag),
            (str(row.away_team), str(row.home_team), "Away", ag, hg),
        ):
            result = "W" if gf > ga else "L" if gf < ga else "D"
            rows.append({
                **common, "Team": team, "Opponent": opponent, "Venue": venue,
                "GF": gf, "GA": ga, "Goal difference": gf - ga,
                "Result": result, "Points": 3 if result == "W" else 1 if result == "D" else 0,
                "Clean sheet": ga == 0, "BTTS": gf > 0 and ga > 0,
                "Over 2.5": gf + ga > 2.5,
            })
    return pd.DataFrame(rows).sort_values("Date", ascending=False, kind="stable").reset_index(drop=True)


def team_performance_table(fixtures: pd.DataFrame, min_matches: int = 5) -> pd.DataFrame:
    """Summarise teams and calculate competition-relative scoring indices.

    Teams below min_matches remain visible, but are marked Insufficient sample
    and receive no performance rank.
    """
    rows = team_match_rows(fixtures)
    columns = [
        "Team", "Matches", "Wins", "Draws", "Losses", "Points", "Points per match",
        "Win rate", "Win rate 95% low", "Win rate 95% high",
        "Goals for", "Goals against", "GF per match", "GA per match",
        "Attack index", "Defence index", "Goal difference per match",
        "Goal-difference SD", "Clean-sheet rate", "BTTS rate", "Over 2.5 rate",
        "Sample status", "Performance rank",
    ]
    if rows.empty:
        return pd.DataFrame(columns=columns)
    league_gf = float(rows["GF"].mean())
    league_ga = float(rows["GA"].mean())
    records = []
    for team, group in rows.groupby("Team", sort=True):
        n = len(group)
        wins = int(group["Result"].eq("W").sum())
        draws = int(group["Result"].eq("D").sum())
        losses = int(group["Result"].eq("L").sum())
        low, high = _wilson_interval(wins, n)
        gf = float(group["GF"].sum())
        ga = float(group["GA"].sum())
        gf_pm = gf / n
        ga_pm = ga / n
        enough = n >= int(min_matches)
        records.append({
            "Team": team, "Matches": n, "Wins": wins, "Draws": draws, "Losses": losses,
            "Points": int(group["Points"].sum()),
            "Points per match": float(group["Points"].mean()),
            "Win rate": wins / n,
            "Win rate 95% low": low, "Win rate 95% high": high,
            "Goals for": int(gf), "Goals against": int(ga),
            "GF per match": gf_pm, "GA per match": ga_pm,
            "Attack index": (gf_pm / league_gf * 100) if league_gf > 0 else None,
            "Defence index": (league_ga / ga_pm * 100) if ga_pm > 0 else None,
            "Goal difference per match": float(group["Goal difference"].mean()),
            "Goal-difference SD": float(group["Goal difference"].std(ddof=1)) if n > 1 else None,
            "Clean-sheet rate": float(group["Clean sheet"].mean()),
            "BTTS rate": float(group["BTTS"].mean()),
            "Over 2.5 rate": float(group["Over 2.5"].mean()),
            "Sample status": "Eligible" if enough else "Insufficient sample",
            "Performance rank": None,
        })
    table = pd.DataFrame(records)
    eligible = table["Matches"] >= int(min_matches)
    ranked = table.loc[eligible].sort_values(
        ["Points per match", "Goal difference per match", "GF per match"],
        ascending=[False, False, False], kind="stable"
    )
    table.loc[ranked.index, "Performance rank"] = range(1, len(ranked) + 1)
    return table.sort_values(
        ["Sample status", "Performance rank", "Team"],
        ascending=[True, True, True], na_position="last", kind="stable"
    ).reset_index(drop=True)


def team_venue_performance(fixtures: pd.DataFrame, min_matches: int = 3) -> pd.DataFrame:
    """Home/away performance splits, with sample-size flags."""
    rows = team_match_rows(fixtures)
    columns = ["Team", "Venue", "Matches", "Wins", "Draws", "Losses",
               "Points per match", "GF per match", "GA per match",
               "Clean-sheet rate", "BTTS rate", "Sample status"]
    if rows.empty:
        return pd.DataFrame(columns=columns)
    records = []
    for (team, venue), group in rows.groupby(["Team", "Venue"], sort=True):
        n = len(group)
        records.append({
            "Team": team, "Venue": venue, "Matches": n,
            "Wins": int(group["Result"].eq("W").sum()),
            "Draws": int(group["Result"].eq("D").sum()),
            "Losses": int(group["Result"].eq("L").sum()),
            "Points per match": float(group["Points"].mean()),
            "GF per match": float(group["GF"].mean()),
            "GA per match": float(group["GA"].mean()),
            "Clean-sheet rate": float(group["Clean sheet"].mean()),
            "BTTS rate": float(group["BTTS"].mean()),
            "Sample status": "Eligible" if n >= int(min_matches) else "Insufficient sample",
        })
    return pd.DataFrame(records, columns=columns)


def compare_team_performance(fixtures: pd.DataFrame, teams: list[str]) -> pd.DataFrame:
    """Return comparable team summaries for selected teams in the same competition."""
    table = team_performance_table(fixtures, min_matches=1)
    if table.empty:
        return table
    return table[table["Team"].isin(teams)].copy().reset_index(drop=True)
