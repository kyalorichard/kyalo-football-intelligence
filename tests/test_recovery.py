import pytest

from kfi.recovery import plan_historical_recovery


def urls():
    return [
        "https://raw.githubusercontent.com/openfootball/football.json/master/2024-25/en.1.json",
        "https://raw.githubusercontent.com/openfootball/football.json/master/2024-25/de.1.json",
        "https://raw.githubusercontent.com/openfootball/football.json/master/2025-26/en.1.json",
        "https://raw.githubusercontent.com/openfootball/football.json/master/2025-26/en.1.json",
    ]


def test_recovery_plan_filters_seasons_and_competitions_deterministically():
    plan = plan_historical_recovery(
        urls(), seasons={"2024-25"}, competitions={"en.1"}
    )
    assert plan["provider"] == "openfootball"
    assert plan["mode"] == "bounded_preview"
    assert plan["requested_dataset_count"] == 3
    assert plan["selected_dataset_count"] == 1
    assert plan["seasons"] == ["2024-25"]
    assert plan["competitions"] == ["en.1"]
    assert plan["datasets"][0]["dataset_url"].endswith("/2024-25/en.1.json")


def test_recovery_plan_enforces_dataset_limit_and_reports_truncation():
    plan = plan_historical_recovery(urls(), max_datasets=1)
    assert plan["selected_dataset_count"] == 1
    assert plan["truncated"] is True


@pytest.mark.parametrize("limit", [0, -1, 251, True, 1.5])
def test_recovery_plan_rejects_unsafe_limits(limit):
    with pytest.raises(ValueError):
        plan_historical_recovery(urls(), max_datasets=limit)


@pytest.mark.parametrize("url", [
    "http://raw.githubusercontent.com/openfootball/football.json/master/2024-25/en.1.json",
    "https://example.com/openfootball/football.json/master/2024-25/en.1.json",
    "https://raw.githubusercontent.com/other/repo/master/2024-25/en.1.json",
])
def test_recovery_plan_rejects_non_catalogue_urls(url):
    with pytest.raises(ValueError):
        plan_historical_recovery([url])
