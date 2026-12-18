from kfi.providers import SportmonksClient


def sample_fixture(state="1st Half"):
    return {
        "id": 987654,
        "starting_at": "2026-12-18 10:00:00",
        "state_id": 2,
        "state": {"name": state},
        "league_id": 501,
        "league": {"name": "Test League", "country": {"name": "Testland"}},
        "season": {"name": "2026/2027"},
        "participants": [
            {"id": 11, "name": "Home FC", "meta": {"location": "home"}},
            {"id": 22, "name": "Away FC", "meta": {"location": "away"}},
        ],
        "scores": [
            {"description": "CURRENT", "score": {"participant": "home", "goals": 2}},
            {"description": "CURRENT", "score": {"participant": "away", "goals": 1}},
        ],
        "periods": [{"minutes": 37}],
        "events": [],
        "venue": {"name": "Test Ground"},
    }


def test_sportmonks_normalises_live_fixture_and_scores():
    row = SportmonksClient._normalise(sample_fixture())
    assert row["status"] == "1H"
    assert row["home_team"] == "Home FC"
    assert row["away_team"] == "Away FC"
    assert row["home_goals"] == 2
    assert row["away_goals"] == 1
    assert row["live_minute"] == 37
    assert row["match_key"]
    assert row["source_fixture_id"] == 987654


def test_sportmonks_maps_terminal_and_break_states():
    assert SportmonksClient._status({"name": "Half Time"}) == "HT"
    assert SportmonksClient._status({"name": "2nd Half"}) == "2H"
    assert SportmonksClient._status({"name": "Finished"}) == "FT"
    assert SportmonksClient._status({"name": "Postponed"}) == "PST"


def test_sportmonks_maps_inplay_state_to_live():
    assert SportmonksClient._status({"name": "In Progress"}) == "LIVE"
