from datetime import datetime, timezone

from app.main import coverage


class FakeConnection:
    def __init__(self, latest_status="success", dataset_outcomes=None):
        self.calls = 0
        self.latest_status = latest_status
        self.dataset_outcomes = dataset_outcomes or [
            {"dataset_url": "https://raw.githubusercontent.com/openfootball/football.json/master/2024-25/it.1.json", "status": "loaded", "fixtures": 40},
            {"dataset_url": "https://raw.githubusercontent.com/openfootball/football.json/master/2025-26/en.1.json", "status": "missing", "fixtures": 0},
        ]

    def execute(self, query):
        self.calls += 1
        if self.calls == 1:
            return self
        if self.calls == 2:
            return self
        if self.calls == 3:
            return self
        if self.calls == 4:
            return self
        if self.calls == 5:
            return self
        if self.calls == 6:
            return self
        if self.calls == 7:
            return self
        return self

    def fetchone(self):
        if self.calls == 6:
            return {"table_name": "kfi_provider_runs"}
        if self.calls == 8:
            return {"fixtures": 125, "missing_season": 5, "missing_country": 2,
                    "missing_competition": 1, "missing_home_team": 0,
                    "missing_away_team": 0, "missing_date": 0, "missing_source": 10}
        if self.calls == 10:
            return {"fixtures": 125, "multi_source_fixtures": 30,
                    "reconciled_multi_source": 28, "score_conflicts": 2}
        return {
            "fixtures": 125,
            "countries": 4,
            "competitions": 9,
            "seasons": 3,
            "last_database_update": datetime(2026, 12, 13, tzinfo=timezone.utc),
            "last_provider_retrieval": "2026-12-13T02:15:00+00:00",
        }

    def fetchall(self):
        if self.calls == 2:
            return [{"country": "Kenya", "fixtures": 50, "competitions": 3, "seasons": 2}]
        if self.calls == 3:
            return [{"country": "Kenya", "competition": "Premier League", "fixtures": 50,
                     "seasons": 2, "last_retrieval": "2026-12-13T02:15:00+00:00"}]
        if self.calls == 4:
            return [
                {"country": "Kenya", "competition": "Premier League", "season": "2024-25", "fixtures": 25},
                {"country": "Kenya", "competition": "Premier League", "season": "2025-26", "fixtures": 25},
            ]
        if self.calls == 5:
            return [{"source_urls": "https://raw.githubusercontent.com/openfootball/football.json/master/2024-25/it.1.json", "fixtures": 40}]
        if self.calls == 7:
            return [{"provider": "openfootball", "runs": 12, "successful_runs": 10, "partial_runs": 1, "failed_runs": 1, "last_finished_at": datetime(2026, 12, 14, tzinfo=timezone.utc), "latest_status": self.latest_status, "latest_error": "Simulated provider failure" if self.latest_status == "failed" else None,
                     "latest_details": {"dataset_outcomes": self.dataset_outcomes}}]
        if self.calls == 9:
            return [{"source": "openfootball", "fixtures": 125}]
        return []


def test_coverage_reports_only_stored_catalogue_dimensions(monkeypatch):
    import json

    urls = [
        "https://raw.githubusercontent.com/openfootball/football.json/master/2024-25/it.1.json",
        "https://raw.githubusercontent.com/openfootball/football.json/master/2025-26/en.1.json",
    ]
    monkeypatch.setenv("OPENFOOTBALL_DATASETS", json.dumps(urls))
    result = coverage(conn=FakeConnection())

    assert result["summary"]["fixtures"] == 125
    assert result["summary"]["countries"] == 4
    assert result["countries"][0]["country"] == "Kenya"
    assert result["competitions"][0]["competition"] == "Premier League"
    assert result["sources"][0] == {"source": "openfootball", "fixtures": 125}
    assert [row["season"] for row in result["season_coverage"]] == ["2024-25", "2025-26"]
    assert result["provider_health_available"] is True
    assert result["provider_health"][0]["failed_runs"] == 1
    assert result["provider_health"][0]["latest_status"] == "success"
    assert result["provider_health"][0]["freshness_status"] in {"fresh", "stale"}
    assert result["provider_health"][0]["alert_status"] in {"healthy", "warning"}
    assert "freshness_sla_hours" in result["provider_health"][0]
    assert result["missing_data"]["missing_season"] == 5
    assert result["historical_completeness"]["summary"]["expected_datasets"] == 2
    assert result["historical_completeness"]["summary"]["represented_datasets"] == 1
    assert result["reconciliation_quality"] == {
        "fixtures": 125, "multi_source_fixtures": 30,
        "reconciled_multi_source": 28, "score_conflicts": 2,
        "conflict_rate_pct": 6.67,
    }
    assert result["catalogue_coverage_summary"] == {
        "provider": "openfootball",
        "expected_datasets": 2,
        "represented_datasets": 1,
        "datasets_without_fixture_records": 1,
        "representation_pct": 50.0,
    }
    assert result["catalogue_status_counts"] == {
        "loaded": 1, "missing": 1, "empty": 0, "download_failed": 0,
        "parse_failed": 0, "represented": 0, "no_fixture_records": 0,
    }
    dataset_coverage = {row["competition_code"]: row for row in result["catalogue_coverage"]}
    assert dataset_coverage["it.1"]["fixtures"] == 40
    assert dataset_coverage["it.1"]["status"] == "loaded"
    assert dataset_coverage["it.1"]["latest_run_fixtures"] == 40
    assert dataset_coverage["en.1"]["status"] == "missing"
    assert dataset_coverage["en.1"]["latest_run_fixtures"] == 0
    assert sum(row["fixtures"] for row in result["season_coverage"]) == 50
    assert "do not represent all competitions available worldwide" in result["coverage_note"]


def test_coverage_survives_invalid_catalogue_configuration(monkeypatch):
    monkeypatch.setenv("OPENFOOTBALL_DATASETS", "{not-valid-json")
    result = coverage(conn=FakeConnection())

    assert result["catalogue_configuration_status"] == "invalid"
    assert "catalogue configuration is invalid" in result["catalogue_configuration_error"]
    assert result["catalogue_coverage"] == []
    assert result["catalogue_coverage_summary"]["expected_datasets"] == 0
    assert result["catalogue_coverage_summary"]["representation_pct"] is None



def test_coverage_flags_latest_provider_failure_as_critical(monkeypatch):
    monkeypatch.setenv("OPENFOOTBALL_DATASETS", "[]")
    monkeypatch.setenv("KFI_PROVIDER_STALE_AFTER_HOURS", "999999")
    monkeypatch.setenv("KFI_SOURCE_FRESHNESS_SLA_HOURS_JSON", "{}")
    result = coverage(conn=FakeConnection(latest_status="failed"))
    provider = result["provider_health"][0]
    assert provider["latest_status"] == "failed"
    assert provider["alert_status"] == "critical"
    assert "latest_run_failed" in provider["alert_reasons"]
    assert provider["latest_error"] == "Simulated provider failure"



def test_coverage_flags_partial_provider_run_as_warning(monkeypatch):
    monkeypatch.setenv("OPENFOOTBALL_DATASETS", "[]")
    monkeypatch.setenv("KFI_PROVIDER_STALE_AFTER_HOURS", "999999")
    monkeypatch.setenv("KFI_SOURCE_FRESHNESS_SLA_HOURS_JSON", "{}")
    result = coverage(conn=FakeConnection(latest_status="partial"))
    provider = result["provider_health"][0]

    assert provider["latest_status"] == "partial"
    assert provider["alert_status"] == "warning"
    assert "latest_run_partial" in provider["alert_reasons"]


def test_coverage_flags_stale_provider_data_as_warning(monkeypatch):
    monkeypatch.setenv("OPENFOOTBALL_DATASETS", "[]")
    monkeypatch.setenv("KFI_PROVIDER_STALE_AFTER_HOURS", "0")
    monkeypatch.setenv("KFI_SOURCE_FRESHNESS_SLA_HOURS_JSON", "{}")
    result = coverage(conn=FakeConnection(latest_status="success"))
    provider = result["provider_health"][0]

    assert provider["freshness_status"] == "stale"
    assert provider["alert_status"] == "warning"
    assert "provider_data_stale" in provider["alert_reasons"]


def test_coverage_counts_failed_historical_dataset_outcomes(monkeypatch):
    import json

    urls = [
        "https://raw.githubusercontent.com/openfootball/football.json/master/2024-25/it.1.json",
        "https://raw.githubusercontent.com/openfootball/football.json/master/2025-26/en.1.json",
    ]
    monkeypatch.setenv("OPENFOOTBALL_DATASETS", json.dumps(urls))
    monkeypatch.setenv("KFI_PROVIDER_STALE_AFTER_HOURS", "999999")
    monkeypatch.setenv("KFI_SOURCE_FRESHNESS_SLA_HOURS_JSON", "{}")
    outcomes = [
        {"dataset_url": urls[0], "status": "download_failed", "fixtures": 0, "error_type": "TimeoutError"},
        {"dataset_url": urls[1], "status": "parse_failed", "fixtures": 0, "error_type": "JSONDecodeError"},
    ]
    result = coverage(conn=FakeConnection(dataset_outcomes=outcomes))

    assert result["catalogue_status_counts"]["download_failed"] == 1
    assert result["catalogue_status_counts"]["parse_failed"] == 1
    rows = {row["competition_code"]: row for row in result["catalogue_coverage"]}
    assert rows["it.1"]["status"] == "download_failed"
    assert rows["it.1"]["error_type"] == "TimeoutError"
    assert rows["en.1"]["status"] == "parse_failed"
    assert rows["en.1"]["error_type"] == "JSONDecodeError"
