from __future__ import annotations

import math
import numpy as np
import pandas as pd


MODEL_VERSION = "kfi-poisson-elo-dc-v2-venue"
MODEL_CALIBRATION_STATUS = "uncalibrated_research_baseline"


def _numeric(series):
    return pd.to_numeric(series, errors="coerce").dropna()

def prior_fixture_mask(history: pd.DataFrame, target) -> pd.Series:
    """Leakage-safe cutoff respecting source kickoff precision."""
    if history.empty or "date" not in history.columns:
        return pd.Series(False, index=history.index)
    target_date = pd.to_datetime(target.get("date"), errors="coerce", utc=True)
    if pd.isna(target_date):
        return pd.Series(False, index=history.index)

    target_precision = target.get("kickoff_precision")
    if not target_precision:
        target_precision = "datetime" if (
            target_date.hour or target_date.minute or target_date.second
        ) else "date"
    target_exact = target_precision == "datetime"

    history_dates = pd.to_datetime(history["date"], format="mixed", errors="coerce", utc=True)
    earlier_day = history_dates.dt.date < target_date.date()
    same_day = history_dates.dt.date == target_date.date()

    if "kickoff_precision" in history.columns:
        precision = history["kickoff_precision"].fillna("").astype(str)
        exact_rows = precision.eq("datetime")
        missing = precision.eq("")
        exact_rows = exact_rows | (
            missing & (
                history_dates.dt.hour.ne(0)
                | history_dates.dt.minute.ne(0)
                | history_dates.dt.second.ne(0)
            )
        )
    else:
        exact_rows = (
            history_dates.dt.hour.ne(0)
            | history_dates.dt.minute.ne(0)
            | history_dates.dt.second.ne(0)
        )

    if not target_exact:
        return earlier_day.fillna(False)
    before_same_day = exact_rows & same_day & (history_dates < target_date)
    return (earlier_day | before_same_day).fillna(False)



def _tail_complete_kickoff_cohorts(frame: pd.DataFrame, max_test: int | None):
    """Select the latest test window without splitting simultaneous kickoff cohorts.

    The requested limit is a minimum row count: if its boundary falls inside a
    kickoff timestamp cohort, every fixture at that timestamp is retained.
    """
    ordered = frame.sort_values("date", kind="stable")
    if max_test is None:
        return ordered
    limit = max(0, int(max_test))
    if limit == 0 or ordered.empty:
        return ordered.iloc[0:0]
    if len(ordered) <= limit:
        return ordered
    boundary = ordered.iloc[-limit]["date"]
    return ordered[ordered["date"] >= boundary]


def _poisson_pmf(k: int, mean: float) -> float:
    if k < 0:
        return 0.0
    if mean <= 0:
        return 1.0 if k == 0 else 0.0
    return math.exp(-mean + k * math.log(mean) - math.lgamma(k + 1))


def _negative_binomial_pmf(k: int, shape: float, mean: float) -> float:
    if k < 0 or shape <= 0 or mean <= 0:
        return 0.0
    p = shape / (shape + mean)
    log_pmf = (math.lgamma(k + shape) - math.lgamma(shape) - math.lgamma(k + 1)
               + shape * math.log(p) + k * math.log1p(-p))
    return math.exp(log_pmf)


def _count_survival(model: dict, threshold: int) -> float:
    if model["family"] == "Poisson":
        cdf = sum(_poisson_pmf(k, model["mean"]) for k in range(threshold + 1))
    else:
        cdf = sum(_negative_binomial_pmf(k, model["shape"], model["mean"])
                  for k in range(threshold + 1))
    return float(np.clip(1.0 - cdf, 0.0, 1.0))


def _date_weights(history: pd.DataFrame, as_of=None, half_life_days: float = 365.0):
    """Exponential recency weights; rows without usable dates receive neutral weight."""
    if "date" not in history or as_of is None or half_life_days <= 0:
        return np.ones(len(history), dtype=float)
    dates = pd.to_datetime(history["date"], errors="coerce", utc=True)
    cutoff = pd.to_datetime(as_of, errors="coerce", utc=True)
    if pd.isna(cutoff):
        return np.ones(len(history), dtype=float)
    age = (cutoff - dates).dt.total_seconds().to_numpy() / 86400.0
    age = np.where(np.isfinite(age), np.maximum(age, 0.0), 0.0)
    return np.power(0.5, age / float(half_life_days))


def _weighted_shrunk_mean(values, weights, prior: float, strength: float = 5.0) -> float:
    x = pd.to_numeric(pd.Series(values), errors="coerce").to_numpy(dtype=float)
    w = np.asarray(weights, dtype=float)
    valid = np.isfinite(x) & np.isfinite(w) & (w > 0)
    if not valid.any():
        return float(prior)
    return float((np.sum(x[valid] * w[valid]) + strength * prior)
                 / (np.sum(w[valid]) + strength))


def calculate_elo_ratings(history: pd.DataFrame, k_factor: float = 20.0,
                          home_advantage: float = 60.0,
                          initial_rating: float = 1500.0) -> dict:
    """Chronological Elo ratings; input row order does not affect chronology."""
    required = {"home_id", "away_id", "home_goals", "away_goals", "date"}
    if history.empty or not required.issubset(history.columns):
        return {}
    data = history.dropna(subset=list(required)).copy()
    data["date"] = pd.to_datetime(data["date"], format="mixed", errors="coerce", utc=True)
    sort_columns = ["date"] + (["fixture_id"] if "fixture_id" in data else [])
    data = data.dropna(subset=["date"]).sort_values(sort_columns, kind="stable")
    ratings = {}
    for row in data.itertuples(index=False):
        home_id, away_id = int(row.home_id), int(row.away_id)
        rh = ratings.get(home_id, float(initial_rating))
        ra = ratings.get(away_id, float(initial_rating))
        expected_home = 1.0 / (1.0 + 10.0 ** (-(rh + home_advantage - ra) / 400.0))
        actual_home = 1.0 if row.home_goals > row.away_goals else (0.5 if row.home_goals == row.away_goals else 0.0)
        delta = float(k_factor) * (actual_home - expected_home)
        ratings[home_id] = rh + delta
        ratings[away_id] = ra - delta
    return ratings


def team_goal_rates(history: pd.DataFrame, home_id: int, away_id: int,
                    as_of=None, half_life_days: float = 365.0,
                    use_elo: bool = True, strength_prior: float = 5.0):
    """Estimate fixture goal rates from recency-weighted overall and venue form.

    Venue-specific attack/defence rates are shrunk toward each team's overall
    rates. This prevents a handful of home/away observations dominating the
    forecast while still recognising venue effects.
    """
    required = {"home_id", "away_id", "home_goals", "away_goals"}
    if history.empty or not required.issubset(history.columns):
        return 1.35, 1.15
    h = history.dropna(subset=["home_goals", "away_goals"]).copy()
    if h.empty:
        return 1.35, 1.15

    for column in ("home_id", "away_id", "home_goals", "away_goals"):
        h[column] = pd.to_numeric(h[column], errors="coerce")
    h = h.dropna(subset=list(required))
    if h.empty:
        return 1.35, 1.15

    weights = _date_weights(h, as_of=as_of, half_life_days=half_life_days)
    league_home = _weighted_shrunk_mean(h["home_goals"], weights, 1.35, strength=2.0)
    league_away = _weighted_shrunk_mean(h["away_goals"], weights, 1.15, strength=2.0)
    baseline = max(0.1, (league_home + league_away) / 2.0)
    prior = max(0.0, float(strength_prior))

    def team_rates(team_id, venue):
        home_rows = h["home_id"].to_numpy() == team_id
        away_rows = h["away_id"].to_numpy() == team_id
        all_scored = np.concatenate([
            h.loc[home_rows, "home_goals"].to_numpy(dtype=float),
            h.loc[away_rows, "away_goals"].to_numpy(dtype=float),
        ])
        all_conceded = np.concatenate([
            h.loc[home_rows, "away_goals"].to_numpy(dtype=float),
            h.loc[away_rows, "home_goals"].to_numpy(dtype=float),
        ])
        all_weights = np.concatenate([weights[home_rows], weights[away_rows]])
        overall_attack = _weighted_shrunk_mean(
            all_scored, all_weights, baseline, strength=prior
        ) / baseline
        overall_defence = _weighted_shrunk_mean(
            all_conceded, all_weights, baseline, strength=prior
        ) / baseline

        selected = home_rows if venue == "home" else away_rows
        scored_column = "home_goals" if venue == "home" else "away_goals"
        conceded_column = "away_goals" if venue == "home" else "home_goals"
        venue_scored = h.loc[selected, scored_column].to_numpy(dtype=float)
        venue_conceded = h.loc[selected, conceded_column].to_numpy(dtype=float)
        venue_weights = weights[selected]
        venue_prior = league_home if venue == "home" else league_away
        conceded_prior = league_away if venue == "home" else league_home
        venue_attack = _weighted_shrunk_mean(
            venue_scored, venue_weights, venue_prior, strength=prior
        ) / max(venue_prior, 0.1)
        venue_defence = _weighted_shrunk_mean(
            venue_conceded, venue_weights, conceded_prior, strength=prior
        ) / max(conceded_prior, 0.1)

        # Weighted sample size controls how quickly venue estimates replace
        # the more stable all-venue estimate.
        effective_n = float(venue_weights.sum())
        blend = effective_n / (effective_n + max(prior, 1e-9))
        if prior == 0:
            blend = 1.0 if effective_n > 0 else 0.0
        attack = (1.0 - blend) * overall_attack + blend * venue_attack
        defence = (1.0 - blend) * overall_defence + blend * venue_defence
        return attack, defence

    home_attack, home_defence = team_rates(home_id, "home")
    away_attack, away_defence = team_rates(away_id, "away")
    home_rate = league_home * home_attack * away_defence
    away_rate = league_away * away_attack * home_defence

    if use_elo:
        ratings = calculate_elo_ratings(h)
        rating_difference = ratings.get(home_id, 1500.0) - ratings.get(away_id, 1500.0)
        elo_multiplier = math.exp(math.log(1.08) * rating_difference / 400.0)
        home_rate *= elo_multiplier
        away_rate /= elo_multiplier

    return (float(np.clip(home_rate, 0.15, 4.5)),
            float(np.clip(away_rate, 0.15, 4.5)))

def apply_dixon_coles(matrix: np.ndarray, home_rate: float,
                      away_rate: float, rho: float = -0.05) -> np.ndarray:
    """Apply Dixon-Coles low-score tau factors and renormalise."""
    adjusted = np.asarray(matrix, dtype=float).copy()
    rho = float(np.clip(rho, -0.10, 0.10))
    corrections = {
        (0, 0): 1.0 - home_rate * away_rate * rho,
        (0, 1): 1.0 + home_rate * rho,
        (1, 0): 1.0 + away_rate * rho,
        (1, 1): 1.0 - rho,
    }
    for (home_goals, away_goals), tau in corrections.items():
        if home_goals < adjusted.shape[0] and away_goals < adjusted.shape[1]:
            adjusted[home_goals, away_goals] *= max(float(tau), 1e-8)
    total = adjusted.sum()
    if not np.isfinite(total) or total <= 0:
        raise ValueError("Dixon-Coles adjustment produced an invalid score matrix.")
    return adjusted / total


def _fit_count_distribution(values, minimum_n=20):
    x = _numeric(values)
    if len(x) < minimum_n:
        return None
    mean, variance = float(x.mean()), float(x.var(ddof=1))
    if mean <= 0:
        return None
    if variance <= mean * 1.05:
        return {"family": "Poisson", "mean": mean}
    return {"family": "Negative Binomial", "mean": mean,
            "shape": mean**2 / max(variance - mean, 1e-8)}


def _count_markets(stat_history, stat_column, minimum_n=20):
    if (stat_history is None or stat_history.empty
            or not {"fixture_id", stat_column}.issubset(stat_history.columns)):
        return None
    values = pd.to_numeric(stat_history[stat_column], errors="coerce")
    per_match = values.groupby(stat_history.fixture_id).sum(min_count=1).dropna()
    return _fit_count_distribution(per_match, minimum_n)


def predict_match(fixture: dict, history: pd.DataFrame,
                  stat_history: pd.DataFrame | None = None,
                  dixon_coles_rho: float = -0.05,
                  use_elo: bool = True,
                  strength_prior: float = 5.0):
    home_id, away_id = int(fixture["home_id"]), int(fixture["away_id"])
    as_of = fixture.get("date")
    home_rate, away_rate = team_goal_rates(
        history, home_id, away_id, as_of=as_of, use_elo=use_elo,
        strength_prior=strength_prior
    )
    goals = np.arange(12)
    matrix = np.outer([_poisson_pmf(int(k), home_rate) for k in goals],
                      [_poisson_pmf(int(k), away_rate) for k in goals])
    matrix /= matrix.sum()
    matrix = apply_dixon_coles(matrix, home_rate, away_rate, rho=dixon_coles_rho)

    home_win, draw, away_win = (float(np.tril(matrix, -1).sum()),
                                float(np.trace(matrix)), float(np.triu(matrix, 1).sum()))
    outcome_probabilities = np.clip(np.array([home_win, draw, away_win], dtype=float), 1e-12, 1.0)
    outcome_probabilities /= outcome_probabilities.sum()
    normalized_entropy = float(
        -np.sum(outcome_probabilities * np.log(outcome_probabilities)) / np.log(3.0)
    )
    sorted_probabilities = np.sort(outcome_probabilities)
    distribution_uncertainty = {
        "normalized_entropy": round(normalized_entropy, 4),
        "maximum_outcome_probability": round(float(sorted_probabilities[-1]), 4),
        "top_two_probability_gap": round(float(sorted_probabilities[-1] - sorted_probabilities[-2]), 4),
        "level": (
            "high" if normalized_entropy >= 0.90 else
            "moderate" if normalized_entropy >= 0.70 else "low"
        ),
        "interpretation": (
            "Describes how dispersed the model's 1X2 probability distribution is. "
            "It is not a confidence interval, calibrated certainty score, or probability of a forecast being correct."
        ),
    }
    total_goals = np.add.outer(goals, goals)
    over15, over25, over35 = (float(matrix[total_goals >= k].sum()) for k in (2, 3, 4))
    btts = float(matrix[np.outer(goals > 0, goals > 0)].sum())
    score_candidates = sorted(
        ((int(i), int(j), float(matrix[i, j])) for i in range(12) for j in range(12)),
        key=lambda item: item[2], reverse=True)[:5]
    over_lines = {
        f"over_{line}_5": float(matrix[total_goals >= threshold].sum())
        for line, threshold in ((0, 1), (1, 2), (2, 3), (3, 4), (4, 5), (5, 6))
    }
    under_lines = {
        key.replace("over_", "under_", 1): 1.0 - probability
        for key, probability in over_lines.items()
    }
    top_score_details = [
        {"score": f"{home}-{away}", "home_goals": home, "away_goals": away,
         "probability": probability}
        for home, away, probability in score_candidates
    ]
    valid_history = history.dropna(subset=["home_goals", "away_goals"]).copy() if {"home_goals", "away_goals"}.issubset(history.columns) else pd.DataFrame()
    home_sample = int(((valid_history["home_id"] == home_id) | (valid_history["away_id"] == home_id)).sum()) if not valid_history.empty and {"home_id", "away_id"}.issubset(valid_history.columns) else 0
    away_sample = int(((valid_history["home_id"] == away_id) | (valid_history["away_id"] == away_id)).sum()) if not valid_history.empty and {"home_id", "away_id"}.issubset(valid_history.columns) else 0
    if len(valid_history) >= 150 and min(home_sample, away_sample) >= 12:
        evidence_level = "strong"
    elif len(valid_history) >= 60 and min(home_sample, away_sample) >= 6:
        evidence_level = "moderate"
    else:
        evidence_level = "limited"
    evidence = {
        "level": evidence_level,
        "competition_matches": int(len(valid_history)),
        "home_team_matches": home_sample,
        "away_team_matches": away_sample,
        "minimum_team_sample": int(min(home_sample, away_sample)),
        "interpretation": (
            "Evidence coverage only; this is not a calibrated probability of being correct."
        ),
    }
    result = {
        **fixture, "home_xg_model": round(home_rate, 3), "away_xg_model": round(away_rate, 3),
        "home_win": home_win, "draw": draw, "away_win": away_win,
        "probability_uncertainty": distribution_uncertainty,
        **over_lines, **under_lines,
        "over_1_5": over15, "over_2_5": over25, "over_3_5": over35,
        "under_2_5": 1-over25, "under_3_5": 1-over35, "btts_yes": btts, "btts_no": 1-btts,
        "home_or_draw": home_win+draw, "away_or_draw": away_win+draw,
        "home_or_away": home_win+away_win,
        "top_scores": ", ".join(f"{i}-{j} ({p:.1%})" for i,j,p in score_candidates),
        "top_score": f"{score_candidates[0][0]}-{score_candidates[0][1]}",
        "top_score_candidates": top_score_details,
        "score_matrix": matrix.tolist(), "history_n": int(len(history)), "evidence_quality": evidence,
        "model_version": MODEL_VERSION,
        "model_family": (
            "time-decayed team strengths"
            + (" + Elo" if use_elo else "")
            + (" + Dixon-Coles" if dixon_coles_rho else " + independent Poisson")
            + " goals"
        ),
        "calibration_status": MODEL_CALIBRATION_STATUS,
        "training_cutoff": (
            str(pd.to_datetime(history["date"], format="mixed", errors="coerce", utc=True).max())
            if "date" in history and pd.to_datetime(history["date"], format="mixed", errors="coerce", utc=True).notna().any()
            else None
        ),
        "dixon_coles_rho": float(dixon_coles_rho),
        "model_status": ("Evidence: " + evidence_level + "; time-decayed venue-aware team strengths" + (" + Elo" if use_elo else "") + (" + Dixon-Coles" if dixon_coles_rho else " + independent Poisson") + "; parameters provisional; not calibrated"),
    }
    corners, yellows, reds = (_count_markets(stat_history, name)
                               for name in ("corners", "yellow_cards", "red_cards"))
    result["market_availability"] = {
        "1x2": True, "goals": True, "btts": True, "double_chance": True,
        "correct_score": True, "corners": corners is not None,
        "yellow_cards": yellows is not None, "red_cards": reds is not None,
    }
    result.update({
        "corners_distribution": corners,
        "yellow_cards_distribution": yellows,
        "red_cards_distribution": reds,
        "expected_corners": corners["mean"] if corners else None,
        "corners_model_family": corners["family"] if corners else "Insufficient data",
        "corners_over_7_5": _count_survival(corners, 7) if corners else None,
        "corners_over_8_5": _count_survival(corners, 8) if corners else None,
        "corners_over_9_5": _count_survival(corners, 9) if corners else None,
        "corners_over_10_5": _count_survival(corners, 10) if corners else None,
        "corners_over_11_5": _count_survival(corners, 11) if corners else None,
        "corners_under_8_5": 1 - _count_survival(corners, 8) if corners else None,
        "corners_under_9_5": 1 - _count_survival(corners, 9) if corners else None,
        "expected_yellow_cards": yellows["mean"] if yellows else None,
        "cards_model_family": yellows["family"] if yellows else "Insufficient data",
        "yellow_over_1_5": _count_survival(yellows, 1) if yellows else None,
        "yellow_over_2_5": _count_survival(yellows, 2) if yellows else None,
        "yellow_over_3_5": _count_survival(yellows, 3) if yellows else None,
        "yellow_over_4_5": _count_survival(yellows, 4) if yellows else None,
        "yellow_over_5_5": _count_survival(yellows, 5) if yellows else None,
        "yellow_under_3_5": 1 - _count_survival(yellows, 3) if yellows else None,
        "yellow_under_4_5": 1 - _count_survival(yellows, 4) if yellows else None,
        "expected_red_cards": reds["mean"] if reds else None,
        "red_cards_model_family": reds["family"] if reds else "Insufficient data",
        "red_over_0_5": _count_survival(reds, 0) if reds else None,
        "red_over_1_5": _count_survival(reds, 1) if reds else None,
    })
    return result


def walk_forward_backtest(completed: pd.DataFrame, max_test: int = 100, minimum_train: int = 30):
    required = {"date","league_id","fixture_id","home_id","away_id","home_goals","away_goals"}
    if completed.empty or not required.issubset(completed.columns):
        return {"n_test": 0, "message": "Required historical fields are unavailable."}, pd.DataFrame()
    data = completed.copy()
    data["date"] = pd.to_datetime(data["date"], format="mixed", errors="coerce", utc=True)
    data = data.dropna(subset=list(required)).sort_values("date").copy()
    if len(data) <= minimum_train:
        return {"n_test": 0, "message": f"Need more than {minimum_train} completed matches."}, pd.DataFrame()
    records = []
    for row in _tail_complete_kickoff_cohorts(data, max_test).itertuples(index=False):
        row_data = row._asdict()
        train = data[(data.league_id == row.league_id)
                     & prior_fixture_mask(data, row_data)
                     & (data.fixture_id != row.fixture_id)]
        if len(train) < minimum_train:
            continue
        pred = predict_match(row._asdict(), train, None)
        actual = 0 if row.home_goals > row.away_goals else (1 if row.home_goals == row.away_goals else 2)
        probs = np.clip(np.array([pred["home_win"], pred["draw"], pred["away_win"]]), 1e-12, 1.0)
        probs /= probs.sum()
        onehot = np.eye(3)[actual]
        records.append({
            "date": row.date, "league_id": row.league_id,
            "home_team": getattr(row, "home_team", ""), "away_team": getattr(row, "away_team", ""),
            "actual": ["Home","Draw","Away"][actual],
            "predicted": ["Home","Draw","Away"][int(np.argmax(probs))],
            "p_home": probs[0], "p_draw": probs[1], "p_away": probs[2],
            "brier": float(np.mean((probs-onehot)**2)), "log_loss": float(-np.log(probs[actual])),
            "correct": int(np.argmax(probs) == actual),
        })
    predictions = pd.DataFrame(records)
    if predictions.empty:
        return {"n_test": 0, "message": "Insufficient prior same-competition training history for selected test window."}, predictions
    report = {
        "n_test": int(len(predictions)), "brier": float(predictions.brier.mean()),
        "log_loss": float(predictions.log_loss.mean()), "accuracy": float(predictions.correct.mean()),
        "period_start": str(predictions.date.min()), "period_end": str(predictions.date.max()),
        "method": "Chronological expanding-window; competition-specific training; time-decayed rates, Elo and Dixon-Coles",
    }
    return report, predictions




def season_holdout_backtest(completed: pd.DataFrame, holdout_season: str | None = None,
                            minimum_train: int = 30, max_test: int | None = None):
    """Evaluate one fully held-out season using only earlier-season, same-competition history.

    No fixtures from the held-out season enter training, including earlier dates
    within that season. If no season is supplied, the season with the latest
    observed fixture date is selected. Results are descriptive and uncalibrated.
    """
    required = {"date", "season", "league_id", "fixture_id", "home_id", "away_id",
                "home_goals", "away_goals"}
    empty = pd.DataFrame()
    if completed is None or completed.empty or not required.issubset(completed.columns):
        return {"n_test": 0, "message": "Required date, season, competition and result fields are unavailable."}, empty, empty
    data = completed.copy()
    data["date"] = pd.to_datetime(data["date"], format="mixed", errors="coerce", utc=True)
    data["season"] = data["season"].astype("string").str.strip()
    data = data.dropna(subset=list(required)).copy()
    data = data[(data["season"] != "") & (data["season"].str.lower() != "nan")]
    data = data.sort_values("date", kind="stable")
    if data.empty:
        return {"n_test": 0, "message": "No completed fixtures have valid season labels."}, empty, empty

    if holdout_season is None:
        latest_date = data["date"].max()
        holdout_season = str(data.loc[data["date"] == latest_date, "season"].iloc[-1])
    holdout = data[data["season"].astype(str) == str(holdout_season)].copy()
    if holdout.empty:
        return {"n_test": 0, "holdout_season": str(holdout_season),
                "message": "The requested holdout season is not present in the dataset."}, empty, empty

    holdout_start = holdout["date"].min()
    historical = data[(data["date"] < holdout_start)
                      & (data["season"].astype(str) != str(holdout_season))]
    if historical.empty:
        return {"n_test": 0, "holdout_season": str(holdout_season),
                "message": "No earlier-season training history is available."}, empty, empty

    records = []
    targets = _tail_complete_kickoff_cohorts(holdout, max_test)
    for row in targets.itertuples(index=False):
        train = historical[historical["league_id"] == row.league_id]
        if len(train) < minimum_train:
            continue
        forecast = predict_match(row._asdict(), train, None)
        actual = 0 if row.home_goals > row.away_goals else (1 if row.home_goals == row.away_goals else 2)
        probabilities = np.clip(
            np.array([forecast["home_win"], forecast["draw"], forecast["away_win"]]),
            1e-12, 1.0
        )
        probabilities /= probabilities.sum()
        onehot = np.eye(3)[actual]
        records.append({
            "date": row.date, "season": str(holdout_season), "league_id": row.league_id,
            "fixture_id": row.fixture_id,
            "home_team": getattr(row, "home_team", ""),
            "away_team": getattr(row, "away_team", ""),
            "actual": ["Home", "Draw", "Away"][actual],
            "predicted": ["Home", "Draw", "Away"][int(np.argmax(probabilities))],
            "p_home": probabilities[0], "p_draw": probabilities[1], "p_away": probabilities[2],
            "brier": float(np.mean((probabilities - onehot) ** 2)),
            "log_loss": float(-np.log(probabilities[actual])),
            "correct": int(np.argmax(probabilities) == actual),
            "training_n": int(len(train)),
        })
    forecasts = pd.DataFrame(records)
    if forecasts.empty:
        return {"n_test": 0, "holdout_season": str(holdout_season),
                "training_seasons": sorted(historical["season"].astype(str).unique().tolist()),
                "message": f"No holdout fixtures had at least {minimum_train} earlier-season matches in their competition."}, forecasts, empty

    by_competition = forecasts.groupby("league_id", sort=False).agg(
        n_test=("fixture_id", "nunique"), brier=("brier", "mean"),
        log_loss=("log_loss", "mean"), accuracy=("correct", "mean"),
        training_n=("training_n", "max")
    ).reset_index()
    report = {
        "n_test": int(forecasts["fixture_id"].nunique()),
        "holdout_season": str(holdout_season),
        "training_seasons": sorted(historical["season"].astype(str).unique().tolist()),
        "period_start": str(forecasts["date"].min()),
        "period_end": str(forecasts["date"].max()),
        "brier": float(forecasts["brier"].mean()),
        "log_loss": float(forecasts["log_loss"].mean()),
        "accuracy": float(forecasts["correct"].mean()),
        "competition_count": int(forecasts["league_id"].nunique()),
        "method": "Season holdout; training restricted to earlier seasons and same competition; no within-holdout-season training.",
        "calibration_status": MODEL_CALIBRATION_STATUS,
    }
    return report, forecasts, by_competition


def walk_forward_market_backtest(completed: pd.DataFrame, max_test: int = 150,
                                 minimum_train: int = 30):
    """Evaluate goal-total and BTTS probabilities on strictly prior fixtures."""
    required = {"date", "league_id", "fixture_id", "home_id", "away_id",
                "home_goals", "away_goals"}
    if completed is None or completed.empty or not required.issubset(completed.columns):
        return pd.DataFrame(), pd.DataFrame(), "Required historical fields are unavailable."
    data = completed.copy()
    data["date"] = pd.to_datetime(data["date"], format="mixed", errors="coerce", utc=True)
    data = data.dropna(subset=list(required)).sort_values("date", kind="stable")
    if len(data) <= minimum_train:
        return pd.DataFrame(), pd.DataFrame(), f"Need more than {minimum_train} completed matches."

    market_specs = [
        ("Over 1.5 goals", "over_1_5", lambda h, a: int(h + a >= 2)),
        ("Over 2.5 goals", "over_2_5", lambda h, a: int(h + a >= 3)),
        ("Over 3.5 goals", "over_3_5", lambda h, a: int(h + a >= 4)),
        ("BTTS Yes", "btts_yes", lambda h, a: int(h > 0 and a > 0)),
    ]
    records = []
    for row in _tail_complete_kickoff_cohorts(data, max_test).itertuples(index=False):
        row_data = row._asdict()
        train = data[
            (data.league_id == row.league_id)
            & prior_fixture_mask(data, row_data)
            & (data.fixture_id != row.fixture_id)
        ]
        if len(train) < minimum_train:
            continue
        forecast = predict_match(row_data, train, None)
        for market, probability_column, outcome_fn in market_specs:
            probability = float(np.clip(forecast[probability_column], 1e-9, 1 - 1e-9))
            actual = outcome_fn(int(row.home_goals), int(row.away_goals))
            records.append({
                "date": row.date, "fixture_id": row.fixture_id,
                "league_id": row.league_id, "market": market,
                "home_team": getattr(row, "home_team", ""),
                "away_team": getattr(row, "away_team", ""),
                "probability": probability, "actual": actual,
                "brier": float((probability - actual) ** 2),
                "log_loss": float(-np.log(probability if actual else 1 - probability)),
                "correct": int((probability >= 0.5) == bool(actual)),
            })
    forecasts = pd.DataFrame(records)
    if forecasts.empty:
        return pd.DataFrame(), forecasts, "No test fixtures had sufficient prior same-competition history."
    summary = forecasts.groupby("market", sort=False).agg(
        n_test=("fixture_id", "nunique"),
        brier=("brier", "mean"),
        log_loss=("log_loss", "mean"),
        accuracy=("correct", "mean"),
        mean_probability=("probability", "mean"),
        observed_rate=("actual", "mean"),
        period_start=("date", "min"),
        period_end=("date", "max"),
    ).reset_index()
    return summary, forecasts, None


def walk_forward_model_comparison(completed: pd.DataFrame, max_test: int = 150,
                                  minimum_train: int = 30):
    """Evaluate baseline, Elo and Dixon-Coles variants on identical chronological fixtures."""
    required = {"date", "league_id", "fixture_id", "home_id", "away_id", "home_goals", "away_goals"}
    if completed.empty or not required.issubset(completed.columns):
        return pd.DataFrame(), pd.DataFrame(), "Required historical fields are unavailable."
    data = completed.dropna(subset=list(required)).copy()
    data["date"] = pd.to_datetime(data["date"], format="mixed", errors="coerce", utc=True)
    data = data.dropna(subset=["date"]).sort_values("date")
    if len(data) <= minimum_train:
        return pd.DataFrame(), pd.DataFrame(), f"Need more than {minimum_train} completed matches."

    variants = [
        ("Independent Poisson baseline", False, 0.0, 5.0),
        ("Elo + time-decayed strengths", True, 0.0, 5.0),
        ("Elo + time decay + Dixon-Coles", True, -0.05, 5.0),
        ("Elo + stronger team-strength shrinkage", True, -0.05, 10.0),
    ]
    records = []
    for row in _tail_complete_kickoff_cohorts(data, max_test).itertuples(index=False):
        row_data = row._asdict()
        train = data[(data.league_id == row.league_id)
                     & prior_fixture_mask(data, row_data)
                     & (data.fixture_id != row.fixture_id)]
        if len(train) < minimum_train:
            continue
        actual = 0 if row.home_goals > row.away_goals else (1 if row.home_goals == row.away_goals else 2)
        onehot = np.eye(3)[actual]
        for model_name, use_elo, rho, strength_prior in variants:
            pred = predict_match(row._asdict(), train, None,
                                 dixon_coles_rho=rho, use_elo=use_elo, strength_prior=strength_prior)
            probs = np.clip(np.array([pred["home_win"], pred["draw"], pred["away_win"]]), 1e-12, 1.0)
            probs /= probs.sum()
            records.append({
                "model": model_name, "strength_prior": strength_prior,
                "date": row.date, "fixture_id": row.fixture_id,
                "league_id": row.league_id,
                "home_team": getattr(row, "home_team", ""),
                "away_team": getattr(row, "away_team", ""),
                "actual": actual, "actual_label": ["Home", "Draw", "Away"][actual],
                "predicted": int(np.argmax(probs)),
                "p_home": probs[0], "p_draw": probs[1], "p_away": probs[2],
                "brier": float(np.mean((probs - onehot) ** 2)),
                "log_loss": float(-np.log(probs[actual])),
                "correct": int(np.argmax(probs) == actual),
            })
    forecasts = pd.DataFrame(records)
    if forecasts.empty:
        return pd.DataFrame(), forecasts, "No test fixtures had sufficient prior same-competition history."
    summary = forecasts.groupby("model", sort=False).agg(
        n_test=("fixture_id", "nunique"),
        brier=("brier", "mean"),
        log_loss=("log_loss", "mean"),
        accuracy=("correct", "mean"),
    ).reset_index()
    summary["period_start"] = forecasts.groupby("model")["date"].min().values
    summary["period_end"] = forecasts.groupby("model")["date"].max().values
    return summary, forecasts, None


def reliability_table(predictions: pd.DataFrame, n_bins: int = 10) -> pd.DataFrame:
    """One-vs-rest reliability bins for home/draw/away outcomes."""
    if predictions is None or predictions.empty:
        return pd.DataFrame()
    records = []
    labels = [("Home", "p_home", 0), ("Draw", "p_draw", 1), ("Away", "p_away", 2)]
    for label, probability_col, class_id in labels:
        if probability_col not in predictions or "actual" not in predictions:
            continue
        frame = predictions[[probability_col, "actual"]].copy()
        frame[probability_col] = pd.to_numeric(frame[probability_col], errors="coerce")
        frame = frame.dropna()
        if frame.empty:
            continue
        frame["bin"] = pd.cut(frame[probability_col].clip(0, 1),
                              bins=np.linspace(0, 1, n_bins + 1),
                              include_lowest=True, duplicates="drop")
        grouped = frame.groupby("bin", observed=False)
        for interval, group in grouped:
            if group.empty:
                continue
            successes = int((group["actual"].astype(int) == class_id).sum())
            n = int(len(group))
            observed = successes / n
            z = 1.96
            denom = 1.0 + z**2 / n
            centre = (observed + z**2 / (2 * n)) / denom
            half_width = z * math.sqrt(observed * (1 - observed) / n + z**2 / (4 * n**2)) / denom
            records.append({
                "outcome": label, "bin": str(interval), "n": n,
                "mean_predicted": float(group[probability_col].mean()),
                "observed_rate": observed,
                "ci_low": max(0.0, centre - half_width),
                "ci_high": min(1.0, centre + half_width),
            })
    return pd.DataFrame(records)


def fit_binary_calibrator(y_true, probabilities, method: str = "platt") -> dict:
    """Fit a binary Platt or isotonic calibrator; use calibration data only."""
    y = np.asarray(y_true, dtype=float)
    p = np.clip(np.asarray(probabilities, dtype=float), 1e-6, 1 - 1e-6)
    valid = np.isfinite(y) & np.isfinite(p)
    y, p = y[valid], p[valid]
    if len(y) < 20 or len(np.unique(y)) < 2:
        raise ValueError("At least 20 calibration observations with both classes are required.")
    if method == "platt":
        x = np.log(p / (1 - p))
        a, b = 1.0, 0.0
        for _ in range(500):
            z = np.clip(a * x + b, -30, 30)
            q = 1 / (1 + np.exp(-z))
            w = np.maximum(q * (1 - q), 1e-8)
            grad = np.array([np.sum((q - y) * x), np.sum(q - y)])
            hess = np.array([[np.sum(w * x * x), np.sum(w * x)],
                             [np.sum(w * x), np.sum(w)]]) + np.eye(2) * 1e-6
            step = np.linalg.solve(hess, grad)
            a -= float(step[0])
            b -= float(step[1])
            if np.linalg.norm(step) < 1e-7:
                break
        return {"method": "platt", "a": float(a), "b": float(b)}
    if method == "isotonic":
        order = np.argsort(p)
        x, target = p[order], y[order]
        unique_x, inverse = np.unique(x, return_inverse=True)
        sums = np.bincount(inverse, weights=target)
        counts = np.bincount(inverse).astype(float)
        blocks = [[i, i, sums[i], counts[i]] for i in range(len(unique_x))]
        i = 0
        while i < len(blocks) - 1:
            if blocks[i][2] / blocks[i][3] > blocks[i + 1][2] / blocks[i + 1][3]:
                blocks[i][1] = blocks[i + 1][1]
                blocks[i][2] += blocks[i + 1][2]
                blocks[i][3] += blocks[i + 1][3]
                del blocks[i + 1]
                i = max(i - 1, 0)
            else:
                i += 1
        fitted = np.empty(len(unique_x), dtype=float)
        for start, end, total, count in blocks:
            fitted[start:end + 1] = total / count
        return {"method": "isotonic", "x": unique_x.tolist(), "y": fitted.tolist()}
    raise ValueError("method must be 'platt' or 'isotonic'.")


def apply_binary_calibrator(probabilities, calibrator: dict):
    p = np.clip(np.asarray(probabilities, dtype=float), 1e-6, 1 - 1e-6)
    if calibrator["method"] == "platt":
        x = np.log(p / (1 - p))
        z = np.clip(calibrator["a"] * x + calibrator["b"], -30, 30)
        return 1 / (1 + np.exp(-z))
    return np.interp(p, np.asarray(calibrator["x"]), np.asarray(calibrator["y"]),
                     left=calibrator["y"][0], right=calibrator["y"][-1])


def calibrate_multiclass_holdout(predictions: pd.DataFrame, method: str = "platt",
                                 calibration_fraction: float = 0.7):
    """Fit on earlier kickoff timestamps and evaluate on strictly later timestamps.

    Rows sharing a timestamp are kept together so simultaneous fixtures cannot
    leak across the calibration/holdout boundary.
    """
    if predictions is None or predictions.empty:
        raise ValueError("No walk-forward predictions are available.")
    if not 0 < calibration_fraction < 1:
        raise ValueError("calibration_fraction must be between 0 and 1.")

    required = {"date", "actual", "p_home", "p_draw", "p_away"}
    missing = required.difference(predictions.columns)
    if missing:
        raise ValueError(f"Missing calibration fields: {', '.join(sorted(missing))}.")

    data = predictions.copy()
    data["date"] = pd.to_datetime(data["date"], format="mixed", errors="coerce", utc=True)
    for column in ("actual", "p_home", "p_draw", "p_away"):
        data[column] = pd.to_numeric(data[column], errors="coerce")
    data = data.dropna(subset=list(required)).copy()
    data = data[data["actual"].isin([0, 1, 2])]
    probability_columns = ["p_home", "p_draw", "p_away"]
    probability_values = data[probability_columns].to_numpy(dtype=float)
    valid_probabilities = (
        np.isfinite(probability_values).all(axis=1)
        & (probability_values >= 0).all(axis=1)
        & (probability_values <= 1).all(axis=1)
        & (probability_values.sum(axis=1) > 0)
    )
    data = data.loc[valid_probabilities].copy()
    if data.empty:
        raise ValueError("No rows contain valid dates, outcomes and probabilities.")

    data = data.sort_values("date", kind="stable").reset_index(drop=True)
    # Split only between distinct timestamps. This prevents simultaneous
    # fixtures (including date-only source records) entering both partitions.
    group_sizes = data.groupby("date", sort=True).size()
    cumulative = group_sizes.cumsum().to_numpy()
    target_split = int(round(len(data) * calibration_fraction))
    candidates = cumulative[(cumulative >= 20) & ((len(data) - cumulative) >= 10)]
    if len(candidates) == 0:
        raise ValueError(
            "Need at least 20 calibration rows and 10 later holdout rows, "
            "with a timestamp boundary between the two periods."
        )
    split = int(candidates[np.argmin(np.abs(candidates - target_split))])
    calibration, holdout = data.iloc[:split], data.iloc[split:].copy()
    if not calibration["date"].max() < holdout["date"].min():
        raise ValueError("Calibration and holdout timestamps must not overlap.")

    raw_calibration = calibration[probability_columns].to_numpy(dtype=float)
    raw_calibration = np.clip(raw_calibration, 0.0, None)
    raw_calibration /= raw_calibration.sum(axis=1, keepdims=True)
    calibrators = []
    for class_id in range(3):
        y = (calibration["actual"].astype(int).to_numpy() == class_id).astype(int)
        calibrators.append(fit_binary_calibrator(y, raw_calibration[:, class_id], method))

    raw = holdout[probability_columns].to_numpy(dtype=float)
    raw = np.clip(raw, 0.0, None)
    raw /= raw.sum(axis=1, keepdims=True)
    calibrated = np.column_stack([
        apply_binary_calibrator(raw[:, i], calibrators[i]) for i in range(3)
    ])
    calibrated = np.clip(calibrated, 1e-9, None)
    calibrated /= calibrated.sum(axis=1, keepdims=True)
    actual = holdout["actual"].astype(int).to_numpy()
    onehot = np.eye(3)[actual]
    holdout["raw_brier"] = np.mean((raw - onehot) ** 2, axis=1)
    holdout["calibrated_brier"] = np.mean((calibrated - onehot) ** 2, axis=1)
    holdout["raw_log_loss"] = -np.log(np.clip(raw[np.arange(len(actual)), actual], 1e-12, 1))
    holdout["calibrated_log_loss"] = -np.log(np.clip(calibrated[np.arange(len(actual)), actual], 1e-12, 1))
    for i, column in enumerate(probability_columns):
        holdout[f"cal_{column}"] = calibrated[:, i]
    report = {
        "method": method, "calibration_n": len(calibration), "holdout_n": len(holdout),
        "calibration_end": str(calibration["date"].max()),
        "holdout_start": str(holdout["date"].min()),
        "raw_brier": float(holdout["raw_brier"].mean()),
        "calibrated_brier": float(holdout["calibrated_brier"].mean()),
        "raw_log_loss": float(holdout["raw_log_loss"].mean()),
        "calibrated_log_loss": float(holdout["calibrated_log_loss"].mean()),
    }
    return report, holdout, calibrators


def paired_model_comparison(forecasts: pd.DataFrame) -> pd.DataFrame:
    """Compare model variants on the exact intersection of evaluated fixtures."""
    required = {"model", "fixture_id", "brier", "log_loss", "correct"}
    if forecasts is None or forecasts.empty or not required.issubset(forecasts.columns):
        return pd.DataFrame()
    data = forecasts[list(required)].copy()
    data["model"] = data["model"].astype(str)
    data = data.dropna(subset=["model", "fixture_id", "brier", "log_loss", "correct"])
    if data.empty:
        return pd.DataFrame()
    if data.duplicated(["model", "fixture_id"]).any():
        raise ValueError("Each model must have at most one forecast per fixture.")
    models = sorted(data["model"].unique())
    if len(models) < 2:
        return pd.DataFrame()
    fixture_sets = [
        set(data.loc[data["model"] == model, "fixture_id"].tolist())
        for model in models
    ]
    common_fixtures = set.intersection(*fixture_sets) if fixture_sets else set()
    if not common_fixtures:
        return pd.DataFrame()
    paired = data[data["fixture_id"].isin(common_fixtures)]
    wide = paired.pivot(
        index="fixture_id",
        columns="model",
        values=["brier", "log_loss", "correct"],
    )
    records = []
    for i, model_a in enumerate(models):
        for model_b in models[i + 1:]:
            delta_brier = wide["brier"][model_a] - wide["brier"][model_b]
            delta_log_loss = wide["log_loss"][model_a] - wide["log_loss"][model_b]
            delta_accuracy = wide["correct"][model_a] - wide["correct"][model_b]
            records.append({
                "model_a": model_a,
                "model_b": model_b,
                "n_paired": int(len(common_fixtures)),
                "mean_delta_brier_a_minus_b": float(delta_brier.mean()),
                "mean_delta_log_loss_a_minus_b": float(delta_log_loss.mean()),
                "mean_delta_accuracy_a_minus_b": float(delta_accuracy.mean()),
                "fixtures_a_lower_brier": int((delta_brier < 0).sum()),
                "fixtures_b_lower_brier": int((delta_brier > 0).sum()),
                "fixtures_equal_brier": int((delta_brier == 0).sum()),
                "comparison_scope": "identical fixture intersection; descriptive paired comparison",
            })
    return pd.DataFrame(records)
