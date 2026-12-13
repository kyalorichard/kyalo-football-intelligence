"""Team-strength estimates using chronological Elo and shrunk goal rates.

Outputs are descriptive ratings as of the latest included completed fixture.
The uncertainty intervals are normal approximations to Gamma-Poisson
posterior means; they are diagnostics, not calibrated forecast intervals.
"""
from __future__ import annotations

import math
import numpy as np
import pandas as pd

from .competition import completed_matches


def _recency_weights(dates: pd.Series, as_of, half_life_days: float) -> np.ndarray:
    parsed = pd.to_datetime(dates, errors="coerce", utc=True)
    cutoff = pd.to_datetime(as_of, errors="coerce", utc=True)
    if pd.isna(cutoff) or half_life_days <= 0:
        return np.ones(len(parsed), dtype=float)
    age = (cutoff - parsed).dt.total_seconds().to_numpy() / 86400.0
    age = np.where(np.isfinite(age), np.maximum(age, 0.0), 0.0)
    return np.power(0.5, age / float(half_life_days))


def _elo_ratings(matches: pd.DataFrame, k_factor: float, home_advantage: float,
                 initial_rating: float) -> dict[str, float]:
    ratings: dict[str, float] = {}
    for row in matches.sort_values("date", kind="stable").itertuples(index=False):
        home, away = str(row.home_team), str(row.away_team)
        rh = ratings.get(home, float(initial_rating))
        ra = ratings.get(away, float(initial_rating))
        expected = 1.0 / (1.0 + 10.0 ** (-(rh + home_advantage - ra) / 400.0))
        actual = 1.0 if row.home_goals > row.away_goals else (
            0.5 if row.home_goals == row.away_goals else 0.0
        )
        delta = float(k_factor) * (actual - expected)
        ratings[home] = rh + delta
        ratings[away] = ra - delta
    return ratings


def build_team_strength_table(
    fixtures: pd.DataFrame,
    half_life_days: float = 365.0,
    prior_matches: float = 5.0,
    elo_k_factor: float = 20.0,
    home_advantage: float = 60.0,
    initial_elo: float = 1500.0,
) -> pd.DataFrame:
    """Return Elo and Bayesian-shrunk attack/defence estimates by team."""
    matches = completed_matches(fixtures)
    columns = [
        "Team", "Matches", "Elo rating", "Attack strength", "Attack 95% low",
        "Attack 95% high", "Defence strength", "Defence 95% low",
        "Defence 95% high", "Strength index", "Effective weighted matches",
        "Latest match", "Sample status",
    ]
    if matches.empty:
        return pd.DataFrame(columns=columns)

    matches = matches.copy()
    matches["home_goals"] = pd.to_numeric(matches["home_goals"], errors="coerce")
    matches["away_goals"] = pd.to_numeric(matches["away_goals"], errors="coerce")
    as_of = matches["date"].max()
    weights = _recency_weights(matches["date"], as_of, half_life_days)
    matches["recency_weight"] = weights

    # League priors are estimated from the selected competition/season only.
    home_prior = float(np.average(matches["home_goals"], weights=weights))
    away_prior = float(np.average(matches["away_goals"], weights=weights))
    league_goal_prior = max(0.05, (home_prior + away_prior) / 2.0)
    prior_n = max(0.0, float(prior_matches))

    observations: dict[str, list[tuple[float, float, float]]] = {}
    for row in matches.itertuples(index=False):
        w = float(row.recency_weight)
        observations.setdefault(str(row.home_team), []).append(
            (float(row.home_goals), float(row.away_goals), w)
        )
        observations.setdefault(str(row.away_team), []).append(
            (float(row.away_goals), float(row.home_goals), w)
        )

    elo = _elo_ratings(matches, elo_k_factor, home_advantage, initial_elo)
    records = []
    for team, values in observations.items():
        scored = np.array([v[0] for v in values], dtype=float)
        conceded = np.array([v[1] for v in values], dtype=float)
        w = np.array([v[2] for v in values], dtype=float)
        weight_sum = float(w.sum())
        effective_n = float(weight_sum ** 2 / np.square(w).sum()) if np.square(w).sum() else 0.0

        # Gamma-Poisson posterior mean with a league-average prior.
        attack_rate = (float(np.sum(w * scored)) + prior_n * league_goal_prior) / (weight_sum + prior_n)
        defence_rate = (float(np.sum(w * conceded)) + prior_n * league_goal_prior) / (weight_sum + prior_n)
        posterior_n = max(weight_sum + prior_n, 1e-9)
        attack_se = math.sqrt(max(attack_rate, 1e-9) / posterior_n)
        defence_se = math.sqrt(max(defence_rate, 1e-9) / posterior_n)
        attack_index = 100.0 * attack_rate / league_goal_prior
        defence_index = 100.0 * league_goal_prior / defence_rate if defence_rate > 0 else None
        attack_low = max(0.0, attack_rate - 1.96 * attack_se)
        attack_high = attack_rate + 1.96 * attack_se
        defence_low = max(0.0, defence_rate - 1.96 * defence_se)
        defence_high = defence_rate + 1.96 * defence_se
        # Geometric mean prevents a very high attack rating from fully hiding
        # a weak defensive rating. 100 is approximately competition average.
        strength_index = math.sqrt(max(attack_index, 0.0) * max(defence_index or 0.0, 0.0))
        records.append({
            "Team": team, "Matches": len(values), "Elo rating": float(elo.get(team, initial_elo)),
            "Attack strength": attack_index,
            "Attack 95% low": 100.0 * attack_low / league_goal_prior,
            "Attack 95% high": 100.0 * attack_high / league_goal_prior,
            "Defence strength": defence_index,
            "Defence 95% low": 100.0 * league_goal_prior / defence_high if defence_high > 0 else None,
            "Defence 95% high": 100.0 * league_goal_prior / defence_low if defence_low > 0 else None,
            "Strength index": strength_index,
            "Effective weighted matches": effective_n,
            "Latest match": max(pd.to_datetime(matches.loc[
                (matches["home_team"].astype(str) == team) | (matches["away_team"].astype(str) == team),
                "date"], utc=True)),
            "Sample status": "Established" if len(values) >= 10 else "Developing sample" if len(values) >= 5 else "Limited sample",
        })
    return pd.DataFrame(records, columns=columns).sort_values(
        ["Strength index", "Elo rating"], ascending=[False, False], kind="stable"
    ).reset_index(drop=True)
