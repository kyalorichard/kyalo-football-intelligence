import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from kfi.providers import OpenFootballClient, FootballDataClient, _build_http_session


class MultiProviderNormalizationTests(unittest.TestCase):
    def test_http_session_retries_transient_get_statuses(self):
        session = _build_http_session(retries=2)
        retry = session.get_adapter("https://").max_retries
        self.assertEqual(retry.total, 2)
        self.assertEqual(set(retry.status_forcelist), {429, 500, 502, 503, 504})
        self.assertIn("GET", retry.allowed_methods)
        self.assertTrue(retry.respect_retry_after_header)
        session.close()

    def test_openfootball_preserves_completed_score_and_date_precision(self):
        client = OpenFootballClient()
        payload = {
            "name": "Premier League 2026/27",
            "matches": [{
                "date": "2026-12-13", "time": "20:00", "team1": "Arsenal", "team2": "Chelsea",
                "round": "Matchday 16", "score": {"ft": [2, 1]},
            }],
        }
        rows = client._rows(payload, "https://example.test/2026-27/en.1.json")
        self.assertEqual(len(rows), 1)
        row = rows[0]
        self.assertEqual(row["status"], "FT")
        self.assertEqual((row["home_goals"], row["away_goals"]), (2, 1))
        self.assertEqual(row["kickoff_precision"], "local_time_timezone_unknown")
        self.assertEqual(row["kickoff_time_local"], "20:00")
        self.assertEqual(row["data_source"], "openfootball")
        self.assertIsNone(row["venue"])

    def test_default_catalogue_covers_five_recent_seasons(self):
        from unittest.mock import patch
        with patch("kfi.providers._setting", side_effect=lambda name, default="": default):
            urls = OpenFootballClient.dataset_urls()
        seasons = sorted({url.split("/")[-2] for url in urls})
        self.assertEqual(seasons, ["2022-23", "2023-24", "2024-25", "2025-26", "2026-27"])
        self.assertGreater(len(urls), 40)

    def test_catalogue_seasons_can_be_configured(self):
        from unittest.mock import patch
        def setting(name, default=""):
            return "2024-25,2025-26" if name == "OPENFOOTBALL_SEASONS" else default
        with patch("kfi.providers._setting", side_effect=setting):
            urls = OpenFootballClient.dataset_urls()
        self.assertEqual(sorted({url.split("/")[-2] for url in urls}), ["2024-25", "2025-26"])

    def test_openfootball_accepts_root_list_payload(self):
        client = OpenFootballClient()
        rows = client._rows(
            [{"date": "2026-12-14", "team1": "A", "team2": "B"}],
            "https://example.test/2026-27/en.1.json",
        )
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["league"], "en.1")
        self.assertEqual(rows[0]["status"], "NS")


    def test_openfootball_skips_malformed_records_and_preserves_valid_fixtures(self):
        client = OpenFootballClient()
        rows = client._rows({
            "name": "Premier League",
            "matches": [
                {"date": "2026-12-14", "team1": "Arsenal", "team2": "Chelsea",
                 "score": {"ft": [2, 1]}},
                None,
                {"date": "2026-12-15", "team1": "Liverpool", "team2": "Everton",
                 "score": "invalid"},
                {"date": "2026-12-16", "team1": "Brighton", "team2": "Fulham"},
            ],
        }, "https://example.test/2026-27/en.1.json")
        self.assertEqual(len(rows), 2)
        self.assertEqual(client._last_rows_report["records_received"], 4)
        self.assertEqual(client._last_rows_report["records_skipped"], 2)
        self.assertEqual(client._last_rows_report["record_errors"][0]["record_index"], 1)
        self.assertIn("must be an object", client._last_rows_report["record_errors"][0]["error_message"])
        self.assertEqual(client._last_rows_report["record_errors"][1]["record_index"], 2)
        self.assertEqual(client._last_rows_report["record_errors"][1]["error_type"], "ValueError")

    def test_openfootball_root_list_keeps_valid_rows_when_other_items_are_malformed(self):
        client = OpenFootballClient()
        rows = client._rows([
            {"date": "2026-12-14", "team1": "A", "team2": "B"},
            "malformed",
            {"date": "2026-12-15", "team1": "C", "team2": "D"},
        ], "https://example.test/2026-27/en.1.json")
        self.assertEqual(len(rows), 2)
        self.assertEqual(client._last_rows_report["records_skipped"], 1)

    def test_openfootball_treats_zero_zero_score_array_as_unplayed_placeholder(self):
        client = OpenFootballClient()
        rows = client._rows({"matches": [{
            "date": "2025-08-16", "team1": "Aston Villa FC", "team2": "Newcastle United FC",
            "score": [0, 0],
        }]}, "https://example.test/2025-26/en.1.json")
        self.assertEqual(rows[0]["status"], "NS")
        self.assertIsNone(rows[0]["home_goals"])
        self.assertIsNone(rows[0]["away_goals"])
        self.assertEqual(client._last_rows_report["records_skipped"], 0)

    def test_openfootball_accepts_nonzero_score_array_as_completed_score(self):
        client = OpenFootballClient()
        rows = client._rows({"matches": [{
            "date": "2025-08-16", "team1": "A", "team2": "B", "score": [2, 1],
        }]}, "https://example.test/2025-26/en.1.json")
        self.assertEqual(rows[0]["status"], "FT")
        self.assertEqual((rows[0]["home_goals"], rows[0]["away_goals"]), (2, 1))

    def test_openfootball_rejects_invalid_score_arrays_and_goal_values(self):
        client = OpenFootballClient()
        rows = client._rows({"matches": [
            {"date": "2025-08-16", "team1": "A", "team2": "B", "score": [1]},
            {"date": "2025-08-17", "team1": "C", "team2": "D", "score": [-1, 0]},
            {"date": "2025-08-18", "team1": "E", "team2": "F", "score": {"ft": [1, "0"]}},
        ]}, "https://example.test/2025-26/en.1.json")
        self.assertEqual(rows, [])
        self.assertEqual(client._last_rows_report["records_skipped"], 3)
        self.assertTrue(all("score" in error["error_message"] for error in client._last_rows_report["record_errors"]))

    def test_openfootball_does_not_invent_scores_for_unplayed_match(self):
        client = OpenFootballClient()
        rows = client._rows(
            {"matches": [{"date": "2026-12-14", "team1": "A", "team2": "B"}]},
            "https://example.test/2026-27/en.1.json",
        )
        self.assertEqual(rows[0]["status"], "NS")
        self.assertIsNone(rows[0]["home_goals"])
        self.assertIsNone(rows[0]["away_goals"])

    def test_football_data_normalizes_status_and_utc_kickoff(self):
        match = {
            "id": 9001, "utcDate": "2026-12-13T15:00:00Z", "status": "FINISHED",
            "competition": {"id": 2021, "code": "PL", "name": "Premier League",
                            "area": {"name": "England"}},
            "season": {"startDate": "2026-08-01"},
            "homeTeam": {"id": 10, "name": "Arsenal", "crest": "home.png"},
            "awayTeam": {"id": 20, "name": "Chelsea", "crest": "away.png"},
            "score": {"fullTime": {"home": 2, "away": 1}},
            "matchday": 16, "venue": "Emirates Stadium",
        }
        row = FootballDataClient._normalise(match)
        self.assertEqual(row["status"], "FT")
        self.assertEqual(row["date"], "2026-12-13T15:00:00Z")
        self.assertEqual(row["kickoff_precision"], "datetime")
        self.assertEqual(row["home_goals"], 2)
        self.assertEqual(row["data_source"], "football-data.org")
        self.assertEqual(row["home_logo"], "home.png")

    def test_football_data_normalizes_season_to_competition_year_range(self):
        row = FootballDataClient._normalise({
            "id": 9002, "utcDate": "2026-12-13T15:00:00Z", "status": "FINISHED",
            "competition": {"id": 2021, "code": "PL", "name": "Premier League"},
            "season": {"startDate": "2026-08-01", "endDate": "2027-05-31"},
            "homeTeam": {"id": 10, "name": "Arsenal"},
            "awayTeam": {"id": 20, "name": "Chelsea"},
            "score": {"fullTime": {"home": 2, "away": 1}},
        })
        self.assertEqual(row["season"], "2026-27")

    def test_provider_match_key_is_stable_for_same_teams_and_date(self):
        client = OpenFootballClient()
        payload = {"name": "Premier League", "matches": [{
            "date": "2026-12-13", "team1": "Arsenal", "team2": "Chelsea",
            "score": {"ft": [2, 1]},
        }]}
        openfootball_row = client._rows(payload, "https://example.test/2026-27/en.1.json")[0]
        football_data_row = FootballDataClient._normalise({
            "id": 9001, "utcDate": "2026-12-13T15:00:00Z", "status": "FINISHED",
            "competition": {"id": 2021, "code": "PL", "name": "Premier League",
                            "area": {"name": "England"}},
            "homeTeam": {"id": 10, "name": "Arsenal"},
            "awayTeam": {"id": 20, "name": "Chelsea"},
            "score": {"fullTime": {"home": 2, "away": 1}},
        })
        self.assertEqual(openfootball_row["match_key"], football_data_row["match_key"])
        self.assertEqual(openfootball_row["home_id"], football_data_row["home_id"])
        self.assertEqual(openfootball_row["away_id"], football_data_row["away_id"])
        self.assertEqual(openfootball_row["league_id"], football_data_row["league_id"])
        self.assertEqual(football_data_row["source_home_id"], 10)
        self.assertEqual(football_data_row["source_away_id"], 20)

    def test_canonical_identity_reconciles_reviewed_team_and_competition_aliases(self):
        open_row = OpenFootballClient()._rows({
            "name": "English Premier League",
            "matches": [{
                "date": "2026-12-13", "team1": "Manchester United FC",
                "team2": "Chelsea FC",
            }],
        }, "https://example.test/2026-27/en.1.json")[0]
        api_row = FootballDataClient._normalise({
            "id": 9010, "utcDate": "2026-12-13T15:00:00Z", "status": "SCHEDULED",
            "competition": {"id": 2021, "code": "PL", "name": "Premier League",
                            "area": {"name": "England"}},
            "season": {"startDate": "2026-08-01", "endDate": "2027-05-31"},
            "homeTeam": {"id": 10, "name": "Man United"},
            "awayTeam": {"id": 20, "name": "Chelsea"},
            "score": {"fullTime": {"home": None, "away": None}},
        })
        self.assertEqual(open_row["match_key"], api_row["match_key"])
        self.assertEqual(open_row["home_id"], api_row["home_id"])
        self.assertEqual(open_row["away_id"], api_row["away_id"])
        self.assertEqual(open_row["league_id"], api_row["league_id"])
        self.assertEqual(open_row["identity_version"], "kfi-identity-v1")

    def test_competition_identity_ignores_provider_season_suffix(self):
        from kfi.identity import canonical_competition_key
        self.assertEqual(
            canonical_competition_key("England", "Premier League 2026/27"),
            canonical_competition_key("England", "Premier League"),
        )
        self.assertEqual(
            canonical_competition_key("Germany", "Bundesliga 2026-27"),
            canonical_competition_key("Germany", "Bundesliga"),
        )

    def test_legacy_key_lookup_includes_reviewed_team_aliases(self):
        from kfi.identity import legacy_fixture_match_keys
        old_key = legacy_fixture_match_keys(
            "2026-12-13", "Man United", "Chelsea"
        )
        alias_key = legacy_fixture_match_keys(
            "2026-12-13", "Manchester United FC", "Chelsea FC"
        )
        self.assertTrue(old_key.intersection(alias_key))

    def test_fixture_identity_keeps_different_competitions_separate(self):
        from kfi.identity import fixture_identity_key
        first = fixture_identity_key("2026-12-13", "United FC", "City FC",
                                     "Country A", "Premier League")
        second = fixture_identity_key("2026-12-13", "United FC", "City FC",
                                      "Country B", "Cup Competition")
        self.assertNotEqual(first, second)


    def test_openfootball_records_http_404_as_missing_dataset(self):
        class NotFoundResponse:
            status_code = 404

        class NotFoundSession:
            def get(self, *args, **kwargs):
                return NotFoundResponse()

        client = OpenFootballClient(session=NotFoundSession())
        result = client._load("https://example.test/2025-26/en.1.json")
        self.assertEqual(result["_kfi_http_status"], 404)

    def test_openfootball_counts_only_successfully_parsed_datasets(self):
        from unittest.mock import patch

        client = OpenFootballClient()
        urls = [
            "https://example.test/2025-26/en.1.json",
            "https://example.test/2025-26/en.2.json",
            "https://example.test/2025-26/en.3.json",
        ]
        payload = {"name": "Premier League", "matches": [{"date": "2026-01-01", "team1": "A", "team2": "B", "score": {"ft": [1, 0]}}]}
        original_rows = client._rows

        def fake_load(url):
            if url == urls[2]:
                return {}
            return payload

        def fake_rows(data, url):
            if url == urls[1]:
                raise ValueError("invalid match structure")
            return original_rows(data, url)

        with patch.object(client, "dataset_urls", return_value=urls), \
             patch.object(client, "_load", side_effect=fake_load), \
             patch.object(client, "_rows", side_effect=fake_rows):
            rows = client.all_fixtures()

        self.assertEqual(len(rows), 1)
        self.assertEqual(client.last_report["requested_datasets"], 3)
        self.assertEqual(client.last_report["downloaded_datasets"], 2)
        self.assertEqual(client.last_report["loaded_datasets"], 1)
        self.assertEqual(client.last_report["missing_datasets"], 1)
        self.assertEqual(client.last_report["parse_failures"], 1)
        self.assertEqual(client.last_report["error_count"], 1)
        outcomes = {item["competition_code"]: item for item in client.last_report["dataset_outcomes"]}
        self.assertEqual(outcomes["en.1"]["status"], "loaded")
        self.assertEqual(outcomes["en.1"]["fixtures"], 1)
        self.assertEqual(outcomes["en.2"]["status"], "parse_failed")
        self.assertEqual(outcomes["en.3"]["status"], "missing")


if __name__ == "__main__":
    unittest.main()
