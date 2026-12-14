"""Bounded, deterministic planning for OpenFootball historical recovery."""
from __future__ import annotations

from urllib.parse import urlsplit


def _dataset_identity(url: str) -> tuple[str, str]:
    parsed = urlsplit(str(url))
    parts = [part for part in parsed.path.split("/") if part]
    if (
        parsed.scheme != "https"
        or parsed.hostname != "raw.githubusercontent.com"
        or len(parts) != 5
        or parts[0] != "openfootball"
        or parts[1] != "football.json"
        or parts[2] != "master"
        or not parts[4].endswith(".json")
    ):
        raise ValueError(f"Unsupported historical dataset URL: {url}")
    season = parts[3]
    competition = parts[4][:-5]
    if not season or not competition or "/" in season or "/" in competition:
        raise ValueError(f"Invalid historical dataset identity: {url}")
    return season, competition


def plan_historical_recovery(
    dataset_urls: list[str],
    *,
    seasons: set[str] | None = None,
    competitions: set[str] | None = None,
    max_datasets: int = 100,
) -> dict:
    """Return a deterministic, bounded recovery plan without performing I/O."""
    if not isinstance(max_datasets, int) or isinstance(max_datasets, bool) or not 1 <= max_datasets <= 250:
        raise ValueError("max_datasets must be an integer between 1 and 250.")
    if not isinstance(dataset_urls, list):
        raise ValueError("dataset_urls must be a list.")
    unique = sorted(set(str(url).strip() for url in dataset_urls if str(url).strip()))
    selected = []
    for url in unique:
        season, competition = _dataset_identity(url)
        if seasons and season not in seasons:
            continue
        if competitions and competition not in competitions:
            continue
        selected.append({
            "season": season,
            "competition_code": competition,
            "dataset_url": url,
        })
    selected = selected[:max_datasets]
    return {
        "provider": "openfootball",
        "mode": "bounded_preview",
        "requested_dataset_count": len(unique),
        "selected_dataset_count": len(selected),
        "limit": max_datasets,
        "truncated": len(selected) < sum(
            1 for url in unique
            if (not seasons or _dataset_identity(url)[0] in seasons)
            and (not competitions or _dataset_identity(url)[1] in competitions)
        ),
        "seasons": sorted({item["season"] for item in selected}),
        "competitions": sorted({item["competition_code"] for item in selected}),
        "datasets": selected,
    }


_RECOVERY_OUTCOMES = {"loaded": "completed", "missing": "missing", "empty": "empty", "download_failed": "download_failed", "parse_failed": "parse_failed"}


def classify_recovery_outcome(dataset_outcomes: list[dict], dataset_url: str) -> dict:
    """Resolve one dataset checkpoint from provider-reported structured outcomes."""
    matches = [item for item in dataset_outcomes if isinstance(item, dict) and item.get("dataset_url") == dataset_url]
    if len(matches) != 1:
        return {"status": "failed", "error_type": "OutcomeUnavailable",
                "error_message": "Provider did not report exactly one outcome for this dataset."}
    item = matches[0]
    provider_status = item.get("status")
    if provider_status not in _RECOVERY_OUTCOMES:
        return {"status": "failed", "error_type": "UnknownDatasetOutcome",
                "error_message": f"Unsupported provider dataset outcome: {provider_status!r}"}
    status = _RECOVERY_OUTCOMES[provider_status]
    error_type = item.get("error_type")
    error_message = item.get("error_message") or item.get("error")
    if status in {"download_failed", "parse_failed"}:
        error_message = str(error_message or provider_status)[:500]
    else:
        error_type = error_message = None
    return {"status": status, "fixtures_imported": int(item.get("fixtures") or 0),
            "error_type": str(error_type)[:100] if error_type else None,
            "error_message": str(error_message)[:500] if error_message else None}
