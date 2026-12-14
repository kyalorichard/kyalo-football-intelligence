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
