from __future__ import annotations

import unittest

from api.scripts.staging_api_smoke import run_smoke_checks, validate_staging_target


class FakeResponse:
    status_code = 200

    def __init__(self, body):
        self._body = body

    def json(self):
        return self._body


class StagingApiSmokeTests(unittest.TestCase):
    def test_target_requires_staging_and_https(self):
        with self.assertRaises(ValueError):
            validate_staging_target("production", "https://staging.example.com")
        with self.assertRaises(ValueError):
            validate_staging_target("staging", "http://staging.example.com")
        with self.assertRaises(ValueError):
            validate_staging_target("staging", "https://kyalo-football-intelligence-1.onrender.com")
        self.assertEqual(
            validate_staging_target("staging", "https://kfi-staging.example.com/"),
            "https://kfi-staging.example.com",
        )

    def test_all_read_only_contracts_pass(self):
        payloads = {
            "/health": {"status": "ok"},
            "/ready": {"status": "ready"},
            "/v1/fixtures?days=30&limit=1": {"items": []},
            "/v1/competitions": {"items": []},
            "/v1/coverage": {"summary": {}},
            "/v1/predictions?limit=1": {"items": []},
            "/v1/performance": {},
        }

        def fake_get(url, **kwargs):
            path = url.split(".com", 1)[-1]
            return FakeResponse(payloads[path])

        report = run_smoke_checks("https://kfi-staging.example.com", get=fake_get)
        self.assertEqual(report["status"], "passed")
        self.assertEqual(report["checks_passed"], report["checks_total"])
        self.assertEqual(report["scope"], "read_only_public_http_smoke_checks")

    def test_bad_contract_fails_even_with_http_200(self):
        def fake_get(url, **kwargs):
            return FakeResponse({"unexpected": True})

        report = run_smoke_checks("https://kfi-staging.example.com", get=fake_get)
        self.assertEqual(report["status"], "failed")
        self.assertEqual(report["checks_passed"], 0)


if __name__ == "__main__":
    unittest.main()
