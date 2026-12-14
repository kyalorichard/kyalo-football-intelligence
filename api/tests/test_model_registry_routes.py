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
