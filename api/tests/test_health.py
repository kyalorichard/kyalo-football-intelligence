from app.main import health


def test_health_endpoint():
    payload = health()
    assert payload["status"] == "ok"
    assert payload["service"] == "kfi-api"


def test_auth_provider_outage_returns_service_unavailable(monkeypatch):
    import asyncio
    import pytest
    from fastapi import HTTPException
    from app.main import current_user, settings

    class Response:
        status_code = 503

    class Client:
        def __init__(self, *args, **kwargs):
            pass
        async def __aenter__(self):
            return self
        async def __aexit__(self, *args):
            return False
        async def get(self, *args, **kwargs):
            return Response()

    monkeypatch.setattr("app.main.httpx.AsyncClient", Client)
    monkeypatch.setattr(settings, "supabase_url", "https://example.supabase.co")
    monkeypatch.setattr(settings, "supabase_anon_key", "test-anon-key")

    with pytest.raises(HTTPException) as exc:
        asyncio.run(current_user("Bearer test-token"))
    assert exc.value.status_code == 503
