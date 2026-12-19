from app.main import app


def test_persistent_model_registry_routes_are_registered():
    routes = {(route.path, frozenset(route.methods or [])) for route in app.routes}
    assert ("/v1/admin/models", frozenset({"GET"})) in routes
    assert ("/v1/admin/models", frozenset({"POST"})) in routes
    assert (
        "/v1/admin/models/{model_name}/{model_version}/{market}/transition",
        frozenset({"POST"}),
    ) in routes


def test_model_registry_transition_is_not_a_public_prediction_route():
    route = next(
        route for route in app.routes
        if route.path == "/v1/admin/models/{model_name}/{model_version}/{market}/transition"
    )
    dependency_names = {
        getattr(dependency.call, "__name__", "")
        for dependency in route.dependant.dependencies
    }
    assert "dependency" in dependency_names



def test_model_comparison_history_and_monitoring_routes_are_registered():
    routes = {(route.path, frozenset(route.methods or [])) for route in app.routes}
    assert ("/v1/admin/models/compare", frozenset({"POST"})) in routes
    assert ("/v1/admin/model-comparisons", frozenset({"GET"})) in routes
    assert (
        "/v1/admin/models/{model_name}/{model_version}/{market}/history",
        frozenset({"GET"}),
    ) in routes
    assert ("/v1/admin/model-monitoring", frozenset({"GET"})) in routes


def test_model_registry_rollback_route_is_registered():
    routes = {(route.path, frozenset(route.methods or [])) for route in app.routes}
    assert ("/v1/admin/models/{market}/rollback", frozenset({"POST"})) in routes


def test_model_artifact_staging_and_listing_routes_are_registered():
    routes = {(route.path, frozenset(route.methods or [])) for route in app.routes}
    assert (
        "/v1/admin/models/{model_name}/{model_version}/{market}/artifacts",
        frozenset({"POST"}),
    ) in routes
    assert (
        "/v1/admin/models/{model_name}/{model_version}/{market}/artifacts",
        frozenset({"GET"}),
    ) in routes


def test_model_artifact_upload_rejects_hash_mismatch_before_database_access():
    import base64
    import pytest
    from fastapi import HTTPException
    from app.main import ModelArtifactCreate, UserContext, stage_model_artifact

    class NoDatabaseAccess:
        def execute(self, *args, **kwargs):
            raise AssertionError("Hash mismatch must fail before any database access.")

    request = ModelArtifactCreate(
        experiment_id="experiment-1",
        artifact_format="onnx",
        artifact_base64=base64.b64encode(b"not-a-real-model").decode("ascii"),
        sha256="0" * 64,
    )
    with pytest.raises(HTTPException) as exc:
        stage_model_artifact(
            "candidate-model", "v1", "1x2", request,
            admin=UserContext(id="admin-1"), conn=NoDatabaseAccess(),
        )
    assert exc.value.status_code == 422
    assert "SHA-256" in exc.value.detail



def test_model_serving_diagnostics_route_is_registered():
    routes = {(route.path, frozenset(route.methods or [])) for route in app.routes}
    assert (
        "/v1/admin/model-serving/{market}/diagnostics",
        frozenset({"GET"}),
    ) in routes


def test_model_serving_diagnostics_reports_missing_pointer_without_enabling_traffic():
    from app.main import assess_model_serving_pointer

    result = assess_model_serving_pointer(None)
    assert result["status"] == "no_serving_pointer"
    assert result["control_plane_valid"] is False
    assert result["inference_adapter_enabled"] is False
    assert result["shadow_adapter_integrated"] is True
    assert result["production_traffic_routed"] is False
    assert result["traffic_changed"] is False


def test_model_serving_diagnostics_checks_artifact_integrity_and_registry_contract():
    import hashlib
    from app.main import assess_model_serving_pointer

    artifact = b"validated-artifact-payload"
    digest = hashlib.sha256(artifact).hexdigest()
    pointer = {
        "pointer_market": "1x2",
        "pointer_model_name": "kfi-model",
        "pointer_model_version": "v2",
        "artifact_id": "artifact-1",
        "artifact_sha256": digest,
        "artifact_bytes": artifact,
        "artifact_format": "onnx",
        "artifact_model_name": "kfi-model",
        "artifact_model_version": "v2",
        "artifact_market": "1x2",
        "artifact_experiment_id": "experiment-1",
        "validation_status": "validated",
        "registry_model_name": "kfi-model",
        "registry_model_version": "v2",
        "registry_market": "1x2",
        "registry_experiment_id": "experiment-1",
        "registry_state": "approved",
        "calibration_status": "passed",
        "experiment_status": "completed",
    }
    result = assess_model_serving_pointer(pointer)
    assert result["control_plane_valid"] is True
    assert result["checks"]["artifact_sha256_matches"] is True
    assert result["checks"]["registry_identity_matches"] is True
    assert result["inference_adapter_enabled"] is False
    assert result["shadow_adapter_integrated"] is True
    assert result["production_traffic_routed"] is False
    assert result["traffic_changed"] is False


def test_model_serving_diagnostics_rejects_hash_mismatch():
    from app.main import assess_model_serving_pointer

    pointer = {
        "pointer_market": "1x2",
        "pointer_model_name": "kfi-model",
        "pointer_model_version": "v2",
        "artifact_id": "artifact-1",
        "artifact_sha256": "0" * 64,
        "artifact_bytes": b"tampered",
        "artifact_format": "onnx",
        "artifact_model_name": "kfi-model",
        "artifact_model_version": "v2",
        "artifact_market": "1x2",
        "artifact_experiment_id": "experiment-1",
        "validation_status": "validated",
        "registry_model_name": "kfi-model",
        "registry_model_version": "v2",
        "registry_market": "1x2",
        "registry_experiment_id": "experiment-1",
        "registry_state": "approved",
        "calibration_status": "passed",
        "experiment_status": "completed",
    }
    result = assess_model_serving_pointer(pointer)
    assert result["control_plane_valid"] is False
    assert result["checks"]["artifact_sha256_matches"] is False
    assert result["inference_adapter_enabled"] is False
    assert result["traffic_changed"] is False



def test_model_serving_diagnostics_rejects_uncalibrated_registry_model():
    import hashlib
    from app.main import assess_model_serving_pointer

    artifact = b"model"
    pointer = {
        "pointer_market": "1x2",
        "pointer_model_name": "kfi-model",
        "pointer_model_version": "v2",
        "artifact_id": "artifact-1",
        "artifact_sha256": hashlib.sha256(artifact).hexdigest(),
        "artifact_bytes": artifact,
        "artifact_format": "onnx",
        "artifact_model_name": "kfi-model",
        "artifact_model_version": "v2",
        "artifact_market": "1x2",
        "artifact_experiment_id": "experiment-1",
        "validation_status": "validated",
        "registry_model_name": "kfi-model",
        "registry_model_version": "v2",
        "registry_market": "1x2",
        "registry_experiment_id": "experiment-1",
        "registry_state": "approved",
        "calibration_status": "uncalibrated",
        "experiment_status": "completed",
    }
    result = assess_model_serving_pointer(pointer)
    assert result["control_plane_valid"] is False
    assert result["checks"]["calibration_eligible"] is False
    assert result["inference_adapter_enabled"] is False
    assert result["traffic_changed"] is False

def test_model_serving_diagnostics_reports_shadow_readiness_only_for_supported_contract():
    import hashlib
    from unittest.mock import patch
    from app.main import assess_model_serving_pointer

    artifact = b"valid-model-bytes"
    pointer = {
        "pointer_market": "1x2",
        "pointer_model_name": "kfi-model",
        "pointer_model_version": "v2",
        "artifact_id": "artifact-1",
        "artifact_sha256": hashlib.sha256(artifact).hexdigest(),
        "artifact_bytes": artifact,
        "artifact_format": "onnx",
        "artifact_model_name": "kfi-model",
        "artifact_model_version": "v2",
        "artifact_market": "1x2",
        "artifact_experiment_id": "experiment-1",
        "validation_status": "validated",
        "registry_model_name": "kfi-model",
        "registry_model_version": "v2",
        "registry_market": "1x2",
        "registry_experiment_id": "experiment-1",
        "registry_state": "approved",
        "calibration_status": "passed",
        "experiment_status": "completed",
        "input_schema": {
            "feature_set": "kfi_match_context",
            "feature_set_version": "1.0.0",
            "features": ["home_elo", "away_elo"],
            "input_name": "features",
            "preprocessing": "median_imputer_standard_scaler_logistic_regression",
            "imputation_values": {"home_elo": 1500.0, "away_elo": 1500.0},
        },
        "output_schema": {
            "output_name": "probabilities",
            "labels": ["home", "draw", "away"],
        },
    }
    with patch("importlib.util.find_spec", return_value=object()):
        result = assess_model_serving_pointer(pointer)
    assert result["control_plane_valid"] is True
    assert result["adapter_contract_supported"] is True
    assert result["onnxruntime_available"] is True
    assert result["shadow_inference_ready"] is True
    assert result["production_traffic_routed"] is False

def test_cors_allows_only_scoped_kfi_vercel_preview_origins():
    import re
    from app.main import app
    from starlette.middleware.cors import CORSMiddleware

    middleware = next(item for item in app.user_middleware if item.cls is CORSMiddleware)
    pattern = middleware.kwargs["allow_origin_regex"]
    assert re.fullmatch(pattern, "https://kyalo-football-intelligence-atsq6llkj.vercel.app")
    assert not re.fullmatch(pattern, "https://unrelated-project.vercel.app")
    assert not re.fullmatch(pattern, "http://kyalo-football-intelligence-preview.vercel.app")

def test_onnx_serving_contract_matches_market_labels_and_versioned_feature_schema():
    import pytest
    from fastapi import HTTPException
    from app.main import validate_onnx_serving_contract
    from src.kfi.feature_store import EXPECTED_FEATURES

    input_schema = {
        "feature_set": "kfi_match_context",
        "feature_set_version": "1.0.0",
        "features": list(EXPECTED_FEATURES),
        "input_name": "features",
        "preprocessing": "median_imputer_standard_scaler_logistic_regression",
        "imputation_values": {name: 0.0 for name in EXPECTED_FEATURES},
    }
    for market, labels in (
        ("1x2", ["home", "draw", "away"]),
        ("totals", ["over_2_5", "under_2_5"]),
        ("btts", ["yes", "no"]),
    ):
        validate_onnx_serving_contract(
            market, input_schema, {"output_name": "probabilities", "labels": labels},
            ["features"], ["label", "probabilities"],
        )

    with pytest.raises(HTTPException) as wrong_labels:
        validate_onnx_serving_contract(
            "totals", input_schema,
            {"output_name": "probabilities", "labels": ["under_2_5", "over_2_5"]},
            ["features"], ["probabilities"],
        )
    assert wrong_labels.value.status_code == 422

    bad_input = {**input_schema, "features": list(reversed(EXPECTED_FEATURES))}
    with pytest.raises(HTTPException) as wrong_features:
        validate_onnx_serving_contract(
            "1x2", bad_input,
            {"output_name": "probabilities", "labels": ["home", "draw", "away"]},
            ["features"], ["probabilities"],
        )
    assert wrong_features.value.status_code == 422

def test_model_serving_pointer_and_production_traffic_routes_are_registered():
    routes = {(route.path, frozenset(route.methods or [])) for route in app.routes}
    assert (
        "/v1/admin/model-serving/{market}/activate", frozenset({"POST"})
    ) in routes
    assert (
        "/v1/admin/model-serving/{market}/production-traffic", frozenset({"POST"})
    ) in routes

