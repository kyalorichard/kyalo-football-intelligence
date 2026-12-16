#!/usr/bin/env python3
"""Train, evaluate and optionally stage governed KFI ONNX candidate models.

Staging-only: creates candidate experiments and ONNX artifacts for 1X2,
Over/Under 2.5 and BTTS. It never approves, activates or routes production.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import sys

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.kfi.feature_store import (  # noqa: E402
    EXPECTED_FEATURES, FEATURE_SET, FEATURE_SET_VERSION,
    build_fixture_feature_snapshot,
)
from src.kfi.storage import load_fixtures, get_last_database_error  # noqa: E402

MODEL_NAME = "KFI_LogisticRegression_ONNX"
MARKETS = {
    "1x2": ("target_1x2", ["home", "draw", "away"], [0, 1, 2]),
    "totals": ("target_over_2_5_inverted", ["over_2_5", "under_2_5"], [0, 1]),
    "btts": ("target_btts_inverted", ["yes", "no"], [0, 1]),
}


def stable_hash(value) -> str:
    return hashlib.sha256(json.dumps(
        value, sort_keys=True, separators=(",", ":"), default=str
    ).encode("utf-8")).hexdigest()


def completed_fixtures(fixtures: pd.DataFrame) -> pd.DataFrame:
    required = {"fixture_id", "date", "home_id", "away_id", "home_goals", "away_goals"}
    if fixtures is None or fixtures.empty or not required.issubset(fixtures.columns):
        raise ValueError(f"Fixture history must include: {sorted(required)}")
    data = fixtures.copy()
    data["date"] = pd.to_datetime(data["date"], errors="coerce", utc=True)
    for column in ("home_id", "away_id", "home_goals", "away_goals"):
        data[column] = pd.to_numeric(data[column], errors="coerce")
    data = data.dropna(subset=list(required)).copy()
    if "status" in data:
        data = data.loc[data["status"].astype(str).str.upper().isin({"FT", "AET", "PEN"})].copy()
    return data.sort_values(["date", "fixture_id"], kind="stable").reset_index(drop=True)


def build_candidate_frame(fixtures: pd.DataFrame, max_training_fixtures: int) -> pd.DataFrame:
    """Create leakage-safe pre-kickoff feature rows from completed fixtures."""
    history = completed_fixtures(fixtures)
    targets = history.tail(max_training_fixtures) if max_training_fixtures > 0 else history
    rows = []
    for _, row in targets.iterrows():
        try:
            snapshot = build_fixture_feature_snapshot(row.to_dict(), history)
        except (KeyError, TypeError, ValueError, OverflowError):
            continue
        values = snapshot["feature_values"]
        if int(values.get("competition_history_matches") or 0) < 8:
            continue
        if int(values.get("home_team_matches") or 0) < 1 or int(values.get("away_team_matches") or 0) < 1:
            continue
        home_goals, away_goals = int(row["home_goals"]), int(row["away_goals"])
        rows.append({
            **{name: values.get(name) for name in EXPECTED_FEATURES},
            "target_1x2": 0 if home_goals > away_goals else 1 if home_goals == away_goals else 2,
            # Adapter output order is positive outcome first, then negative.
            "target_over_2_5_inverted": 0 if home_goals + away_goals >= 3 else 1,
            "target_btts_inverted": 0 if home_goals > 0 and away_goals > 0 else 1,
            "date": row["date"], "fixture_id": str(row["fixture_id"]),
            "snapshot_hash": snapshot["snapshot_hash"],
        })
    frame = pd.DataFrame(rows)
    if frame.empty:
        raise ValueError("No eligible historical rows produced leakage-safe feature snapshots.")
    return frame.sort_values(["date", "fixture_id"], kind="stable").reset_index(drop=True)


def split_chronologically(frame, minimum_train, minimum_calibration, minimum_test):
    dates = list(pd.unique(frame["date"]))
    if len(dates) < 10:
        raise ValueError("Insufficient distinct kickoff dates for chronological evaluation.")
    train_end = max(1, min(len(dates) - 2, int(len(dates) * 0.70)))
    calibration_end = max(train_end + 1, min(len(dates) - 1, int(len(dates) * 0.85)))
    train = frame.loc[frame.date.isin(dates[:train_end])].copy()
    calibration = frame.loc[frame.date.isin(dates[train_end:calibration_end])].copy()
    test = frame.loc[frame.date.isin(dates[calibration_end:])].copy()
    if len(train) < minimum_train or len(calibration) < minimum_calibration or len(test) < minimum_test:
        raise ValueError(
            f"Insufficient evidence: train={len(train)}, calibration={len(calibration)}, test={len(test)}."
        )
    if not (train.date.max() < calibration.date.min() < test.date.min()):
        raise ValueError("Train, calibration and test windows are not strictly chronological.")
    return train, calibration, test


def probability_metrics(y_true, probabilities, classes):
    y = np.asarray(y_true, dtype=int)
    p = np.asarray(probabilities, dtype=float)
    one_hot = np.column_stack([(y == cls).astype(float) for cls in classes])
    brier = float(np.mean(np.sum((p - one_hot) ** 2, axis=1)))
    log_loss = float(-np.mean(np.log(np.clip(p[np.arange(len(y)), y], 1e-7, 1.0))))
    class_eces = []
    for class_index in range(len(classes)):
        confidence, observed = p[:, class_index], one_hot[:, class_index]
        ece = 0.0
        for lower in np.linspace(0, 1, 11)[:-1]:
            upper = lower + 0.1
            mask = (confidence >= lower) & (
                confidence <= upper if upper >= 1 else confidence < upper
            )
            if mask.any():
                ece += float(mask.mean()) * abs(
                    float(confidence[mask].mean()) - float(observed[mask].mean())
                )
        class_eces.append(ece)
    return {"n": int(len(y)), "brier_score": brier, "log_loss": log_loss,
            "ece": float(np.mean(class_eces))}


def make_pipeline():
    from sklearn.impute import SimpleImputer
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import Pipeline
    from sklearn.preprocessing import StandardScaler
    return Pipeline([
        ("imputer", SimpleImputer(strategy="median", keep_empty_features=True)),
        ("scaler", StandardScaler()),
        ("classifier", LogisticRegression(max_iter=2000, C=0.5, random_state=42)),
    ])


def train_market(frame, market, minimum_train, minimum_calibration, minimum_test):
    target, labels, classes = MARKETS[market]
    train, calibration, test = split_chronologically(
        frame, minimum_train, minimum_calibration, minimum_test
    )
    for label, part in (("train", train), ("calibration", calibration), ("test", test)):
        if set(part[target].astype(int).unique()) != set(classes):
            raise ValueError(f"{market} {label} window lacks required class diversity.")
    model = make_pipeline()
    model.fit(train[list(EXPECTED_FEATURES)].astype(float), train[target].astype(int))
    metrics = {}
    for label, part in (("calibration", calibration), ("test", test)):
        probs = model.predict_proba(part[list(EXPECTED_FEATURES)].astype(float))
        metrics[label] = probability_metrics(part[target].astype(int), probs, classes)
    report = {
        "market": market, "labels": labels,
        "train_rows": int(len(train)), "calibration_rows": int(len(calibration)),
        "test_rows": int(len(test)), "metrics": metrics,
        "windows": {
            "train_start": train.date.min().isoformat(), "train_end": train.date.max().isoformat(),
            "calibration_start": calibration.date.min().isoformat(),
            "calibration_end": calibration.date.max().isoformat(),
            "test_start": test.date.min().isoformat(), "test_end": test.date.max().isoformat(),
        },
        "calibration_status": "pending_manual_governance_review",
        "promotion_eligible": False,
    }
    return model, report, train, calibration, test


def build_baseline_experiment(fixtures, market, train, calibration, test,
                              data_hash, feature_hash):
    """Evaluate the existing leakage-aware Poisson baseline on the identical cohorts."""
    from src.kfi.models import predict_match

    target, labels, classes = MARKETS[market]
    history = completed_fixtures(fixtures)
    fixture_lookup = {str(row["fixture_id"]): row.to_dict()
                      for _, row in history.iterrows()}

    def evaluate(part):
        y_values, probability_rows = [], []
        for _, item in part.iterrows():
            fixture = fixture_lookup[str(item["fixture_id"])]
            # The legacy Poisson helper only down-weights future rows; it does
            # not remove them. Supply strictly earlier fixtures to prevent leakage.
            kickoff = pd.to_datetime(fixture["date"], utc=True)
            prior_history = history.loc[history["date"] < kickoff].copy()
            forecast = predict_match(fixture, prior_history, None)
            if market == "1x2":
                probabilities = [forecast["home_win"], forecast["draw"], forecast["away_win"]]
            elif market == "totals":
                probabilities = [forecast["over_2_5"], forecast["under_2_5"]]
            else:
                probabilities = [forecast["btts_yes"], forecast["btts_no"]]
            probability_rows.append(probabilities)
            y_values.append(int(item[target]))
        probs = np.asarray(probability_rows, dtype=float)
        if (not np.isfinite(probs).all() or (probs < 0).any() or (probs > 1).any()
                or not np.allclose(probs.sum(axis=1), 1.0, atol=1e-5)):
            raise ValueError(f"Existing baseline returned invalid {market} probabilities on the holdout cohort.")
        metrics = probability_metrics(y_values, probs, classes)
        metrics["accuracy"] = float(np.mean(np.argmax(probs, axis=1) == np.asarray(y_values)))
        return metrics

    calibration_metrics = evaluate(calibration)
    holdout_metrics = evaluate(test)
    version = "baseline-poisson-v1"
    windows = {
        "train_start": train.date.min().isoformat(),
        "train_end": calibration.date.max().isoformat(),
        "calibration_start": calibration.date.min().isoformat(),
        "calibration_end": calibration.date.max().isoformat(),
        "test_start": test.date.min().isoformat(),
        "test_end": test.date.max().isoformat(),
    }
    experiment_id = "exp-baseline-" + stable_hash({
        "market": market, "model": "KFI_Baseline_Poisson",
        "data_hash": data_hash, "feature_hash": feature_hash, "windows": windows,
    })[:24]
    return {
        "market": market, "model_name": "KFI_Baseline_Poisson",
        "model_version": version, "experiment_id": experiment_id,
        "train_start": windows["train_start"], "train_end": windows["train_end"],
        "test_start": windows["test_start"], "test_end": windows["test_end"],
        "train_n": int(len(train) + len(calibration)), "test_n": int(len(test)),
        "metrics": {
            "brier_score": holdout_metrics["brier_score"],
            "log_loss": holdout_metrics["log_loss"],
            "ece": holdout_metrics["ece"],
            "accuracy": holdout_metrics["accuracy"],
            "n_test": holdout_metrics["n"],
            "calibration": calibration_metrics,
            "holdout": holdout_metrics,
            "evaluation": "existing_poisson_baseline_same_chronological_cohort",
            "promotion_eligible": False,
        },
        "data_snapshot_hash": data_hash, "feature_snapshot_hash": feature_hash,
        "artifact_ref": None, "is_candidate": False,
    }


def export_onnx(model, market, output_path: Path):
    from onnx import checker, load_model_from_string
    from onnxruntime import InferenceSession
    from skl2onnx import convert_sklearn
    from skl2onnx.common.data_types import FloatTensorType

    _, labels, classes = MARKETS[market]
    converted = convert_sklearn(
        model, name=f"kfi_{market}_candidate",
        initial_types=[("features", FloatTensorType([None, len(EXPECTED_FEATURES)]))],
        options={id(model.named_steps["classifier"]): {"zipmap": False}},
        target_opset=17,
    )
    payload = converted.SerializeToString()
    checker.check_model(load_model_from_string(payload))
    session = InferenceSession(payload, providers=["CPUExecutionProvider"])
    inputs = session.get_inputs()
    if len(inputs) != 1:
        raise ValueError(f"{market} ONNX model must expose exactly one input tensor.")
    outputs = session.run(None, {inputs[0].name: np.zeros((1, len(EXPECTED_FEATURES)), dtype=np.float32)})
    output_name, probabilities = None, None
    for meta, value in zip(session.get_outputs(), outputs):
        array = np.asarray(value)
        if array.ndim == 2 and array.shape == (1, len(classes)):
            output_name, probabilities = meta.name, array.astype(float)
            break
    if output_name is None:
        raise ValueError(f"{market} ONNX graph has no expected probability tensor.")
    if (not np.isfinite(probabilities).all() or (probabilities < 0).any()
            or (probabilities > 1).any()
            or not np.isclose(float(probabilities.sum()), 1.0, atol=1e-5)):
        raise ValueError(f"{market} ONNX smoke inference returned invalid probabilities.")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(payload)
    return {
        "artifact_path": str(output_path),
        "artifact_sha256": hashlib.sha256(payload).hexdigest(),
        "artifact_size_bytes": len(payload),
        "input_schema": {
            "feature_set": FEATURE_SET, "feature_set_version": FEATURE_SET_VERSION,
            "features": list(EXPECTED_FEATURES), "input_name": inputs[0].name,
            "preprocessing": "median_imputer_standard_scaler_logistic_regression",
            "imputation_values": {
                name: float(value) for name, value in zip(
                    EXPECTED_FEATURES, model.named_steps["imputer"].statistics_
                )
            },
        },
        "output_schema": {"output_name": output_name, "labels": labels},
        "onnx_checker": "passed", "onnxruntime_smoke_test": "passed",
    }


def persist_candidates(staging_url, records):
    import psycopg
    from psycopg.rows import dict_row
    with psycopg.connect(staging_url, connect_timeout=15, row_factory=dict_row) as conn:
        tables = conn.execute(
            """SELECT to_regclass('public.kfi_model_experiments') AS experiments,
                      to_regclass('public.kfi_model_registry') AS registry,
                      to_regclass('public.kfi_model_artifacts') AS artifacts,
                      to_regclass('public.kfi_model_serving_pointers') AS pointers"""
        ).fetchone()
        traffic_gate = conn.execute(
            """SELECT EXISTS(
                   SELECT 1 FROM information_schema.columns
                   WHERE table_schema='public'
                     AND table_name='kfi_model_serving_pointers'
                     AND column_name='traffic_enabled'
               ) AS available"""
        ).fetchone()["available"]
        if not all(tables.values()) or not traffic_gate:
            raise RuntimeError("Model governance tables/traffic gate missing; apply migrations 016 and 021-028 first.")
        for item in records:
            conn.execute(
                """INSERT INTO kfi_model_experiments
                   (experiment_id,market,model_name,model_version,train_start,train_end,
                    holdout_start,holdout_end,train_n,holdout_n,metrics,data_snapshot_hash,
                    feature_snapshot_hash,artifact_ref,status,promotion_eligible)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s::jsonb,%s,%s,%s,'completed',FALSE)
                   ON CONFLICT (experiment_id) DO NOTHING""",
                (item["experiment_id"], item["market"], item["model_name"], item["model_version"],
                 item["train_start"], item["train_end"], item["test_start"], item["test_end"],
                 item["train_n"], item["test_n"], json.dumps(item["metrics"]),
                 item["data_snapshot_hash"], item["feature_snapshot_hash"], item.get("artifact_ref")),
            )
            if not item.get("is_candidate"):
                continue
            conn.execute(
                """INSERT INTO kfi_model_registry
                   (model_name,model_version,market,state,experiment_id,calibration_status)
                   VALUES (%s,%s,%s,'candidate',%s,'pending')
                   ON CONFLICT (model_name,model_version,market) DO NOTHING""",
                (item["model_name"], item["model_version"], item["market"], item["experiment_id"]),
            )
            existing = conn.execute(
                """SELECT state,experiment_id FROM kfi_model_registry
                   WHERE model_name=%s AND model_version=%s AND market=%s""",
                (item["model_name"], item["model_version"], item["market"]),
            ).fetchone()
            if not existing or existing["experiment_id"] != item["experiment_id"]:
                raise RuntimeError(f"Candidate registry conflict for {item['market']}.")
            audit_exists = conn.execute(
                """SELECT 1 FROM kfi_model_registry_audit
                   WHERE model_name=%s AND model_version=%s AND market=%s
                     AND new_state='candidate' AND reason=%s LIMIT 1""",
                (item["model_name"], item["model_version"], item["market"],
                 "Reproducible chronological ONNX candidate export; awaiting independent governance review"),
            ).fetchone()
            if not audit_exists:
                conn.execute(
                    """INSERT INTO kfi_model_registry_audit
                       (model_name,model_version,market,prior_state,new_state,actor,reason)
                       VALUES (%s,%s,%s,NULL,'candidate','kfi-staging-training',%s)""",
                    (MODEL_NAME, item["model_version"], item["market"],
                     "Reproducible chronological ONNX candidate export; awaiting independent governance review"),
                )
        conn.commit()


def stage_artifacts(api_url, token, records):
    import requests
    for item in records:
        payload = Path(item["artifact_path"]).read_bytes()
        response = requests.post(
            f"{api_url.rstrip('/')}/v1/admin/models/{MODEL_NAME}/{item['model_version']}/{item['market']}/artifacts",
            headers={"Authorization": f"Bearer {token}"},
            json={
                "experiment_id": item["experiment_id"], "artifact_format": "onnx",
                "artifact_base64": base64.b64encode(payload).decode("ascii"),
                "sha256": item["artifact_sha256"], "input_schema": item["input_schema"],
                "output_schema": item["output_schema"],
            },
            timeout=120,
        )
        if response.status_code not in (200, 201):
            raise RuntimeError(
                f"Artifact staging failed for {item['market']} ({response.status_code}): {response.text[:1000]}"
            )
        item["staging_response"] = response.json()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--confirm-staging", action="store_true")
    parser.add_argument("--stage-artifacts", action="store_true")
    parser.add_argument("--output-dir", default="artifacts/onnx-candidates")
    parser.add_argument("--max-training-fixtures", type=int, default=5000)
    parser.add_argument("--minimum-train-rows", type=int, default=120)
    parser.add_argument("--minimum-calibration-rows", type=int, default=60)
    parser.add_argument("--minimum-test-rows", type=int, default=100)
    args = parser.parse_args()
    if args.minimum_test_rows < 100:
        raise SystemExit("The final holdout must contain at least 100 rows to support governed champion/challenger comparison.")

    if not args.confirm_staging or os.getenv("KFI_ENVIRONMENT") != "staging":
        raise SystemExit("Refusing to run: set KFI_ENVIRONMENT=staging and pass --confirm-staging.")
    if os.getenv("KFI_ALLOW_MODEL_EXPERIMENT_WRITES", "").lower() != "true":
        raise SystemExit("Set KFI_ALLOW_MODEL_EXPERIMENT_WRITES=true for explicit staging writes.")
    staging_url = os.getenv("KFI_STAGING_DATABASE_URL", "").strip()
    if not staging_url:
        raise SystemExit("KFI_STAGING_DATABASE_URL is required; production DATABASE_URL is not accepted.")
    os.environ["DATABASE_URL"] = staging_url
    if args.stage_artifacts and not (
        os.getenv("KFI_STAGING_API_URL") and os.getenv("KFI_STAGING_ADMIN_TOKEN")
    ):
        raise SystemExit("--stage-artifacts requires KFI_STAGING_API_URL and KFI_STAGING_ADMIN_TOKEN.")

    fixtures = load_fixtures()
    if get_last_database_error():
        raise SystemExit(f"Staging fixture read failed: {get_last_database_error()}")
    frame = build_candidate_frame(fixtures, args.max_training_fixtures)
    clean = completed_fixtures(fixtures)
    data_hash = stable_hash(clean[[
        "fixture_id", "date", "home_id", "away_id", "home_goals", "away_goals"
    ]].astype(object).where(pd.notna, None).to_dict(orient="records"))
    feature_hash = stable_hash(frame[
        ["fixture_id", "date", *EXPECTED_FEATURES, "snapshot_hash"]
    ].astype(object).where(pd.notna, None).to_dict(orient="records"))

    output_dir = Path(args.output_dir)
    records = []
    experiment_records = []
    for market in MARKETS:
        target = MARKETS[market][0]
        model, report, train, calibration, test = train_market(
            frame, market, args.minimum_train_rows,
            args.minimum_calibration_rows, args.minimum_test_rows,
        )
        baseline = build_baseline_experiment(
            fixtures, market, train, calibration, test, data_hash, feature_hash
        )
        baseline["model_name"] = "KFI_Baseline_Poisson"
        version = f"v1-{data_hash[:10]}-{feature_hash[:8]}"
        artifact = export_onnx(model, market, output_dir / f"{market}.onnx")
        experiment_id = "exp-" + stable_hash({
            "market": market, "model": MODEL_NAME, "version": version,
            "data_hash": data_hash, "feature_hash": feature_hash,
            "windows": report["windows"],
        })[:24]
        holdout_metrics = report["metrics"]["test"]
        holdout_accuracy = float(np.mean(
            model.predict(test[list(EXPECTED_FEATURES)].astype(float)) == test[target].astype(int)
        ))
        candidate_record = {
            "market": market, "model_name": MODEL_NAME, "model_version": version,
            "experiment_id": experiment_id, "is_candidate": True,
            "train_start": report["windows"]["train_start"],
            "train_end": report["windows"]["train_end"],
            "test_start": report["windows"]["test_start"],
            "test_end": report["windows"]["test_end"],
            "train_n": report["train_rows"], "test_n": report["test_rows"],
            "metrics": {
                "evaluation": "chronological_train_calibration_test",
                "brier_score": holdout_metrics["brier_score"],
                "log_loss": holdout_metrics["log_loss"],
                "ece": holdout_metrics["ece"],
                "accuracy": holdout_accuracy,
                "n_test": report["test_rows"],
                "calibration": report["metrics"]["calibration"],
                "holdout": holdout_metrics,
                "calibration_status": "pending_manual_governance_review",
                "promotion_eligible": False,
                "feature_set": FEATURE_SET, "feature_set_version": FEATURE_SET_VERSION,
                "windows": report["windows"],
            },
            "data_snapshot_hash": data_hash, "feature_snapshot_hash": feature_hash,
            "calibration_status": "pending_manual_governance_review",
            "promotion_eligible": False,
            "artifact_ref": f"sha256:{artifact['artifact_sha256']}",
            **artifact,
        }
        baseline["model_name"] = "KFI_Baseline_Poisson"
        baseline_holdout = baseline["metrics"]["holdout"]
        candidate_record["metrics"]["baseline_comparison"] = {
            "baseline_model": baseline["model_name"],
            "baseline_version": baseline["model_version"],
            "same_chronological_holdout": True,
            "baseline_holdout": baseline_holdout,
            "candidate_minus_baseline": {
                "brier_score": round(holdout_metrics["brier_score"] - baseline_holdout["brier_score"], 8),
                "log_loss": round(holdout_metrics["log_loss"] - baseline_holdout["log_loss"], 8),
                "ece": round(holdout_metrics["ece"] - baseline_holdout["ece"], 8),
                "accuracy": round(holdout_accuracy - baseline_holdout["accuracy"], 8),
            },
            "interpretation": {
                "brier_score": "lower_is_better",
                "log_loss": "lower_is_better",
                "ece": "lower_is_better",
                "accuracy": "higher_is_better",
            },
            "promotion_decision": "not_evaluated_pending_independent_governance_review",
        }
        records.append(candidate_record)
        experiment_records.extend([baseline, candidate_record])

    persist_candidates(staging_url, experiment_records)
    if args.stage_artifacts:
        stage_artifacts(os.environ["KFI_STAGING_API_URL"],
                        os.environ["KFI_STAGING_ADMIN_TOKEN"], records)
    output_dir.mkdir(parents=True, exist_ok=True)
    manifest = {
        "status": "candidate_artifacts_staged" if args.stage_artifacts else "candidate_artifacts_exported",
        "environment": "staging", "model_name": MODEL_NAME,
        "feature_set": FEATURE_SET, "feature_set_version": FEATURE_SET_VERSION,
        "records": records,
        "baseline_experiments": [
            {"market": item["market"], "experiment_id": item["experiment_id"],
             "model_name": item["model_name"], "model_version": item["model_version"],
             "metrics": item["metrics"]}
            for item in experiment_records if not item.get("is_candidate")
        ],
        "production_traffic_changed": False,
        "automatic_promotion": False,
    }
    path = output_dir / "manifest.json"
    path.write_text(json.dumps(manifest, indent=2, default=str), encoding="utf-8")
    print(json.dumps({
        "status": manifest["status"], "markets": [r["market"] for r in records],
        "manifest": str(path), "production_traffic_changed": False,
    }, indent=2))


if __name__ == "__main__":
    main()
