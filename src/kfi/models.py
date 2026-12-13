from __future__ import annotations

import math
import numpy as np
import pandas as pd
from scipy.stats import poisson


def _safe_mean(values, fallback: float) -> float:
    series = pd.to_numeric(pd.Series(values), errors="coerce").dropna()
    return float(series.mean()) if len(series) else float(fallback)


def team_goal_rates(history: pd.DataFrame, home_id: int, away_id: int):
    """Estimate team scoring/conceding rates with shrinkage to match-history averages."""
    required = {"home_id", "away_id", "home_goals", "away_goals"}
    if history.empty or not required.issubset(history.columns):
        return 1.35, 1.15

    h = history.dropna(subset=["home_goals", "away_goals"]).copy()
    if h.empty:
        return 1.35, 1.15

    league_home = _safe_mean(h["home_goals"], 1.35)
    league_away = _safe_mean(h["away_goals"], 1.15)
    baseline = max(0.2, (league_home + league_away) / 2)

    def rates(team_id):
        home_rows = h[h["home_id"] == team_id]
        away_rows = h[h["away_id"] == team_id]
        scored = pd.concat([home_rows["home_goals"], away_rows["away_goals"]]).dropna()
        conceded = pd.concat([home_rows["away_goals"], away_rows["home_goals"]]).dropna()
        attack = (float(scored.sum()) + 4 * baseline) / (len(scored) + 4)
        defence = (float(conceded.sum()) + 4 * baseline) / (len(conceded) + 4)
        return attack, defence

    home_attack, _ = rates(home_id)
    _, home_defence = rates(home_id)
    away_attack, _ = rates(away_id)
    _, away_defence = rates(away_id)

    home_lambda = max(0.15, min(4.0, league_home * (home_attack / baseline) * (away_defence / baseline) * 0.72))
    away_lambda = max(0.15, min(4.0, league_away * (away_attack / baseline) * (home_defence / baseline) * 0.72))
    return home_lambda, away_lambda


def predict_match(fixture: dict, history: pd.DataFrame, stat_history: pd.DataFrame | None = None):
    home_rate, away_rate = team_goal_rates(
        history, int(fixture["home_id"]), int(fixture["away_id"])
    )
    goals = np.arange(0, 9)
    matrix = np.outer(poisson.pmf(goals, home_rate), poisson.pmf(goals, away_rate))
    matrix = matrix / matrix.sum()

    home_win = float(np.tril(matrix, -1).sum())
    draw = float(np.trace(matrix))
    away_win = float(np.triu(matrix, 1).sum())
    total_goals = np.add.outer(goals, goals)
    over_15 = float(matrix[total_goals >= 2].sum())
    over_25 = float(matrix[total_goals >= 3].sum())
    over_35 = float(matrix[total_goals >= 4].sum())
    btts = float(matrix[np.outer(goals > 0, goals > 0)].sum())

    scores = sorted(
        ((int(i), int(j), float(matrix[i, j])) for i in range(9) for j in range(9)),
        key=lambda item: item[2],
        reverse=True,
    )[:5]

    result = {
        **fixture,
        "home_xg_model": round(home_rate, 2),
        "away_xg_model": round(away_rate, 2),
        "home_win": home_win,
        "draw": draw,
        "away_win": away_win,
        "over_1_5": over_15,
        "over_2_5": over_25,
        "over_3_5": over_35,
        "under_2_5": 1 - over_25,
        "under_3_5": 1 - over_35,
        "btts_yes": btts,
        "btts_no": 1 - btts,
        "home_or_draw": home_win + draw,
        "away_or_draw": away_win + draw,
        "home_or_away": home_win + away_win,
        "top_scores": ", ".join(f"{i}-{j} ({p:.0%})" for i, j, p in scores),
        "top_score": f"{scores[0][0]}-{scores[0][1]}",
        "model_status": "Baseline Poisson — pending rolling backtest and calibration",
    }

    if stat_history is not None and not stat_history.empty:
        for column, output in [
            ("corners", "expected_corners"),
            ("yellow_cards", "expected_yellow_cards"),
            ("red_cards", "expected_red_cards"),
        ]:
            if column in stat_history.columns and "fixture_id" in stat_history.columns:
                values = pd.to_numeric(stat_history[column], errors="coerce")
                per_match = stat_history.assign(_value=values).groupby("fixture_id")["_value"].sum(min_count=1).dropna()
            else:
                per_match = pd.Series(dtype=float)
            result[output] = round(float(per_match.mean()), 2) if len(per_match) >= 20 else None
    else:
        result.update(
            expected_corners=None,
            expected_yellow_cards=None,
            expected_red_cards=None,
        )
    return result


def probability_label(probability):
    if probability is None or (isinstance(probability, float) and math.isnan(probability)):
        return "Insufficient data"
    if probability >= 0.75:
        return "Higher model probability"
    if probability >= 0.60:
        return "Moderate model probability"
    return "Competitive / uncertain"
