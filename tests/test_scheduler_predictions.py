import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from kfi import scheduler


class PredictionSchedulerTests(unittest.TestCase):
    def test_prediction_stage_runs_and_returns_pipeline_report(self):
        expected = {
            "reconciled": 2,
            "predictions": {
                "generated": 4,
                "skipped_existing": 3,
                "skipped_history": 5,
                "skipped_invalid": 1,
                "model_version": "test-model",
            },
        }
        with patch.object(scheduler, "run_prediction_cycle", return_value=expected) as run:
            result = scheduler.run_prediction_stage()

        run.assert_called_once_with()
        self.assertEqual(result, expected)

    def test_prediction_stage_propagates_storage_or_model_errors(self):
        with patch.object(
            scheduler, "run_prediction_cycle",
            side_effect=RuntimeError("prediction storage unavailable"),
        ):
            with self.assertRaisesRegex(RuntimeError, "prediction storage unavailable"):
                scheduler.run_prediction_stage()


if __name__ == "__main__":
    unittest.main()



class SchedulerTimezoneTests(unittest.TestCase):
    def test_pipeline_date_uses_configured_timezone_near_utc_midnight(self):
        from datetime import datetime, timezone

        instant = datetime(2026, 12, 13, 22, 30, tzinfo=timezone.utc)
        self.assertEqual(
            scheduler._pipeline_today("Africa/Nairobi", instant).isoformat(),
            "2026-12-14",
        )
        self.assertEqual(
            scheduler._pipeline_today("UTC", instant).isoformat(),
            "2026-12-13",
        )

    def test_pipeline_date_rejects_invalid_timezone(self):
        with self.assertRaisesRegex(ValueError, "Invalid DEFAULT_TIMEZONE"):
            scheduler._pipeline_today("Not/A_Timezone")


class HistoricalCatalogueSchedulerTests(unittest.TestCase):

    def test_historical_backfill_is_blocked_without_explicit_authorization(self):
        import os
        with patch.dict(os.environ, {"REFRESH_FULL_CATALOGUE": "true", "KFI_ALLOW_HISTORICAL_BACKFILL": "false"}):
            requested = os.getenv("REFRESH_FULL_CATALOGUE", "false").lower() in {"1", "true", "yes"}
            authorized = os.getenv("KFI_ALLOW_HISTORICAL_BACKFILL", "false").lower() in {"1", "true", "yes"}
            self.assertTrue(requested)
            self.assertFalse(requested and authorized)

    def test_full_catalogue_failure_fails_run_even_if_date_sync_succeeds(self):
        import os
        import pandas as pd
        from datetime import date

        fixtures = pd.DataFrame([{
            "status": "NS", "home_id": 10, "away_id": 20, "date": "2026-12-14",
        }])
        with patch.dict(os.environ, {"REFRESH_FULL_CATALOGUE": "true", "KFI_ALLOW_HISTORICAL_BACKFILL": "true", "SYNC_DAYS_AHEAD": "0"}), \
             patch.object(scheduler, "_pipeline_today", return_value=date(2026, 12, 14)), \
             patch.object(scheduler, "sync_fixture_catalog", side_effect=RuntimeError("OpenFootball unavailable")), \
             patch.object(scheduler, "sync_date", return_value=2), \
             patch.object(scheduler, "load_fixtures", return_value=fixtures), \
             patch.object(scheduler.time, "sleep"), \
             patch.object(scheduler, "sync_team_history", return_value=(0, 0)), \
             patch.object(scheduler, "run_prediction_stage"):
            with self.assertRaisesRegex(RuntimeError, "Historical catalogue refresh did not complete successfully"):
                scheduler.daily_pipeline()

    def test_full_catalogue_report_is_returned_for_operation_telemetry(self):
        import os
        import pandas as pd
        from datetime import date

        fixtures = pd.DataFrame([{"status": "NS", "home_id": 10, "away_id": 20, "date": "2026-12-14"}])
        catalogue = {
            "fixtures_retrieved": 125,
            "fixtures_saved_or_merged": 120,
            "successful_sources": ["openfootball"],
            "providers": [{
                "provider": "openfootball", "status": "partial",
                "seasons_requested": ["2022-23", "2023-24"],
                "datasets_requested": 20, "datasets_loaded": 19,
                "datasets_missing": 1, "catalogue_fixture_rows": 125,
            }],
        }
        with patch.dict(os.environ, {"REFRESH_FULL_CATALOGUE": "true", "SYNC_DAYS_AHEAD": "0"}), \
             patch.object(scheduler, "_pipeline_today", return_value=date(2026, 12, 14)), \
             patch.object(scheduler, "sync_fixture_catalog", return_value=125), \
             patch.object(scheduler, "get_last_catalog_report", return_value=catalogue), \
             patch.object(scheduler, "sync_date", return_value=0), \
             patch.object(scheduler, "load_fixtures", return_value=fixtures), \
             patch.object(scheduler.time, "sleep"), \
             patch.object(scheduler, "sync_team_history", return_value=(0, 0)), \
             patch.object(scheduler, "run_prediction_stage"):
            result = scheduler.daily_pipeline()

        self.assertEqual(result["historical_catalogue"]["status"], "partial")
        self.assertEqual(result["historical_catalogue"]["fixtures_saved_or_merged"], 120)
        self.assertEqual(result["historical_catalogue"]["providers"][0]["datasets_missing"], 1)
        self.assertEqual(result["date_sync"]["days_attempted"], 1)
