import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from kfi.ingest import sync_date, sync_fixture_catalog, get_last_catalog_report, _merge_fixture
from kfi.provider import APIFootballClient


class FakeProvider:
    source_name = "test-source"

    def fixtures(self, day, timezone):
        return [{
            "fixture_id": 123, "date": day, "status": "NS",
            "league_id": 1, "league": "Test League", "country": "Test",
            "season": "2026", "home_id": 10, "home_team": "Home",
            "away_id": 20, "away_team": "Away",
            "home_goals": None, "away_goals": None,
        }]


class IngestionOrchestrationTests(unittest.TestCase):
    def test_sync_date_uses_configured_provider_and_persists_normalized_rows(self):
        with patch("kfi.ingest.get_configured_providers", return_value=[FakeProvider()]), \
             patch("kfi.ingest.save_fixtures") as save:
            count = sync_date("2026-12-13", "UTC")
        self.assertEqual(count, 1)
        save.assert_called_once()
        self.assertEqual(save.call_args.args[0][0]["fixture_id"], 123)

    def test_duplicate_provider_records_prefer_verified_utc_time_and_keep_provenance(self):
        open_row = {
            "fixture_id": 1, "match_key": "same-match", "data_source": "openfootball",
            "source_url": "https://openfootball.example/match", "kickoff_precision": "local_time_timezone_unknown",
            "home_team": "Home", "away_team": "Away", "home_logo": None,
        }
        api_row = {
            "fixture_id": 2, "match_key": "same-match", "data_source": "football-data.org",
            "source_url": "https://football-data.example/match", "kickoff_precision": "datetime",
            "home_team": "Home", "away_team": "Away", "home_logo": "crest.png",
        }
        merged = _merge_fixture(open_row, api_row)
        self.assertEqual(merged["fixture_id"], 2)
        self.assertEqual(merged["kickoff_precision"], "datetime")
        self.assertEqual(merged["home_logo"], "crest.png")
        self.assertIn("openfootball", merged["data_sources"])
        self.assertIn("football-data.org", merged["data_sources"])



    def test_catalogue_reports_api_football_as_skipped_not_successful(self):
        class FakeCatalogueProvider:
            source_name = "openfootball"
            last_report = {}
            def all_fixtures(self):
                return [{
                    "fixture_id": 777, "date": "2026-12-13", "status": "NS",
                    "league_id": 1, "league": "Test League", "country": None,
                    "season": "2026-27", "home_id": 10, "home_team": "Home",
                    "away_id": 20, "away_team": "Away",
                    "home_goals": None, "away_goals": None,
                }]

        api_football = APIFootballClient(api_key="test-key")
        with patch("kfi.ingest.get_configured_providers",
                   return_value=[FakeCatalogueProvider(), api_football]), \\
             patch("kfi.ingest.save_fixtures", return_value=1):
            self.assertEqual(sync_fixture_catalog(), 1)
        report = get_last_catalog_report()
        api_report = next(item for item in report["providers"] if item["provider"] == "api-football")
        self.assertEqual(api_report["status"], "skipped")
        self.assertIn("not bulk catalogue", api_report["reason"])
        self.assertNotIn("api-football", report["successful_sources"])

    def test_sync_date_can_skip_catalogue_provider_after_full_catalogue_refresh(self):
        with patch("kfi.ingest.get_configured_providers", return_value=[FakeProvider()]), \\
             patch("kfi.ingest.save_fixtures") as save:
            count = sync_date("2026-12-13", "UTC", skip_sources={"test-source"})
        self.assertEqual(count, 0)
        save.assert_not_called()

    def test_sync_date_reports_error_when_all_sources_fail(self):
        class BrokenProvider(FakeProvider):
            def fixtures(self, day, timezone):
                raise RuntimeError("provider unavailable")

        with patch("kfi.ingest.get_configured_providers", return_value=[BrokenProvider()]):
            with self.assertRaisesRegex(RuntimeError, "All configured football providers failed"):
                sync_date("2026-12-13", "UTC")


    def test_sync_team_history_skips_providers_without_team_history_endpoint(self):
        from unittest.mock import patch
        from kfi import ingest

        class FakeOpenFootball:
            source_name = "openfootball"
            def historical_fixtures(self):
                raise AssertionError("Team-history action must not redownload the full catalogue.")

        with patch.object(ingest, "get_configured_providers", return_value=[FakeOpenFootball()]), \
             patch.object(ingest, "save_fixtures") as save_fixtures, \
             patch.object(ingest, "save_stats") as save_stats:
            fixture_count, stat_count = ingest.sync_team_history([1], include_stats=False)
        self.assertEqual((fixture_count, stat_count), (0, 0))
        save_fixtures.assert_not_called()
        save_stats.assert_not_called()

if __name__ == "__main__":
    unittest.main()
