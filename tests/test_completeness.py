import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from kfi.completeness import build_historical_completeness


class HistoricalCompletenessTests(unittest.TestCase):
    def test_season_matrix_separates_expected_and_represented_datasets(self):
        result = build_historical_completeness([
            {"season": "2024-25", "competition_code": "it.1", "status": "loaded", "fixtures": 40},
            {"season": "2024-25", "competition_code": "en.1", "status": "missing", "fixtures": 0},
            {"season": "2025-26", "competition_code": "en.1", "status": "loaded", "fixtures": 50},
        ])
        self.assertEqual(result["summary"]["expected_datasets"], 3)
        self.assertEqual(result["summary"]["represented_datasets"], 2)
        self.assertEqual(result["summary"]["representation_pct"], 66.7)
        self.assertEqual(result["summary"]["seasons_complete"], 1)
        self.assertEqual(result["summary"]["seasons_partial"], 1)
        seasons = {row["season"]: row for row in result["seasons"]}
        self.assertEqual(seasons["2024-25"]["status"], "partial")
        self.assertEqual(seasons["2024-25"]["missing"], 1)
        self.assertEqual(seasons["2025-26"]["status"], "complete")
        self.assertEqual(seasons["2025-26"]["stored_fixtures"], 50)

    def test_empty_and_failed_datasets_are_not_counted_as_represented(self):
        result = build_historical_completeness([
            {"season": "2023-24", "competition_code": "fr.1", "status": "empty", "fixtures": 0},
            {"season": "2023-24", "competition_code": "de.1", "status": "download_failed", "fixtures": 0},
            {"season": "2023-24", "competition_code": "it.1", "status": "parse_failed", "fixtures": 0},
        ])
        season = result["seasons"][0]
        self.assertEqual(season["status"], "no_records")
        self.assertEqual(season["empty"], 1)
        self.assertEqual(season["download_failed"], 1)
        self.assertEqual(season["parse_failed"], 1)
        self.assertEqual(result["summary"]["represented_datasets"], 0)

    def test_empty_inventory_returns_null_percentages(self):
        result = build_historical_completeness([])
        self.assertEqual(result["summary"]["expected_datasets"], 0)
        self.assertIsNone(result["summary"]["representation_pct"])
        self.assertEqual(result["seasons"], [])


if __name__ == "__main__":
    unittest.main()
