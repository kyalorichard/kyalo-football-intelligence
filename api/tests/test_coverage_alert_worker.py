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

    assert len(alerts) == 3
    assert {item["severity"] for item in alerts} == {"critical", "warning"}
    assert any("TimeoutError" in item["message"] for item in alerts)
    assert any("no_fixture_records" in item["message"] for item in alerts)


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



class DispatchFakeConnection:
    def __init__(self, admins=None, prior=None):
        self.admins = admins or []
        self.prior = prior or []
        self.current_query = ""
        self.calls = []
        self.committed = False

    def execute(self, query, params=None):
        self.current_query = query
        self.calls.append((query, params))
        return self

    def fetchone(self):
        return {"episode_id": "episode-test-001"}

    def fetchall(self):
        if "FROM kfi_admin_users" in self.current_query:
            return self.admins
        if "FROM kfi_coverage_alert_state" in self.current_query:
            return self.prior
        return []

    def commit(self):
        self.committed = True


def test_dispatch_queues_in_app_and_opted_in_email_for_active_ops_admins():
    from scripts.coverage_alert_worker import dispatch_coverage_alerts

    conn = DispatchFakeConnection(admins=[
        {"user_id": "admin-1", "in_app_enabled": True, "email_enabled": True},
        {"user_id": "admin-2", "in_app_enabled": False, "email_enabled": False},
    ])
    result = dispatch_coverage_alerts(conn, {
        "provider_health": [{
            "provider": "openfootball", "alert_status": "critical",
            "latest_status": "failed", "alert_reasons": ["latest_run_failed"],
            "latest_error": "connection timeout",
        }]
    })

    statements = [query for query, _ in conn.calls]
    assert result["new_alerts"] == 1
    assert result["admin_notifications_queued"] == 2
    assert sum("INSERT INTO kfi_notifications" in q for q in statements) == 1
    assert sum("INSERT INTO kfi_email_outbox" in q for q in statements) == 1
    assert conn.committed is True


def test_dispatch_does_not_queue_email_without_explicit_email_opt_in():
    from scripts.coverage_alert_worker import dispatch_coverage_alerts

    conn = DispatchFakeConnection(admins=[
        {"user_id": "admin-1", "in_app_enabled": True, "email_enabled": False},
    ])
    result = dispatch_coverage_alerts(conn, {
        "catalogue_coverage": [{
            "season": "2024-25", "competition_code": "it.1",
            "dataset_url": "https://example.test/it.1.json",
            "status": "parse_failed", "error_type": "JSONDecodeError",
        }]
    })

    statements = [query for query, _ in conn.calls]
    assert result["admin_notifications_queued"] == 1
    assert any("INSERT INTO kfi_notifications" in q for q in statements)
    assert not any("INSERT INTO kfi_email_outbox" in q for q in statements)


def test_dispatch_queues_recovery_notice_when_previous_alert_disappears():
    from scripts.coverage_alert_worker import dispatch_coverage_alerts

    prior = [{
        "alert_key": "provider:openfootball",
        "fingerprint": "a1b2c3",
        "episode_id": "episode-test-001",
        "severity": "critical",
        "title": "Provider openfootball: CRITICAL health alert",
        "message": "openfootball reported failed; latest_run_failed.",
        "href": "/coverage",
        "last_notified_at": "2026-12-14T00:00:00+00:00",
    }]
    conn = DispatchFakeConnection(
        admins=[{"user_id": "admin-1", "in_app_enabled": True, "email_enabled": False}],
        prior=prior,
    )
    result = dispatch_coverage_alerts(conn, {"provider_health": []})

    statements = [query for query, _ in conn.calls]
    notification_call = next(params for query, params in conn.calls if "INSERT INTO kfi_notifications" in query)
    assert result["recovered_alerts"] == 1
    assert "coverage-recovered:" in notification_call[-1]
    assert any("SET resolved_at=NOW()" in q for q in statements)
