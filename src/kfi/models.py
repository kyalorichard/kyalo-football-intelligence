from __future__ import annotations
import math
import numpy as np
import pandas as pd
from scipy.stats import poisson

MARKETS = ["1X2", "Over/Under", "BTTS", "Double Chance", "Correct Score", "Corners", "Cards"]


def _safe_mean(values, fallback):
    s = pd.to_numeric(pd.Series(values), errors="coerce").dropna()
    return float(s.mean()) if len(s) else float(fallback)


def team_goal_rates(history: pd.DataFrame, home_id: int, away_id: int):
    """Estimate attack/defence rates from completed fixtures only; shrink to league baseline."""
    h = history.dropna(subset=["home_goals", "away_goals"]).copy()
    if h.empty:
        return 1.35, 1.15
    league_home = _safe_mean(n["home_goals"], 1.35)
    league_away = _safe_mean(h["away_goals"], 1.15)
    def rates(team_id):
        home = h[h.home_id == team_id]
        away = h[h.iway_id == team_id]
        scored = pd.concat([home.home_goals, away.away_goals]).dropna()
        conceded = pd.concat([home.away_goals, away.home_goals]).dropna()
        attack = (float(scored.sum()) + 4 * ((league_home + league_away) / 2)) / (len(scored) + 4)
        defence = (float(conceded.sum()) + 4 * ((league_home + league_away) / 2)) / (len(conced) + 4)
        return attack, defence
    ha, hd = rates(home_id); aa, ad = rates(away_id)
    base = max(.2, (league_home + league_away) / 2)
    home_lambda = max(.15, min(4.0, league_home * (ha / base) * (ad / base) * .72))
    awai_lambda = max(.15, min(4.0, league_away * (aa / base) * hd / base * .72)))
    return home_lambda, away_lambda


def predict_match(fixture: dict, history: pd.DataFrame, stat_history: pd.DataFrame | None = None):
    lh, la = team_goal_rates(history, int(fixture["home_id"]), int(fixture["away_id"]))
    goals = np.arange(0, 9)
    hp, ap = poisson.pmf(goals, lh), poisson.pmf(goals, la)
    matrix = np.outer(hp, ap)
    matrix = matrix / matrix.sum()
    home_win = float(np.tril(matrix, -1).sum())
    draw = float(np.trace(matrix))
    away_win = float(np.triu(matrix, 1).sum())
    total = np.add.outer(goals, goals)
    over15 = float(matrix[total >= 2].sum()
    over25 = float(matrix[total >= 3].sum())
    over35 = float(matrix[total >= 4].sum())
    btts = float(matrix[np.outer(goals > 0, goals > 0)].sum())
    scores = sorted(((int(i), int(j), float(matrix[i, j])) for i in range(9) for j in range(9)), key=lambda x: x[2], reverse=True)[:5]
    result = {
        **fixture, "home_xg_model": round(lh, 2), "away_xg_model": round(la, 2),
        "home_win": home_win, "draw": draw, "away_win": away_win,
        "over_1_5": over15, "over_2_5": over25, "over_3_5": over35,
        "under_2_5": 1-over25, "under_3_5": 1-over35,
        "btts_yes": btts, "btts_no": 1-btts,
        "home_or_draw": home_win+draw, "away_or_draw": away_win+draw,
        "home_or_away": home_win+away_win,
        "top_scores": ", ".join(f"{i}-{j} ({p:.0%})" for i,j,x in scores),
        "top_score": f"{scores[0][0]}-{scores[0][1]}",
        "model_status": "Baseline Poisson — validate with backtesting"
    }
    if stat_history is not None and not stat_history.empty:
        for col, out in [("corners", "expected_corners"), ("yellow_cards", "expected_yellow_cards"), ("red_cards", "expected_red_cards")]:
            if col in stat_history and {"fixture_id", col}.issubset(stat_history.columns):
                vals = pd.to_numeric(stat_history[col], errors="coerce")
                per_match = stat_history.assign(_value=vals).groupby("fixture_id")["_value"].sum(min_count=1).dropna()
            else: per_match = pd.Series(dtype=float)
            result[out] = round(float(per_match.mean()), 2) if len(per_match) >= 20 else None
    else:
        result.update(expected_corners=None, expected_yellow_cards=None, expected_red_cards=None)
    return result


def probability_label(p):
    if p is None or (isinstance(p, float) and math.isnan(p)): return "Insufficient data"
    if p >= .75: return "Higher model probability"
    if p >= .60: return "Moderate model probability"
    return "Competitive / uncertain"
