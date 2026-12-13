import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from kfi.storage import save_fixtures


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


    def test_empty_fixture_import_does_not_write(self):
        with patch("kfi.storage._write_table") as writer:
            self.assertEqual(save_fixtures([]), 0)
            writer.assert_not_called()


if __name__ == "__main__":
    unittest.main()
