from app.main import app


def test_cors_allows_notification_read_state_patch_requests():
    cors = next(
        middleware for middleware in app.user_middleware
        if middleware.cls.__name__ == "CORSMiddleware"
    )
    assert "PATCH" in cors.kwargs["allow_methods"]
