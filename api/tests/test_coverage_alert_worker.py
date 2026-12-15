from scripts.coverage_alert_worker import build_coverage_alerts


def test_provider_critical_and_warning_states_become_alerts():
    alerts = build_coverage_alerts({
        "provider_health": [
            {
                "provider": "openfootball",
                "alert_status": "critical",
                "latest_status": "failed",
                "alert_reasons": ["latest_run_failed"],
                "latest_error": "upstream timeout",
            },
            {
                "provider": "football-data.org",
                "alert_status": "warning",
                "latest_status": "partial",
                "alert_reasons": ["latest_run_partial"],
                "latest_error": None,
            },
            {
                "provider": "api-football",
                "alert_status": "healthy",
                "latest_status": "success",
                "alert_reasons": [],
            },
        ]
    })

    assert len(alerts) == 2
    by_key = {item["alert_key"]: item for item in alerts}
    assert by_key["provider:openfootball"]["severity"] == "critical"
    assert "upstream timeout" in by_key["provider:openfootball"]["message"]
    assert by_key["provider:football-data.org"]["severity"] == "warning"


def test_historical_dataset_failures_and_missing_inventory_are_alerted():
    alerts = build_coverage_alerts({
        "catalogue_coverage": [
            {
                "season": "2024-25", "competition_code": "it.1",
                "dataset_url": "https://example.test/it.1.json",
                "status": "download_failed", "error_type": "TimeoutError",
            },
            {
                "season": "2025-26", "competition_code": "en.1",
                "dataset_url": "https://example.test/en.1.json",
                "status": "missing", "error_type": None,
            },
            {
                "season": "2025-26", "competition_code": "fr.1",
                "dataset_url": "https://example.test/fr.1.json",
                "status": "represented", "error_type": None,
            },
            {
                "season": "2025-26", "competition_code": "es.1",
                "dataset_url": "https://example.test/es.1.json",
                "status": "no_fixture_records", "error_type": None,
            },
        ]
    })

    assert len(alerts) == 2
    assert {item["severity"] for item in alerts} == {"critical", "warning"}
    assert any("TimeoutError" in item["message"] for item in alerts)


def test_alert_fingerprints_are_stable_and_change_when_issue_changes():
    base = {
        "provider_health": [{
            "provider": "openfootball", "alert_status": "critical",
            "latest_status": "failed", "alert_reasons": ["latest_run_failed"],
            "latest_error": "first error",
        }]
    }
    same_issue = {
        "provider_health": [{
            "provider": "openfootball", "alert_status": "critical",
            "latest_status": "failed", "alert_reasons": ["latest_run_failed"],
            "latest_error": "different transient detail",
        }]
    }
    changed_issue = {
        "provider_health": [{
            "provider": "openfootball", "alert_status": "warning",
            "latest_status": "partial", "alert_reasons": ["latest_run_partial"],
        }]
    }

    first = build_coverage_alerts(base)[0]
    second = build_coverage_alerts(same_issue)[0]
    third = build_coverage_alerts(changed_issue)[0]
    assert first["fingerprint"] == second["fingerprint"]
    assert first["fingerprint"] != third["fingerprint"]
