import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from kfi.operations import _redact_telemetry_error, _safe_telemetry_details


class OperationsTelemetrySafetyTests(unittest.TestCase):
    def test_details_keep_only_small_operational_fields(self):
        details = _safe_telemetry_details({
            "records_processed": 12,
            "fixtures_returned": 9,
            "duration_ms": float("nan"),
            "queued": float("inf"),
            "status": "partial",
            "api_token": "do-not-store",
            "database_url": "postgresql://user:secret@example/db",
            "raw_response": {"private": "payload"},
        })
        self.assertEqual(details, {
            "records_processed": 12,
            "fixtures_returned": 9,
            "status": "partial",
        })

    def test_error_summary_redacts_database_urls_and_bearer_tokens(self):
        error = (
            "connection failed postgresql://user:secret@example/db "
            "Bearer abc.def.ghi token=private-value"
        )
        safe = _redact_telemetry_error(error)
        self.assertNotIn("user:secret", safe)
        self.assertNotIn("abc.def.ghi", safe)
        self.assertNotIn("private-value", safe)
        self.assertIn("[redacted]", safe)

    def test_error_summary_redacts_quoted_environment_secrets(self):
        error = 'PESAPAL_CONSUMER_SECRET="merchant-secret" API_KEY=private-key SUPABASE_SERVICE_ROLE_KEY=service-secret'
        safe = _redact_telemetry_error(error)
        self.assertNotIn("merchant-secret", safe)
        self.assertNotIn("private-key", safe)
        self.assertNotIn("service-secret", safe)

    def test_error_summary_is_bounded(self):
        safe = _redact_telemetry_error("x" * 2000, 120)
        self.assertEqual(len(safe), 120)


if __name__ == "__main__":
    unittest.main()
