"""Pure aggregation helpers for historical catalogue completeness."""
from __future__ import annotations

DATASET_OUTCOMES = ("loaded", "missing", "empty", "download_failed", "parse_failed")


def build_historical_completeness(catalogue_coverage: list[dict]) -> dict:
    """Aggregate configured datasets into season-level completeness evidence."""
    seasons: dict[str, dict] = {}
    for dataset in catalogue_coverage or []:
        season = str(dataset.get("season") or "Unspecified")
        item = seasons.setdefault(season, {
            "season": season, "expected_datasets": 0, "represented_datasets": 0,
            "stored_fixtures": 0, **{key: 0 for key in DATASET_OUTCOMES},
            "datasets": [],
        })
        status = str(dataset.get("status") or "no_fixture_records")
        stored = int(dataset.get("fixtures") or 0)
        item["expected_datasets"] += 1
        item["stored_fixtures"] += stored
        if stored > 0:
            item["represented_datasets"] += 1
        if status in DATASET_OUTCOMES:
            item[status] += 1
        item["datasets"].append({
            "competition_code": dataset.get("competition_code"),
            "status": status,
            "stored_fixtures": stored,
            "latest_run_fixtures": dataset.get("latest_run_fixtures"),
            "error_type": dataset.get("error_type"),
        })

    rows = []
    for season in sorted(seasons):
        item = seasons[season]
        expected = item["expected_datasets"]
        item["representation_pct"] = round(100 * item["represented_datasets"] / expected, 1) if expected else None
        item["status"] = (
            "complete" if expected and item["represented_datasets"] == expected
            else "partial" if item["represented_datasets"] > 0
            else "no_records"
        )
        item["datasets"].sort(key=lambda row: str(row.get("competition_code") or ""))
        rows.append(item)

    expected_total = sum(row["expected_datasets"] for row in rows)
    represented_total = sum(row["represented_datasets"] for row in rows)
    return {
        "seasons": rows,
        "summary": {
            "expected_datasets": expected_total,
            "represented_datasets": represented_total,
            "unrepresented_datasets": expected_total - represented_total,
            "representation_pct": round(100 * represented_total / expected_total, 1) if expected_total else None,
            "seasons_complete": sum(row["status"] == "complete" for row in rows),
            "seasons_partial": sum(row["status"] == "partial" for row in rows),
            "seasons_without_records": sum(row["status"] == "no_records" for row in rows),
        },
        "note": (
            "Completeness is measured against the configured OpenFootball dataset inventory, "
            "not every competition worldwide. A represented dataset has at least one stored fixture; "
            "this does not prove that every fixture or round in that dataset was imported."
        ),
    }
