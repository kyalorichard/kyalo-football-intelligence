import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from kfi.ingest import sync_date, sync_fixture_catalog, _merge_fixture, _validate_fixture_rows
from kfi.providers import OpenFootballClient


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


class FixtureValidationTests(unittest.TestCase):
    def test_rejects_malformed_rows_without_dropping_valid_fixtures(self):
        rows = [
            {"fixture_id": 1, "date": "2026-12-14", "home_team": "Home",
             "away_team": "Away", "home_goals": 2, "away_goals": 1},
            {"fixture_id": 2, "date": "not-a-date", "home_team": "Home",
             "away_team": "Away"},
            {"fixture_id": 3, "date": "2026-12-14", "home_team": "Home",
             "away_team": "Home"},
            {"fixture_id": 4, "date": "2026-12-14", "home_team": "Home",
             "away_team": "Away", "home_goals": 1, "away_goals": None},
            {"fixture_id": 5, "date": "2026-12-14", "home_team": "Home",
             "away_team": "Away", "home_goals": -1, "away_goals": 0},
        ]
        accepted, rejected = _validate_fixture_rows(rows)
        self.assertEqual([row["fixture_id"] for row in accepted], [1])
        self.assertEqual(
            {item["reason"] for item in rejected},
            {"invalid_fixture_date", "same_home_and_away_team",
             "incomplete_score_pair", "invalid_score_value"},
        )

    def test_fixture_validation_accepts_unplayed_and_completed_matches(self):
        accepted, rejected = _validate_fixture_rows([
            {"fixture_id": "scheduled", "date": "2026-12-14T18:00:00Z",
             "home_team": "Home", "away_team": "Away"},
            {"fixture_id": "finished", "date": "2026-12-14",
             "home_team": "Home", "away_team": "Away",
             "home_goals": 0, "away_goals": 0},
        ])
        self.assertEqual(len(accepted), 2)
        self.assertEqual(rejected, [])


class IngestionOrchestrationTests(unittest.TestCase):
    def test_catalogue_rejects_bad_rows_and_marks_provider_partial(self):
        class MixedProvider:
            source_name = "mixed-provider"
            last_report = {}
            def historical_fixtures(self, start, end):
                return [
                    {"fixture_id": 10, "date": "2026-12-14", "home_team": "Home",
                     "away_team": "Away", "status": "NS"},
                    {"fixture_id": 11, "date": "invalid", "home_team": "Home",
                     "away_team": "Away", "status": "NS"},
                ]

        with patch("kfi.ingest.get_configured_providers", return_value=[MixedProvider()]), \
             patch("kfi.ingest.save_fixtures", return_value=1) as save, \
             patch("kfi.ingest.record_provider_run") as record:
            self.assertEqual(sync_fixture_catalog(), 1)

        self.assertEqual(len(save.call_args.args[0]), 1)
        from kfi.ingest import get_last_catalog_report
        provider = get_last_catalog_report()["providers"][0]
        self.assertEqual(provider["status"], "partial")
        self.assertEqual(provider["fixtures_rejected"], 1)
        self.assertEqual(provider["rejection_reasons"], ["invalid_fixture_date"])
        self.assertEqual(record.call_args.args[2], "partial")

    def test_sync_date_uses_configured_provider_and_persists_normalized_rows(self):
        with patch("kfi.ingest.get_configured_providers", return_value=[FakeProvider()]), \
             patch("kfi.ingest.save_fixtures") as save:
            count = sync_date("2026-12-13", "UTC")
        self.assertEqual(count, 1)
        save.assert_called_once()
        saved = save.call_args.args[0][0]
        self.assertEqual(saved["fixture_id"], 123)
        provenance = saved["_kfi_source_provenance"]
        self.assertEqual(len(provenance), 1)
        self.assertEqual(provenance[0]["provider_id"], "test-source")
        self.assertEqual(provenance[0]["hash_basis"], "normalized_provider_record")
        self.assertTrue(provenance[0]["source_payload_hash"])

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

    def test_duplicate_fixture_merge_keeps_provenance_for_both_sources(self):
        first = {
            "fixture_id": 1, "match_key": "shared", "data_source": "source-a",
            "source_url": "https://a.example/match", "kickoff_precision": "date",
            "_kfi_source_provenance": [{"provider_id": "source-a", "source_id": "a1", "source_payload_hash": "a"}],
        }
        second = {
            "fixture_id": 2, "match_key": "shared", "data_source": "source-b",
            "source_url": "https://b.example/match", "kickoff_precision": "datetime",
            "_kfi_source_provenance": [{"provider_id": "source-b", "source_id": "b1", "source_payload_hash": "b"}],
        }
        merged = _merge_fixture(first, second)
        self.assertEqual({item["provider_id"] for item in merged["_kfi_source_provenance"]}, {"source-a", "source-b"})

    def test_catalogue_report_marks_provider_with_dataset_errors_as_partial(self):
        class PartialOpenFootball(OpenFootballClient):
            def __init__(self):
                self.last_report = {"errors": ["one competition file unavailable"]}
            def all_fixtures(self):
                return [{
                    "fixture_id": 456, "match_key": "partial-match",
                    "data_source": "openfootball", "date": "2026-12-13",
                    "home_team": "Home", "away_team": "Away",
                }]

        with patch("kfi.ingest.get_configured_providers", return_value=[PartialOpenFootball()]), patch("kfi.ingest.save_fixtures", return_value=1):
            self.assertEqual(sync_fixture_catalog(), 1)
        from kfi.ingest import get_last_catalog_report
        report = get_last_catalog_report()
        self.assertEqual(report["providers"][0]["status"], "partial")
        self.assertIn("one competition file unavailable", report["providers"][0]["errors"])


    def test_catalogue_report_marks_empty_dataset_as_partial(self):
        class EmptyDatasetOpenFootball(OpenFootballClient):
            def __init__(self):
                self.last_report = {
                    "requested_datasets": 3, "loaded_datasets": 2,
                    "missing_datasets": 0, "empty_datasets": 1,
                    "parse_failures": 0, "download_failures": 0,
                    "seasons_requested": ["2025-26"], "fixture_rows": 80,
                    "errors": [],
                }
            def all_fixtures(self):
                return [{
                    "fixture_id": 790, "match_key": "empty-dataset-match",
                    "data_source": "openfootball", "date": "2026-12-13",
                    "home_team": "Home", "away_team": "Away",
                }]

        with patch("kfi.ingest.get_configured_providers", return_value=[EmptyDatasetOpenFootball()]) as providers, patch("kfi.ingest.save_fixtures", return_value=1) as save, patch("kfi.ingest.record_provider_run") as record:
            self.assertEqual(sync_fixture_catalog(), 1)
        from kfi.ingest import get_last_catalog_report
        report = get_last_catalog_report()
        self.assertEqual(report["providers"][0]["status"], "partial")
        self.assertEqual(report["providers"][0]["datasets_empty"], 1)
        self.assertEqual(record.call_args.args[2], "partial")

    def test_catalogue_report_marks_missing_dataset_as_partial(self):
        class MissingDatasetOpenFootball(OpenFootballClient):
            def __init__(self):
                self.last_report = {
                    "requested_datasets": 10, "loaded_datasets": 9,
                    "missing_datasets": 1, "seasons_requested": ["2022-23", "2023-24"],
                    "fixture_rows": 120, "errors": [],
                }
            def all_fixtures(self):
                return [{
                    "fixture_id": 789, "match_key": "missing-dataset-match",
                    "data_source": "openfootball", "date": "2026-12-13",
                    "home_team": "Home", "away_team": "Away",
                }]

        with patch("kfi.ingest.get_configured_providers", return_value=[MissingDatasetOpenFootball()]), patch("kfi.ingest.save_fixtures", return_value=1), patch("kfi.ingest.record_provider_run") as record:
            self.assertEqual(sync_fixture_catalog(), 1)
        from kfi.ingest import get_last_catalog_report
        report = get_last_catalog_report()
        self.assertEqual(report["providers"][0]["status"], "partial")
        self.assertEqual(report["providers"][0]["datasets_missing"], 1)
        self.assertEqual(report["providers"][0]["seasons_requested"], ["2022-23", "2023-24"])
        self.assertEqual(record.call_args.args[2], "partial")
        self.assertEqual(record.call_args.args[7]["fixture_rows"], 120)

    def test_sync_date_can_skip_catalogue_provider_after_full_refresh(self):
        class OpenFootballOnly:
            source_name = "openfootball"
            def fixtures(self, day, timezone):
                raise AssertionError("Catalogue source should not be downloaded again")

        with patch("kfi.ingest.get_configured_providers", return_value=[OpenFootballOnly()]), \
             patch("kfi.ingest.save_fixtures") as save:
            count = sync_date("2026-12-13", "UTC", skip_sources={"openfootball"})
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

    def test_merge_fills_missing_country_and_season_from_refresh(self):
        existing = {
            "fixture_id": 1, "match_key": "same", "data_source": "openfootball",
            "kickoff_precision": "date", "country": None, "season": None,
            "league": "Italian Serie A", "status": "NS",
            "home_goals": None, "away_goals": None,
        }
        incoming = {
            "fixture_id": 2, "match_key": "same", "data_source": "football-data.org",
            "kickoff_precision": "datetime", "country": "Italy", "season": "2026-27",
            "league": "Italian Serie A", "status": "NS",
            "home_goals": None, "away_goals": None,
        }
        merged = _merge_fixture(existing, incoming)
        self.assertEqual(merged["country"], "Italy")
        self.assertEqual(merged["season"], "2026-27")
        self.assertEqual(merged["kickoff_precision"], "datetime")

    def test_merge_does_not_regress_completed_score_to_scheduled(self):
        completed = {
            "fixture_id": 1, "match_key": "same", "data_source": "provider-a",
            "kickoff_precision": "date", "status": "FT",
            "home_goals": 2, "away_goals": 1,
        }
        scheduled = {
            "fixture_id": 2, "match_key": "same", "data_source": "provider-b",
            "kickoff_precision": "datetime", "status": "NS",
            "home_goals": None, "away_goals": None,
        }
        merged = _merge_fixture(completed, scheduled)
        self.assertEqual(merged["status"], "FT")
        self.assertEqual(merged["home_goals"], 2)
        self.assertEqual(merged["away_goals"], 1)

    def test_merge_accepts_new_completed_score(self):
        scheduled = {
            "fixture_id": 1, "match_key": "same", "data_source": "provider-a",
            "kickoff_precision": "date", "status": "NS",
            "home_goals": None, "away_goals": None,
        }
        completed = {
            "fixture_id": 2, "match_key": "same", "data_source": "provider-b",
            "kickoff_precision": "datetime", "status": "FT",
            "home_goals": 3, "away_goals": 0,
        }
        merged = _merge_fixture(scheduled, completed)
        self.assertEqual(merged["status"], "FT")
        self.assertEqual(merged["home_goals"], 3)
        self.assertEqual(merged["away_goals"], 0)

    def test_cross_provider_score_disagreement_is_flagged_without_erasing_evidence(self):
        first = {
            "fixture_id": 101, "match_key": "same-score-conflict",
            "data_source": "provider-a", "source_id": "provider-a:101",
            "source_payload_hash": "hash-a", "status": "FT",
            "home_goals": 2, "away_goals": 1,
            "kickoff_precision": "datetime",
        }
        second = {
            "fixture_id": 202, "match_key": "same-score-conflict",
            "data_source": "provider-b", "source_id": "provider-b:202",
            "source_payload_hash": "hash-b", "status": "FT",
            "home_goals": 1, "away_goals": 1,
            "kickoff_precision": "datetime",
        }
        merged = _merge_fixture(first, second)
        self.assertEqual(merged["reconciliation_status"], "score_conflict")
        self.assertEqual(merged["reconciliation_source_count"], 2)
        self.assertEqual(len(merged["_kfi_reconciliation_evidence"]), 2)
        self.assertEqual(
            merged["reconciliation_conflicts"][0]["type"],
            "completed_score_mismatch",
        )
        self.assertEqual(
            merged["reconciliation_conflicts"][0]["observed_scores"],
            [{"home_goals": 1, "away_goals": 1}, {"home_goals": 2, "away_goals": 1}],
        )

    def test_cross_provider_matching_completed_scores_are_reconciled(self):
        first = {
            "fixture_id": 101, "match_key": "same-score",
            "data_source": "provider-a", "source_id": "provider-a:101",
            "source_payload_hash": "hash-a", "status": "FT",
            "home_goals": 2, "away_goals": 1,
        }
        second = {
            "fixture_id": 202, "match_key": "same-score",
            "data_source": "provider-b", "source_id": "provider-b:202",
            "source_payload_hash": "hash-b", "status": "FT",
            "home_goals": 2, "away_goals": 1,
        }
        merged = _merge_fixture(first, second)
        self.assertEqual(merged["reconciliation_status"], "reconciled")
        self.assertEqual(merged["reconciliation_source_count"], 2)
        self.assertEqual(merged["reconciliation_conflicts"], [])


if __name__ == "__main__":
    unittest.main()


