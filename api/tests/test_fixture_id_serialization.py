from app.main import serialize_fixture_payload


def test_fixture_id_larger_than_javascript_safe_integer_is_preserved_as_string():
    provider_id = 4889651853180172000

    payload = serialize_fixture_payload({
        "fixture_id": provider_id,
        "home_team": "SSC Napoli",
        "away_team": "AC Milan",
    })

    assert payload["fixture_id"] == "4889651853180172000"
    assert isinstance(payload["fixture_id"], str)
    assert payload["home_team"] == "SSC Napoli"


def test_missing_fixture_id_remains_missing():
    payload = serialize_fixture_payload({"home_team": "Home", "away_team": "Away"})

    assert "fixture_id" not in payload
