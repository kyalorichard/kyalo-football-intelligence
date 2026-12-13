from __future__ import annotations

import math
import numpy as np
import pandas as pd
from scipy.stats import poisson, nbinom
from scipy.special import xlogy


def _numeric(series):
    return pd.to_numeric(series, errors="coerce").dropna()


def _mean_shrunk(values, prior: float, strength: float = 5.0) -> float:
    x = _numeric(values)
    return float((x.sum() + strength * prior) / (len(x) + strength))


def team_goal_rates(history: pd.DataFrame, home_id: int, away_id: int):
    """Empirical attack/defence rates shrunk toward the competition scoring baseline."""
    required = {"home_id", "away_id", "home_goals", "away_goals"}
    if history.empty or not required.issubset(history.columns):
        return 1.35, 1.15
    h = history.dropna(subset=["home_goals", "away_goals"]).copy()
    if h.empty:
        return 1.35, 1.15
    league_home = max(0.1, float(h.home_goals.mean()))
    league_away = max(0.1, float(h.away_goals.mean()))
    baseline = max(0.1, (league_home + league_away) / 2)

    def team_rates(team_id):
        home_rows = h[h.home_id == team_id]
        away_rows = h[h.away_id == team_id]
        scored = pd.concat([home_rows.home_goals, away_rows.away_goals])
        conceded = pd.concat([home_rows.away_goals, away_rows.home_goals])
        attack = _mean_shrunk(scored, baseline)
        defence = _mean_shrunk(conceded, baseline)
        return attack / baseline, defence / baseline

    home_attack, home_defence = team_rates(home_id)
    away_attack, away_defence = team_rates(away_id)
    home_lambda = np.clip(league_home * home_attack * away_defence, 0.15, 4.5)
    away_lambda = np.clip(league_away * away_attack * home_defence, 0.15, 4.5)
    return float(home_lambda), float(away_lambda)


def _count_distribution(values, minimum_n=20):
    """Fit a Poisson or moment-matched negative binomial count distribution."""
    x = _numeric(values)
    if len(x) < minimum_n:
        return None
    mean = float(x.mean())
    variance = float(x.var(ddof=1))
    if mean <= 0:
        return None
    if variance <= mean * 1.05:
        return {"family": "Poisson", "mean": mean, "dist": poisson(mu=mean)}
    # NB parameterisation: mean = r(1-p)/p, variance = mean + mean^2/r.
    r = mean**2 / max(variance - mean, 1e-8)
    p = r / (r + mean)
    return {"family": "Negative Binomial", "mean": mean, "dist": nbinom(n=r, p=p)}


def _count_markets(stat_history, stat_column, minimum_n=20):
    if stat_history is None or stat_history.empty or not {"fixture_id", stat_column}.issubset(stat_history.columns):
        return None
    per_match = pd.to_numeric(stat_history[stat_column], errors="coerce").groupby(stat_history.fixture_id).sum(min_count=1).dropna()
    return _count_distribution(per_match, minimum_n=minimum_n)


def predict_match(fixture: dict, history: pd.DataFrame, stat_history: pd.DataFrame | None = None):
    """Baseline independent-Poisson goals model plus empirical count-market distributions."""
    home_id, away_id = int(fixture["home_id"]), int(fixture["away_id"])
    home_rate, away_rate = team_goal_rates(history, home_id, away_id)
    goals = np.arange(0, 12)
    matrix = np.outer(poisson.pmf(goals, home_rate), poisson.pmf(goals, away_rate))
    matrix /= matrix.sum()
    home_win = float(np.tril(matrix, -1).sum())
    draw = float(np.trace(matrix))
    away_win = float(np.triu(matrix, 1).sum())
    total_goals = np.add.outer(goals, goals)
    over15 = float(matrix[total_goals >= 2].sum())
    over25 = float(matrix[total_goals >= 3].sum())
    over35 = float(matrix[total_goals >= 4].sum())
    btts = float(matrix[np.outer(goals > 0, goals > 0)].sum())
    score_candidates = sorted(
        ((int(i), int(j), float(matrix[i, j])) for i in range(len(goals)) for j in range(len(goals))),
        key=lambda item: item[2], reverse=True
    )[:5]
    result = {
        **fixture,
        "home_xg_model": round(home_rate, 3),
        "away_xg_model": round(away_rate, 3),
        "home_win": home_win, "draw": draw, "away_win": away_win,
        "over_1_5": over15, "over_2_5": over25, "over_3_5": over35,
        "under_2_5": 1-over25, "under_3_5": 1-over35,
        "btts_yes": btts, "btts_no": 1-btts,
        "home_or_draw": home_win+draw,
        "away_or_draw": away_win+draw,
        "home_or_away": home_win+away_win,
        "top_scores": ", ".join(f"{i}-{j} ({p:.1%})" for i,j,p in score_candidates),
        "top_score": f"{score_candidates[0][0]}-{score_candidates[0][1]}",
        "score_matrix": matrix.tolist(),
        "history_n": int(len(history)),
        "model_status": "Independent Poisson baseline; not yet calibrated",
    }
    corners = _count_markets(stat_history, "corners")
    yellows = _count_markets(stat_history, "yellow_cards")
    reds = _count_markets(stat_history, "red_cards")
    result.update({
        "expected_corners": corners["mean"] if corners else None,
        "corners_model_family": corners["family"] if corners else "Insufficient data",
        "corners_over_8_5": float(corners["dist"].sf(8)) if corners else None,
        "corners_over_9_5": float(corners["dist"].sf(9)) if corners else None,
        "corners_over_10_5": float(corners["dist"].sf(10)) if corners else None,
        "expected_yellow_cards": yellows["mean"] if yellows else None,
        "cards_model_family": yellows["family"] if yellows else "Insufficient data",
        "yellow_over_2_5": float(yellows["dist"].sf(2)) if yellows else None,
        "yellow_over_3_5": float(yellows["dist"].sf(3)) if yellows else None,
        "yellow_over_4_5": float(yellows["dist"].sf(4)) if yellows else None,
        "expected_red_cards": reds["mean"] if reds else None,
    })
    return result


def walk_forward_backtest(completed: pd.DataFrame, max_test: int = 100, minimum_train: int = 30):
    """Chronological same-competition backtest with no future matches in each training set."""
    required = {"date","league_id","fixture_id","home_id","away_id","home_goals","away_goals"}
    if completed.empty or not required.issubset(completed.columns):
        return {"n_test": 0, "message": "Required historical fields are unavailable."}, pd.DataFrame()
    data = completed.dropna(subset=list(required)).sort_values("date").copy()
    if len(data) <= minimum_train:
        return {"n_test": 0, "message": f"Need more than {minimum_train} completed matches."}, pd.DataFrame()
    test_rows = data.tail(max_test)
    records = []
    for row in test_rows.itertuples(index=False):
        train = data[
            (data.league_id == row.league_id)
            & (data.date < row.date)
            & (data.fixture_id != row.fixture_id)
        ]
        if len(train) < minimum_train:
            continue
        fixture = row._asdict()
        pred = predict_match(fixture, train, None)
        actual = 0 if row.home_goals > row.away_goals else (1 if row.home_goals == row.away_goals else 2)
        probs = np.array([pred["home_win"], pred["draw"], pred["away_win"]], dtype=float)
        probs = np.clip(probs, 1e-12, 1)
        probs /= probs.sum()
        onehot = np.eye(3)[actual]
        records.append({
            "date": row.date, "league_id": row.league_id,
            "home_team": getattr(row, "home_team", ""),
            "away_team": getattr(row, "away_team", ""),
            "actual": ["Home","Draw","Away"][actual],
            "predicted": ["Home","Draw","Away"][int(np.argmax(probs))],
            "p_home": probs[0], "p_draw": probs[1], "p_away": probs[2],
            "brier": float(np.mean((probs-onehot)**2)),
            "log_loss": float(-np.log(probs[actual])),
            "correct": int(np.argmax(probs) == actual),
        })
    predictions = pd.DataFrame(records)
    if predictions.empty:
        return {"n_test": 0, "message": "Insufficient prior same-competition training history for selected test window."}, predictions
    report = {
        "n_test": int(len(predictions)),
        "brier": float(predictions.brier.mean()),
        "log_loss": float(predictions.log_loss.mean()),
        "accuracy": float(predictions.correct.mean()),
        "period_start": str(predictions.date.min()),
        "period_end": str(predictions.date.max()),
        "method": "Chronological expanding-window; competition-specific training",
    }
    return report, predictions
