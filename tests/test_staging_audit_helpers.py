import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "api" / "scripts"))

from audit_staging_release import summarize_experiment_groups


class StagingAuditHelperTests(unittest.TestCase):
    def test_counts_experiments_across_multiple_markets_with_same_status(self):
        rows = [
            {"market": "target_1x2", "status": "completed", "n": 1},
            {"market": "target_btts_yes", "status": "completed", "n": 1},
            {"market": "target_over_2_5", "status": "completed", "n": 1},
        ]
        total, by_status = summarize_experiment_groups(rows)
        self.assertEqual(total, 3)
        self.assertEqual(by_status, {"completed": 3})

    def test_accumulates_distinct_statuses(self):
        rows = [
            {"market": "target_1x2", "status": "completed", "n": 2},
            {"market": "target_1x2", "status": "failed", "n": 1},
            {"market": "target_btts_yes", "status": "completed", "n": 3},
        ]
        total, by_status = summarize_experiment_groups(rows)
        self.assertEqual(total, 6)
        self.assertEqual(by_status, {"completed": 5, "failed": 1})

    def test_empty_experiment_set(self):
        self.assertEqual(summarize_experiment_groups([]), (0, {}))


if __name__ == "__main__":
    unittest.main()
