"""Leakage-safe, market-specific chronological evaluation for KFI forecasts.

This module evaluates the existing research forecast engine. It does not fit
calibrators, activate models, or change the production prediction path.
"""
from __future__ import annotations

import math
import numpy as np
import pandas as pd

from .models import predict_match, prior_fixture_mask, _tail_complete_kickoff_cohorts


REQUIRED_FIELDS = {
    "date", "league_id", "fixture_id", "home_id", "away_id",
    "home_goals", "away_goals",
}


def _binary_record(base, market, probability, actual):
    p = float(np.clip(probability, 1e-9, 1.0 - 1e-9))
    y = int(actual)
    return {
        **base, "market": market, "market_type": "binary",
        "probability": p, "actual": y,
        "brier": (p - y) ** 2,
        "log_loss": -math.log(p if y else 1.0 - p),
        "correct": int((p >= 0.5) == bool(y)),
    }


def _multiclass_record(base, market, probabilities, actual, labels):
    probs = np.asarray(probabilities, dtype=float)
    probs = np.clip(probs, 1e-12, 1.0)
    probs /= probs.sum()
    y = int(actual)
    one_hot = np.eye(len(probs))[y]
    return {
        **base, "market": market, "market_type": "multiclass",
        "probability": float(probs[y]), "actual": y,
        "predicted": int(np.argmax(probs)),
        "confidence": float(np.max(probs)),
        "predicted_correct": int(np.argmax(probs) == y),
        "actual_label": labels[y], "predicted_label": labels[int(np.argmax(probs))],
        "brier": float(np.sum((probs - one_hot) ** 2)),
        "log_loss": float(-math.log(probs[y])),
        "correct": int(np.argmax(probs) == y),
    }


def _reliability_error(frame: pd.DataFrame, bins: int = 10) -> float | None:
    if frame.empty or "market_type" not in frame:
        return None
    market_type = frame.market_type.iloc[0]
    if market_type == "binary":
        confidence = frame["probability"].astype(float)
        observed = frame["actual"].astype(float)
    else:
        confidence = frame["confidence"].astype(float)
        observed = frame["predicted_correct"].astype(float)
    grouped = pd.cut(
        confidence.clip(0, 1), bins=np.linspace(0, 1, bins + 1),
        include_lowest=True, duplicates="drop",
    )
    total = len(frame)
    ece = 0.0
    for _, rows in frame.groupby(grouped, observed=True):
        if rows.empty:
            continue
        ece += len(rows) / total * abs(
            float(confidence.loc[rows.index].mean()) - float(observed.loc[rows.index].mean())
        )
    return float(ece)


def _wilson_interval(successes: int, n: int, z: float = 1.96):
    if n <= 0:
        return None, None
    rate = successes / n
    denom = 1 + z * z / n
    centre = (rate + z * z / (2 * n)) / denom
    half = z * math.sqrt(rate * (1 - rate) / n + z * z / (4 * n * n)) / denom
    return max(0.0, centre - half), min(1.0, centre + half)


COUNT_MARKETS = {
    "Total corners": ("home_corners", "away_corners", "corners_distribution"),
    "Total yellow cards": ("home_yellow_cards", "away_yellow_cards", "yellow_cards_distribution"),
    "Total red cards": ("home_red_cards", "away_red_cards", "red_cards_distribution"),
}

def _historical_stat_context(train: pd.DataFrame) -> pd.DataFrame | None:
    """Build fixture totals from complete, strictly prior event-stat observations."""
    if "fixture_id" not in train:
        return None
    context = pd.DataFrame({"fixture_id": train["fixture_id"]})
    included = False
    for _, (home_key, away_key, output_key) in COUNT_MARKETS.items():
        if home_key not in train.columns or away_key not in train.columns:
            continue
        home = pd.to_numeric(train[home_key], errors="coerce")
        away = pd.to_numeric(train[away_key], errors="coerce")
        complete = home.notna() & away.notna()
        # _count_markets expects one total-stat column per fixture.
        # Keep this schema aligned with predict_match(stat_history=...).
        stat_name = home_key.removeprefix("home_")
        context[stat_name] = (home + away).where(complete)
        included = included or bool(complete.any())
    return context if included else None

def _count_log_loss(actual: int, distribution: dict) -> float:
    mean = max(float(distribution.get("mean") or 0.0), 1e-9)
    if distribution.get("family") == "Negative Binomial":
        shape = max(float(distribution.get("shape") or 0.0), 1e-9)
        log_probability = (
            math.lgamma(actual + shape) - math.lgamma(shape)
            - math.lgamma(actual + 1)
            + shape * math.log(shape / (shape + mean))
            + actual * math.log(mean / (shape + mean))
        )
    else:
        log_probability = actual * math.log(mean) - mean - math.lgamma(actual + 1)
    return float(-log_probability)

def _count_record(base, market: str, actual: int, distribution: dict):
    predicted = max(0.0, float(distribution["mean"]))
    return {
        **base, "market": market, "market_type": "count",
        "actual": int(actual), "predicted_mean": predicted,
        "distribution_family": distribution.get("family", "Poisson"),
        "distribution_shape": distribution.get("shape"),
        "absolute_error": abs(predicted - actual),
        "squared_error": (predicted - actual) ** 2,
        "log_loss": _count_log_loss(int(actual), distribution),
    }

def walk_forward_specialist_market_backtest(
    completed: pd.DataFrame,
    max_test: int = 150,
    minimum_train: int = 30,
    minimum_evaluation_n: int = 100,
    reliability_bins: int = 10,
):
    """Evaluate core markets and available corners/card count markets.

    Every forecast uses only earlier same-competition fixtures, including its
    event-statistics context. Equal kickoff timestamps remain indivisible.
    Evidence gates are not calibration or production approval.
    """
    empty = pd.DataFrame()
    if completed is None or completed.empty or not REQUIRED_FIELDS.issubset(completed.columns):
        return empty, empty, "Required historical fields are unavailable."
    if minimum_train < 1 or minimum_evaluation_n < 1 or reliability_bins < 2:
        return empty, empty, "Sample gates and reliability_bins must be positive."

    data = completed.copy()
    data["date"] = pd.to_datetime(data["date"], format="mixed", errors="coerce", utc=True)
    data = data.dropna(subset=list(REQUIRED_FIELDS)).sort_values("date", kind="stable")
    if len(data) <= minimum_train:
        return empty, empty, f"Need more than {minimum_train} completed matches."

    records = []
    score_grid_coverage = {}
    targets = _tail_complete_kickoff_cohorts(data, max_test)
    for row in targets.itertuples(index=False):
        target = row._asdict()
        train = data[
            (data.league_id == row.league_id)
            & prior_fixture_mask(data, target)
            & (data.fixture_id != row.fixture_id)
        ]
        if len(train) < minimum_train:
            continue
        stat_context = _historical_stat_context(train)
        forecast = predict_match(target, train, stat_context)
        hg, ag = int(row.home_goals), int(row.away_goals)
        base = {
            "date": row.date, "fixture_id": row.fixture_id,
            "league_id": row.league_id, "training_n": int(len(train)),
            "training_cutoff": str(train.date.max()),
            "home_team": getattr(row, "home_team", ""),
            "away_team": getattr(row, "away_team", ""),
        }

        outcome = 0 if hg > ag else (1 if hg == ag else 2)
        p_1x2 = [forecast["home_win"], forecast["draw"], forecast["away_win"]]
        records.append(_multiclass_record(
            base, "1X2", p_1x2, outcome, ["Home", "Draw", "Away"]
        ))

        for market, column, actual in (
            ("Over 1.5 goals", "over_1_5", hg + ag >= 2),
            ("Over 2.5 goals", "over_2_5", hg + ag >= 3),
            ("Over 3.5 goals", "over_3_5", hg + ag >= 4),
            ("BTTS Yes", "btts_yes", hg > 0 and ag > 0),
            ("Double Chance 1X", "home_or_draw", outcome in (0, 1)),
            ("Double Chance X2", "away_or_draw", outcome in (1, 2)),
            ("Double Chance 12", "home_or_away", outcome in (0, 2)),
        ):
            records.append(_binary_record(base, market, forecast[column], actual))

        matrix = np.asarray(forecast["score_matrix"], dtype=float)
        coverage = score_grid_coverage.setdefault(row.league_id, {"target_n": 0, "scored_n": 0})
        coverage["target_n"] += 1
        if matrix.ndim == 2 and hg < matrix.shape[0] and ag < matrix.shape[1]:
            coverage["scored_n"] += 1
            score_probs = matrix.reshape(-1)
            actual_score = hg * matrix.shape[1] + ag
            score_labels = [
                f"{h}-{a}" for h in range(matrix.shape[0])
                for a in range(matrix.shape[1])
            ]
            records.append(_multiclass_record(
                base, "Correct Score", score_probs, actual_score, score_labels
            ))

        for market, (home_key, away_key, prediction_key) in COUNT_MARKETS.items():
            actual_home = pd.to_numeric(pd.Series([target.get(home_key)]), errors="coerce").iloc[0]
            actual_away = pd.to_numeric(pd.Series([target.get(away_key)]), errors="coerce").iloc[0]
            distribution = forecast.get(prediction_key)
            if pd.notna(actual_home) and pd.notna(actual_away) and isinstance(distribution, dict):
                records.append(_count_record(
                    base, market, int(actual_home + actual_away), distribution
                ))

    forecasts = pd.DataFrame(records)
    if forecasts.empty:
        return empty, forecasts, "No test fixtures had sufficient prior same-competition history."

    summaries = []
    group_columns = ["market", "market_type", "league_id"]
    for (market, market_type, league_id), group in forecasts.groupby(group_columns, sort=False):
        n = int(group.fixture_id.nunique())
        common = {
            "market": market, "market_type": market_type, "league_id": league_id,
            "n_test": n, "period_start": str(group.date.min()),
            "period_end": str(group.date.max()),
            "minimum_evaluation_n": int(minimum_evaluation_n),
            "evidence_gate": "pass" if n >= minimum_evaluation_n else "insufficient_sample",
            "training_n_min": int(group.training_n.min()),
            "training_n_max": int(group.training_n.max()),
        }
        if market_type == "count":
            summaries.append({
                **common,
                "mae": float(group.absolute_error.mean()),
                "rmse": float(np.sqrt(group.squared_error.mean())),
                "log_loss": float(group.log_loss.mean()),
                "forecast_distribution": sorted(group.distribution_family.dropna().unique().tolist()),
                "calibration_status": "count_distribution_evaluation_only",
            })
            continue
        correct = int(group.drop_duplicates("fixture_id").correct.sum())
        ci_low, ci_high = _wilson_interval(correct, n)
        summaries.append({
            **common, "brier": float(group.brier.mean()),
            "log_loss": float(group.log_loss.mean()),
            "accuracy": float(group.correct.mean()),
            "mean_probability": float(group.probability.mean()),
            "observed_rate": float(group.actual.mean()) if market_type == "binary" else None,
            "calibration_error_ece": _reliability_error(group, reliability_bins),
            "accuracy_ci_low": ci_low, "accuracy_ci_high": ci_high,
            "calibration_status": "not_calibrated_evaluation_only",
        })
    for league_id, counts in score_grid_coverage.items():
        matching = next((
            item for item in summaries
            if item["market"] == "Correct Score" and item["league_id"] == league_id
        ), None)
        if matching is not None:
            matching["score_grid_target_n"] = counts["target_n"]
            matching["score_grid_scored_n"] = counts["scored_n"]
            matching["score_grid_coverage_rate"] = (
                counts["scored_n"] / counts["target_n"] if counts["target_n"] else None
            )
    summary = pd.DataFrame(summaries)
    return summary, forecasts, None
