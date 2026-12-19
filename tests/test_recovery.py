import unittest

from kfi.recovery import plan_historical_recovery


def dataset_urls():
    return [
        "https://raw.githubusercontent.com/openfootball/football.json/master/2024-25/en.1.json",
        "https://raw.githubusercontent.com/openfootball/football.json/master/2024-25/de.1.json",
        "https://raw.githubusercontent.com/openfootball/football.json/master/2025-26/en.1.json",
        "https://raw.githubusercontent.com/openfootball/football.json/master/2025-26/en.1.json",
    ]


class HistoricalRecoveryPlanTests(unittest.TestCase):
    def test_filters_seasons_and_competitions_deterministically(self):
        plan = plan_historical_recovery(
            dataset_urls(), seasons={"2024-25"}, competitions={"en.1"}
        )
        self.assertEqual(plan["provider"], "openfootball")
        self.assertEqual(plan["mode"], "bounded_preview")
        self.assertEqual(plan["requested_dataset_count"], 3)
        self.assertEqual(plan["selected_dataset_count"], 1)
        self.assertEqual(plan["seasons"], ["2024-25"])
        self.assertEqual(plan["competitions"], ["en.1"])
        self.assertTrue(plan["datasets"][0]["dataset_url"].endswith("/2024-25/en.1.json"))

    def test_enforces_dataset_limit_and_reports_truncation(self):
        plan = plan_historical_recovery(dataset_urls(), max_datasets=1)
        self.assertEqual(plan["selected_dataset_count"], 1)
        self.assertTrue(plan["truncated"])

    def test_rejects_unsafe_limits(self):
        for limit in (0, -1, 251, True, 1.5):
            with self.subTest(limit=limit):
                with self.assertRaises(ValueError):
                    plan_historical_recovery(dataset_urls(), max_datasets=limit)

    def test_rejects_non_catalogue_urls(self):
        invalid_urls = [
            "http://raw.githubusercontent.com/openfootball/football.json/master/2024-25/en.1.json",
            "https://example.com/openfootball/football.json/master/2024-25/en.1.json",
            "https://raw.githubusercontent.com/other/repo/master/2024-25/en.1.json",
        ]
        for url in invalid_urls:
            with self.subTest(url=url):
                with self.assertRaises(ValueError):
                    plan_historical_recovery([url])

    def test_classifies_each_structured_provider_outcome(self):
        from kfi.recovery import classify_recovery_outcome
        url = dataset_urls()[0]
        cases = {
            "loaded": "completed", "missing": "missing", "empty": "empty",
            "download_failed": "download_failed", "parse_failed": "parse_failed",
        }
        for provider_status, expected in cases.items():
            with self.subTest(provider_status=provider_status):
                result = classify_recovery_outcome(
                    [{"dataset_url": url, "status": provider_status, "fixtures": 3,
                      "error_type": "ValueError"}], url
                )
                self.assertEqual(result["status"], expected)
        self.assertEqual(classify_recovery_outcome([], url)["status"], "failed")

    def test_rejects_ambiguous_or_unknown_dataset_outcomes(self):
        from kfi.recovery import classify_recovery_outcome
        url = dataset_urls()[0]
        duplicate = [{"dataset_url": url, "status": "loaded"}] * 2
        self.assertEqual(classify_recovery_outcome(duplicate, url)["error_type"], "OutcomeUnavailable")
        unknown = [{"dataset_url": url, "status": "unknown"}]
        self.assertEqual(classify_recovery_outcome(unknown, url)["error_type"], "UnknownDatasetOutcome")


if __name__ == "__main__":
    unittest.main()
