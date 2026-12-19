"""Automated, leakage-aware fixture prediction generation for KFI."""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import math

import pandas as pd

from .models import MODEL_VERSION, predict_match, prior_fixture_mask
from .feature_store import build_fixture_feature_snapshot
from .storage import (
    load_fixtures, load_stats, load_prediction_records,
    save_prediction_records, reconcile_prediction_records, load_active_serving_artifacts,
)

COMPLETED_STATUSES = {"FT", "AET", "PEN"}
UPCOMING_STATUSES = {"NS", "TBD", "SCHEDULED", "TIMED"}


def _valid_id(value):
    try:
        return pd.notna(value) and int(value) > 0
    except (TypeError, ValueError, OverflowError):
        return False


def _validate_forecast_probabilities(forecast: dict) -> None:
    """Reject malformed model output before it can enter the immutable ledger."""
    required = ("home_win", "draw", "away_win")
    try:
        outcomes = [float(forecast[key]) for key in required]
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError("Forecast is missing valid 1X2 probabilities.") from exc
    if any(not math.isfinite(value) or value < 0 or value > 1 for value in outcomes):
        raise ValueError("1X2 probabilities must be finite values between zero and one.")
    if not math.isclose(sum(outcomes), 1.0, rel_tol=0.0, abs_tol=1e-6):
        raise ValueError("1X2 probabilities must sum to one.")

    probability_keys = (
        "over_0_5", "under_0_5", "over_1_5", "under_1_5",
        "over_2_5", "under_2_5", "over_3_5", "under_3_5",
        "over_4_5", "under_4_5", "over_5_5", "under_5_5",
        "btts_yes", "btts_no", "home_or_draw", "away_or_draw",
        "home_or_away", "corners_over_7_5", "corners_over_8_5",
        "corners_over_9_5", "corners_over_10_5", "corners_over_11_5",
        "corners_under_8_5", "corners_under_9_5", "yellow_over_1_5",
        "yellow_over_2_5", "yellow_over_3_5", "yellow_over_4_5",
        "yellow_over_5_5", "yellow_under_3_5", "yellow_under_4_5",
        "red_over_0_5", "red_over_1_5",
    )
    for key in probability_keys:
        value = forecast.get(key)
        if value is None:
            continue
        try:
            probability = float(value)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"{key} is not a numeric probability.") from exc
        if not math.isfinite(probability) or not 0 <= probability <= 1:
            raise ValueError(f"{key} must be a finite probability between zero and one.")

    for over_key, under_key in (
        ("over_0_5", "under_0_5"), ("over_1_5", "under_1_5"),
        ("over_2_5", "under_2_5"), ("over_3_5", "under_3_5"),
        ("over_4_5", "under_4_5"), ("over_5_5", "under_5_5"),
        ("btts_yes", "btts_no"),
    ):
        over, under = forecast.get(over_key), forecast.get(under_key)
        if over is not None and under is not None and not math.isclose(
            float(over) + float(under), 1.0, rel_tol=0.0, abs_tol=1e-6
        ):
            raise ValueError(f"{over_key} and {under_key} must be complementary.")

    matrix = forecast.get("score_matrix")
    if matrix is None:
        raise ValueError("Forecast score matrix is missing.")
    try:
        import numpy as np
        values = np.asarray(matrix, dtype=float)
    except (TypeError, ValueError) as exc:
        raise ValueError("Forecast score matrix is invalid.") from exc
    if (values.ndim != 2 or values.size == 0 or not np.isfinite(values).all()
            or (values < 0).any()
            or not math.isclose(float(values.sum()), 1.0, rel_tol=0.0, abs_tol=1e-6)):
        raise ValueError("Forecast score matrix must be finite, non-negative and sum to one.")


def _prediction_feature_evidence(fixture: dict, history: pd.DataFrame) -> dict:
    """Attach reproducible, point-in-time strength features without changing serving."""
    try:
        snapshot = build_fixture_feature_snapshot(fixture, history)
        return {
            "status": "available",
            "feature_set": snapshot["feature_set"],
            "feature_set_version": snapshot["feature_set_version"],
            "snapshot_hash": snapshot["snapshot_hash"],
            "as_of": snapshot["as_of"],
            "kickoff_at": snapshot["kickoff_at"],
            "source_refs": snapshot["source_refs"],
            "values": snapshot["feature_values"],
        }
    except (KeyError, TypeError, ValueError, OverflowError) as exc:
        # Feature evidence is additive; it must not interrupt the validated
        # production forecast path while incomplete legacy fixtures are repaired.
        return {"status": "unavailable", "reason": type(exc).__name__}


def _shadow_model_outputs(feature_evidence: dict, serving_artifacts: dict | None) -> dict:
    """Run governed ONNX artifacts in shadow mode without changing live forecasts."""
    result = {
        "mode": "shadow",
        "traffic_routed": False,
        "status": "no_eligible_serving_pointer",
        "markets": {},
    }
    if not serving_artifacts:
        return result
    if not isinstance(feature_evidence, dict) or feature_evidence.get("status") != "available":
        result["status"] = "skipped_feature_snapshot_unavailable"
        return result

    from .onnx_serving import run_onnx_1x2, run_onnx_binary

    features = feature_evidence.get("values") or {}
    for market, artifact in serving_artifacts.items():
        if market not in {"1x2", "totals", "btts"} or not isinstance(artifact, dict):
            continue
        identity = {
            "model_name": artifact.get("model_name"),
            "model_version": artifact.get("model_version"),
            "artifact_id": str(artifact.get("artifact_id")) if artifact.get("artifact_id") else None,
            "artifact_sha256": artifact.get("artifact_sha256"),
            "registry_state": artifact.get("registry_state"),
            "traffic_enabled": bool(artifact.get("traffic_enabled", False)),
        }
        try:
            payload = bytes(artifact.get("artifact_bytes") or b"")
            expected_hash = str(artifact.get("artifact_sha256") or "")
            input_schema = artifact.get("input_schema") or {}
            output_schema = artifact.get("output_schema") or {}
            if market == "1x2":
                prediction = run_onnx_1x2(
                    payload, expected_hash, features, input_schema, output_schema
                )
            else:
                prediction = run_onnx_binary(
                    market, payload, expected_hash, features, input_schema, output_schema
                )
            result["markets"][market] = {
                **identity, "status": "success", "prediction": prediction,
            }
        except Exception as exc:
            result["markets"][market] = {
                **identity, "status": "unavailable",
                "reason": type(exc).__name__,
            }
    result["status"] = (
        "shadow_inference_completed"
        if any(item.get("status") == "success" for item in result["markets"].values())
        else "shadow_inference_unavailable"
    )
    return result



def _apply_approved_model_outputs(forecast: dict, shadow_result: dict) -> dict:
    """Route only explicitly traffic-enabled production pointers; otherwise retain baseline."""
    routed = []
    markets = shadow_result.get("markets") if isinstance(shadow_result, dict) else {}
    for market, item in (markets or {}).items():
        if (item.get("status") != "success"
                or item.get("registry_state") != "production"
                or item.get("traffic_enabled") is not True):
            item["traffic_routed"] = False
            continue
        prediction = item.get("prediction") or {}
        if market == "1x2":
            forecast["home_win"] = float(prediction["home_win"])
            forecast["draw"] = float(prediction["draw"])
            forecast["away_win"] = float(prediction["away_win"])
        elif market == "totals":
            forecast["over_2_5"] = float(prediction["over_2_5"])
            forecast["under_2_5"] = float(prediction["under_2_5"])
        elif market == "btts":
            forecast["btts_yes"] = float(prediction["yes"])
            forecast["btts_no"] = float(prediction["no"])
        else:
            item["traffic_routed"] = False
            continue
        item["traffic_routed"] = True
        routed.append(f"{market}:{item.get('model_name')}:{item.get('model_version')}")

    shadow_result["traffic_routed"] = bool(routed)
    shadow_result["mode"] = "production_traffic" if routed else "shadow"
    if routed:
        shadow_result["status"] = "production_inference_applied"
        forecast["model_family"] = "hybrid_baseline_onnx"
        forecast["model_version"] = "kfi-serving-" + hashlib.sha256(
            "|".join(sorted(routed)).encode("utf-8")
        ).hexdigest()[:16]
        forecast["calibration_status"] = "market_specific_governed"
    return shadow_result



def _prediction_record(fixture: dict, history: pd.DataFrame,
                       stats: pd.DataFrame, generated_at: str,
                       serving_artifacts: dict | None = None) -> dict:
    forecast = predict_match(fixture, history, stats)
    _validate_forecast_probabilities(forecast)
    evidence_quality = forecast.get("evidence_quality", {})
    evidence_quality = dict(evidence_quality) if isinstance(evidence_quality, dict) else {}
    feature_evidence = _prediction_feature_evidence(fixture, history)
    evidence_quality["feature_snapshot"] = feature_evidence
    shadow_result = _shadow_model_outputs(feature_evidence, serving_artifacts)
    shadow_result = _apply_approved_model_outputs(forecast, shadow_result)
    _validate_forecast_probabilities(forecast)
    evidence_quality["shadow_model_inference"] = shadow_result
    fixture_id = str(fixture["fixture_id"])
    model_version = str(forecast.get("model_version") or MODEL_VERSION)
    prediction_id = hashlib.sha256(
        f"{fixture_id}:{model_version}".encode("utf-8")
    ).hexdigest()[:32]
    return {
        "prediction_id": prediction_id,
        "fixture_id": fixture_id,
        "generated_at_utc": generated_at,
        "model_version": model_version,
        "model_family": forecast.get("model_family"),
        "calibration_status": forecast.get("calibration_status"),
        "training_cutoff": forecast.get("training_cutoff"),
        "market_availability": forecast.get("market_availability", {}),
        "model_status": forecast["model_status"],
        "home_team": fixture.get("home_team"),
        "away_team": fixture.get("away_team"),
        "competition": fixture.get("league") or fixture.get("competition"),
        "country": fixture.get("country"),
        "fixture_date": str(fixture.get("date")),
        "kickoff_precision": fixture.get("kickoff_precision"),
        "history_n": int(len(history)),
        "evidence_quality": evidence_quality,
        "probability_uncertainty": forecast.get("probability_uncertainty", {}),
        "home_xg_model": forecast["home_xg_model"],
        "away_xg_model": forecast["away_xg_model"],
        "p_home": forecast["home_win"],
        "p_draw": forecast["draw"],
        "p_away": forecast["away_win"],
        "p_over_0_5": forecast["over_0_5"],
        "p_under_0_5": forecast["under_0_5"],
        "p_over_1_5": forecast["over_1_5"],
        "p_under_1_5": forecast["under_1_5"],

        "p_over_2_5": forecast["over_2_5"],
        "p_over_3_5": forecast["over_3_5"],
        "p_under_3_5": forecast["under_3_5"],
        "p_over_4_5": forecast["over_4_5"],
        "p_under_4_5": forecast["under_4_5"],
        "p_over_5_5": forecast["over_5_5"],
        "p_under_5_5": forecast["under_5_5"],
        "p_under_2_5": forecast["under_2_5"],
        "p_btts_yes": forecast["btts_yes"],
        "p_btts_no": forecast["btts_no"],
        "p_home_or_draw": forecast["home_or_draw"],
        "p_away_or_draw": forecast["away_or_draw"],
        "p_home_or_away": forecast["home_or_away"],
        "top_score": forecast["top_score"],
        "top_scores": forecast["top_scores"],
        "top_score_candidates": forecast["top_score_candidates"],
        "score_matrix": forecast["score_matrix"],
        "expected_corners": forecast["expected_corners"],
        "corners_model_family": forecast["corners_model_family"],
        "corners_over_7_5": forecast["corners_over_7_5"],
        "corners_over_8_5": forecast["corners_over_8_5"],
        "corners_over_9_5": forecast["corners_over_9_5"],
        "corners_over_10_5": forecast["corners_over_10_5"],
        "corners_over_11_5": forecast["corners_over_11_5"],
        "corners_under_8_5": forecast["corners_under_8_5"],
        "corners_under_9_5": forecast["corners_under_9_5"],
        "expected_yellow_cards": forecast["expected_yellow_cards"],
        "cards_model_family": forecast["cards_model_family"],
        "yellow_over_1_5": forecast["yellow_over_1_5"],
        "yellow_over_2_5": forecast["yellow_over_2_5"],
        "yellow_over_3_5": forecast["yellow_over_3_5"],
        "yellow_over_4_5": forecast["yellow_over_4_5"],
        "yellow_over_5_5": forecast["yellow_over_5_5"],
        "yellow_under_3_5": forecast["yellow_under_3_5"],
        "yellow_under_4_5": forecast["yellow_under_4_5"],
        "expected_red_cards": forecast["expected_red_cards"],
        "red_cards_model_family": forecast["red_cards_model_family"],
        "red_over_0_5": forecast["red_over_0_5"],
        "red_over_1_5": forecast["red_over_1_5"],
        "dixon_coles_rho": forecast["dixon_coles_rho"],
        "actual_home_goals": None,
        "actual_away_goals": None,
        "actual_1x2": None,
        "actual_over_2_5": None,
        "actual_btts_yes": None,
    }


def generate_fixture_predictions(
    fixtures: pd.DataFrame,
    stats: pd.DataFrame | None = None,
    *,
    now=None,
    minimum_history: int = 30,
    max_fixtures: int = 500,
) -> dict:
    """Generate one immutable forecast per eligible future fixture and model version."""
    if minimum_history < 1:
        raise ValueError("minimum_history must be at least one completed fixture.")
    if max_fixtures < 1:
        raise ValueError("max_fixtures must be at least one.")
    if fixtures is None or fixtures.empty:
        return {"generated": 0, "skipped_existing": 0, "skipped_history": 0,
                "skipped_invalid": 0, "fixtures_considered": 0,
                "message": "Fixture catalogue is empty."}

    required = {"fixture_id", "date", "status", "league_id", "home_id", "away_id",
                "home_goals", "away_goals"}
    if not required.issubset(fixtures.columns):
        return {"generated": 0, "skipped_existing": 0, "skipped_history": 0,
                "skipped_invalid": 0,
                "message": f"Fixture catalogue is missing fields: {sorted(required - set(fixtures.columns))}"}

    data = fixtures.copy()
    data["status"] = data["status"].astype(str).str.upper()
    data["_date"] = pd.to_datetime(data["date"], format="mixed", errors="coerce", utc=True)
    data["_fixture_key"] = data["fixture_id"].astype(str)
    cutoff = pd.Timestamp(now or datetime.now(timezone.utc))
    cutoff = cutoff.tz_localize("UTC") if cutoff.tzinfo is None else cutoff.tz_convert("UTC")

    completed = data[
        data["status"].isin(COMPLETED_STATUSES)
        & pd.to_numeric(data["home_goals"], errors="coerce").notna()
        & pd.to_numeric(data["away_goals"], errors="coerce").notna()
        & data["_date"].notna()
    ].copy()
    precision = data.get("kickoff_precision", pd.Series("", index=data.index)).fillna("").astype(str)
    has_clock_time = (
        data["_date"].dt.hour.ne(0)
        | data["_date"].dt.minute.ne(0)
        | data["_date"].dt.second.ne(0)
    )
    exact_kickoff = precision.eq("datetime") | (precision.eq("") & has_clock_time)
    eligible_date = data["_date"].dt.date >= cutoff.date()
    eligible_exact = data["_date"] >= cutoff
    eligible = (exact_kickoff & eligible_exact) | (~exact_kickoff & eligible_date)
    upcoming = data[
        data["status"].isin(UPCOMING_STATUSES)
        & data["_date"].notna()
        & eligible
    ].sort_values("_date").head(max_fixtures)

    existing = load_prediction_records()
    if existing is None or existing.empty:
        existing_keys = set()
    else:
        current = existing[existing.get("model_version", pd.Series(index=existing.index, dtype=str))
                           .astype(str).eq(MODEL_VERSION)]
        existing_keys = set(current.get("fixture_id", pd.Series(dtype=str)).astype(str))

    stat_frame = stats.copy() if stats is not None else pd.DataFrame()
    if not stat_frame.empty and "fixture_id" in stat_frame:
        stat_frame["_fixture_key"] = stat_frame["fixture_id"].astype(str)

    generated, skipped_existing, skipped_history, skipped_invalid = [], 0, 0, 0
    generated_at = datetime.now(timezone.utc).isoformat()
    serving_artifacts = load_active_serving_artifacts()
    for _, row in upcoming.iterrows():
        fixture_id = str(row["fixture_id"])
        if fixture_id in existing_keys:
            skipped_existing += 1
            continue
        if (not _valid_id(row.get("fixture_id")) or not _valid_id(row.get("league_id"))
                or not _valid_id(row.get("home_id")) or not _valid_id(row.get("away_id"))
                or int(row["home_id"]) == int(row["away_id"])):
            skipped_invalid += 1
            continue
        prior_mask = prior_fixture_mask(completed, row.to_dict())
        league_history = completed[
            completed["league_id"].astype(str).eq(str(row["league_id"]))
            & prior_mask
        ].copy()
        if len(league_history) < minimum_history:
            skipped_history += 1
            continue

        history_ids = set(league_history["_fixture_key"])
        league_stats = (stat_frame[stat_frame["_fixture_key"].isin(history_ids)].drop(
            columns=["_fixture_key"], errors="ignore"
        ) if not stat_frame.empty and "_fixture_key" in stat_frame else pd.DataFrame())
        fixture = row.drop(labels=["_date", "_fixture_key"], errors="ignore").to_dict()
        try:
            generated.append(_prediction_record(
                fixture, league_history, league_stats, generated_at, serving_artifacts
            ))
        except (KeyError, TypeError, ValueError, OverflowError):
            skipped_invalid += 1

    saved = save_prediction_records(generated) if generated else 0
    return {
        "generated": int(saved),
        "skipped_existing": skipped_existing,
        "skipped_history": skipped_history,
        "skipped_invalid": skipped_invalid,
        "fixtures_considered": int(len(upcoming)),
        "model_version": MODEL_VERSION,
        "model_status": "Provisional, uncalibrated multi-market model; corner/card forecasts withheld without sufficient observations.",
    }


def run_prediction_cycle() -> dict:
    """Reconcile finished results, then forecast eligible future fixtures."""
    fixtures = load_fixtures()
    if fixtures.empty:
        return {"reconciled": 0, "predictions": {
            "generated": 0, "message": "Fixture catalogue is empty."
        }}
    reconciled = reconcile_prediction_records(fixtures)
    predictions = generate_fixture_predictions(fixtures, load_stats())
    return {"reconciled": int(reconciled), "predictions": predictions}
