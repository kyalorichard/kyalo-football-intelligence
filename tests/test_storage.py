import ast
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from kfi.storage import save_fixtures, _save_fixture_rows_postgres, reconcile_prediction_records
import psycopg


class FixtureStorageReconciliationTests(unittest.TestCase):
    def test_storage_deduplicates_match_keys_and_retains_sources(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "fixtures.csv"
            with patch("kfi.storage.FIXTURES", target):
                save_fixtures([{
                    "fixture_id": 101, "match_key": "same-match",
                    "data_source": "openfootball", "source_url": "openfootball.json",
                    "kickoff_precision": "local_time_timezone_unknown",
                    "date": "2026-12-13", "home_team": "Home", "away_team": "Away",
                }])
                save_fixtures([{
                    "fixture_id": 202, "match_key": "same-match",
                    "data_source": "football-data.org", "source_url": "football-data",
                    "kickoff_precision": "datetime",
                    "date": "2026-12-13T15:00:00Z", "home_team": "Home", "away_team": "Away",
                }])
                saved = pd.read_csv(target)
            self.assertEqual(len(saved), 1)
            self.assertEqual(int(saved.iloc[0]["fixture_id"]), 202)
            self.assertEqual(saved.iloc[0]["kickoff_precision"], "datetime")
            self.assertIn("openfootball", saved.iloc[0]["data_sources"])
            self.assertIn("football-data.org", saved.iloc[0]["data_sources"])


    def test_storage_upgrades_legacy_fixture_key_and_reconciles_provider_refresh(self):
        from kfi.identity import fixture_identity_key
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "fixtures.csv"
            canonical_key = fixture_identity_key(
                "2026-12-13", "Arsenal", "Chelsea", "England", "Premier League"
            )
            with patch("kfi.storage.FIXTURES", target):
                save_fixtures([{
                    "fixture_id": 101, "match_key": "legacy-date-team-key",
                    "data_source": "openfootball", "date": "2026-12-13",
                    "country": "England", "league": "Premier League",
                    "home_team": "Arsenal", "away_team": "Chelsea",
                    "status": "FT", "home_goals": 2, "away_goals": 1,
                }])
                save_fixtures([{
                    "fixture_id": 202, "match_key": canonical_key,
                    "identity_version": "kfi-identity-v1",
                    "data_source": "football-data.org", "date": "2026-12-13T15:00:00Z",
                    "country": "England", "league": "Premier League",
                    "home_team": "Arsenal", "away_team": "Chelsea",
                    "status": "NS", "home_goals": None, "away_goals": None,
                }])
                saved = pd.read_csv(target)
            self.assertEqual(len(saved), 1)
            self.assertEqual(int(saved.iloc[0]["fixture_id"]), 202)
            self.assertEqual(saved.iloc[0]["match_key"], canonical_key)
            self.assertEqual(saved.iloc[0]["status"], "FT")
            self.assertEqual(int(saved.iloc[0]["home_goals"]), 2)
            self.assertEqual(int(saved.iloc[0]["away_goals"]), 1)
            self.assertIn("openfootball", saved.iloc[0]["data_sources"])
            self.assertIn("football-data.org", saved.iloc[0]["data_sources"])

    def test_storage_reconciles_legacy_rows_across_reviewed_team_aliases(self):
        from kfi.identity import fixture_identity_key
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "fixtures.csv"
            canonical_key = fixture_identity_key(
                "2026-12-13", "Man United", "Chelsea",
                "England", "Premier League"
            )
            with patch("kfi.storage.FIXTURES", target):
                save_fixtures([{
                    "fixture_id": 301, "match_key": "legacy-alias-key",
                    "data_source": "openfootball", "date": "2026-12-13",
                    "country": "England", "league": "Premier League",
                    "home_team": "Manchester United FC", "away_team": "Chelsea FC",
                    "status": "FT", "home_goals": 1, "away_goals": 0,
                }])
                save_fixtures([{
                    "fixture_id": 302, "match_key": canonical_key,
                    "identity_version": "kfi-identity-v1",
                    "data_source": "football-data.org", "date": "2026-12-13T15:00:00Z",
                    "country": "England", "league": "Premier League",
                    "home_team": "Man United", "away_team": "Chelsea",
                    "status": "NS", "home_goals": None, "away_goals": None,
                }])
                saved = pd.read_csv(target)
            self.assertEqual(len(saved), 1)
            self.assertEqual(int(saved.iloc[0]["fixture_id"]), 302)
            self.assertEqual(saved.iloc[0]["status"], "FT")
            self.assertEqual(int(saved.iloc[0]["home_goals"]), 1)
            self.assertEqual(int(saved.iloc[0]["away_goals"]), 0)

    def test_empty_fixture_import_does_not_write(self):
        with patch("kfi.storage._write_table") as writer:
            self.assertEqual(save_fixtures([]), 0)
            writer.assert_not_called()


    def test_postgres_fixture_write_retries_transient_lock_contention(self):
        incoming = pd.DataFrame([{'fixture_id': 1}])
        with patch('kfi.storage._save_fixture_rows_postgres_once',
                   side_effect=[psycopg.errors.LockNotAvailable('busy'), 1]) as writer, \
             patch('kfi.storage.time.sleep'):
            self.assertEqual(_save_fixture_rows_postgres(incoming), 1)
        self.assertEqual(writer.call_count, 2)

    def test_storage_merge_preserves_source_provenance_from_both_providers(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "fixtures.csv"
            with patch("kfi.storage.FIXTURES", target):
                save_fixtures([{
                    "fixture_id": 101, "match_key": "same-provenance",
                    "data_source": "openfootball", "kickoff_precision": "date",
                    "date": "2026-12-13", "home_team": "Home", "away_team": "Away",
                    "_kfi_source_provenance": [{
                        "provider_id": "openfootball", "source_id": "of-1",
                        "source_payload_hash": "hash-a",
                    }],
                }])
                save_fixtures([{
                    "fixture_id": 202, "match_key": "same-provenance",
                    "data_source": "football-data.org", "kickoff_precision": "datetime",
                    "date": "2026-12-13T15:00:00Z", "home_team": "Home", "away_team": "Away",
                    "_kfi_source_provenance": [{
                        "provider_id": "football-data.org", "source_id": "fd-2",
                        "source_payload_hash": "hash-b",
                    }],
                }])
                saved = pd.read_csv(target)
            self.assertEqual(len(saved), 1)
            provenance = ast.literal_eval(saved.iloc[0]["_kfi_source_provenance"])
            self.assertEqual(
                {item["provider_id"] for item in provenance},
                {"openfootball", "football-data.org"},
            )
            self.assertEqual(
                {item["source_payload_hash"] for item in provenance},
                {"hash-a", "hash-b"},
            )

    def test_storage_merge_preserves_country_and_season_metadata(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "fixtures.csv"
            with patch("kfi.storage.FIXTURES", target):
                save_fixtures([{
                    "fixture_id": 101, "match_key": "same-meta",
                    "data_source": "openfootball", "kickoff_precision": "date",
                    "date": "2026-12-13", "status": "NS",
                    "country": "Italy", "season": "2026-27",
                    "home_team": "Home", "away_team": "Away",
                }])
                save_fixtures([{
                    "fixture_id": 202, "match_key": "same-meta",
                    "data_source": "football-data.org", "kickoff_precision": "datetime",
                    "date": "2026-12-13T15:00:00Z", "status": "NS",
                    "country": None, "season": None,
                    "home_team": "Home", "away_team": "Away",
                }])
                saved = pd.read_csv(target)
            self.assertEqual(len(saved), 1)
            self.assertEqual(saved.iloc[0]["country"], "Italy")
            self.assertEqual(saved.iloc[0]["season"], "2026-27")

    def test_storage_merge_never_regresses_completed_score(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "fixtures.csv"
            with patch("kfi.storage.FIXTURES", target):
                save_fixtures([{
                    "fixture_id": 101, "match_key": "same-result",
                    "data_source": "openfootball", "kickoff_precision": "date",
                    "date": "2026-12-13", "status": "FT",
                    "home_goals": 2, "away_goals": 1,
                    "home_team": "Home", "away_team": "Away",
                }])
                save_fixtures([{
                    "fixture_id": 202, "match_key": "same-result",
                    "data_source": "football-data.org", "kickoff_precision": "datetime",
                    "date": "2026-12-13T15:00:00Z", "status": "NS",
                    "home_goals": None, "away_goals": None,
                    "home_team": "Home", "away_team": "Away",
                }])
                saved = pd.read_csv(target)
            self.assertEqual(len(saved), 1)
            self.assertEqual(saved.iloc[0]["status"], "FT")
            self.assertEqual(int(saved.iloc[0]["home_goals"]), 2)
            self.assertEqual(int(saved.iloc[0]["away_goals"]), 1)


    def test_settlement_history_is_idempotent_and_records_corrections(self):
        ledger = pd.DataFrame([{
            "prediction_id": "pred-1", "fixture_id": 101,
            "generated_at_utc": "2026-12-01T10:00:00Z",
            "model_version": "test-model", "p_home": 0.6,
        }])
        tables = {"kfi_prediction_ledger": ledger}
        history = []

        def fake_read(path, table):
            return tables.get(table, pd.DataFrame()).copy()

        def fake_write(frame, path, table, key_columns, **kwargs):
            if table == "kfi_prediction_ledger":
                tables[table] = frame.copy()
            elif table == "kfi_settlement_history":
                history.extend(frame.to_dict(orient="records"))

        finished = pd.DataFrame([{
            "fixture_id": 101, "status": "FT",
            "home_goals": 2, "away_goals": 1,
        }])
        with patch("kfi.storage._read_table", side_effect=fake_read), \
             patch("kfi.storage._write_table", side_effect=fake_write):
            self.assertEqual(reconcile_prediction_records(finished), 1)
            self.assertEqual(len(history), 1)
            self.assertEqual(history[0]["event_type"], "settled")
            self.assertEqual(reconcile_prediction_records(finished), 0)
            self.assertEqual(len(history), 1)
            corrected = finished.copy()
            corrected.loc[0, "home_goals"] = 1
            corrected.loc[0, "away_goals"] = 1
            self.assertEqual(reconcile_prediction_records(corrected), 0)
            self.assertEqual(len(history), 2)
            self.assertEqual(history[1]["event_type"], "corrected")
            self.assertEqual(history[1]["previous_actuals"]["actual_home_goals"], 2)
            self.assertEqual(history[1]["current_actuals"]["actual_home_goals"], 1)
        current = tables["kfi_prediction_ledger"].iloc[0]
        self.assertEqual(current["settlement_status"], "corrected")
        self.assertEqual(current["actual_home_goals"], 1)
        self.assertEqual(current["actual_away_goals"], 1)


    def test_reconciliation_preserves_optional_statistics_when_provider_omits_them(self):
        ledger = pd.DataFrame([{
            "prediction_id": "pred-stats", "fixture_id": 303,
            "generated_at_utc": "2026-12-01T10:00:00Z",
            "model_version": "test-model",
            "actual_home_goals": 2, "actual_away_goals": 1,
            "actual_total_goals": 3, "actual_1x2": "Home",
            "actual_total_corners": 11, "settlement_status": "settled",
            "settled_at_utc": "2026-12-02T10:00:00Z",
        }])
        written = {}
        def fake_read(path, table):
            return ledger.copy()
        def fake_write(frame, path, table, key_columns, **kwargs):
            written[table] = frame.copy()

        refreshed = pd.DataFrame([{
            "fixture_id": 303, "status": "FT",
            "home_goals": 2, "away_goals": 1,
        }])
        with patch("kfi.storage._read_table", side_effect=fake_read), \
             patch("kfi.storage._write_table", side_effect=fake_write):
            self.assertEqual(reconcile_prediction_records(refreshed), 0)
        saved = written["kfi_prediction_ledger"].iloc[0]
        self.assertEqual(saved["actual_total_corners"], 11)
        self.assertEqual(saved["settlement_status"], "settled")

if __name__ == "__main__":
    unittest.main()
