import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from kfi.ingest import sync_date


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

    def test_sync_date_reports_error_when_all_sources_fail(self):
        class BrokenProvider(FakeProvider):
            def fixtures(self, day, timezone):
                raise RuntimeError("provider unavailable")

        with patch("kfi.ingest.get_configured_providers", return_value=[BrokenProvider()]):
            with self.assertRaisesRegex(RuntimeError, "All configured football providers failed"):
                sync_date("2026-12-13", "UTC")


if __name__ == "__main__":
    unittest.main()
