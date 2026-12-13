from app.main import health


def test_health_endpoint():
    payload = health()
    assert payload["status"] == "ok"
    assert payload["service"] == "kfi-api"
