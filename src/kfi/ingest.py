from __future__ import annotations

from datetime import date, timedelta

from .provider import normalize_fixture, extract_team_match_stats
from .providers import get_configured_providers, OpenFootballClient, FootballDataClient, APIFootballClient
from .storage import save_fixtures, save_stats


def sync_date(day: str, timezone: str = "Africa/Nairobi"):
    """Synchronise one date from every configured provider.

    Provider failures are isolated: a healthy source can still update KFI if
    another provider is temporarily unavailable.
    """
    clients = get_configured_providers()
    if not clients:
        raise RuntimeError(
            "No football data provider is configured. OpenFootball is enabled by default; "
            "add FOOTBALL_DATA_TOKEN for football-data.org or configure KFI_DATA_PROVIDERS."
        )
    combined, errors = {}, []
    successful_sources = []
    for client in clients:
        try:
            raw = client.fixtures(day, timezone)
            rows = [normalize_fixture(item) for item in raw] if isinstance(client, APIFootballClient) else raw
            for row in rows:
                combined[row["fixture_id"]] = row
            successful_sources.append(client.source_name)
        except Exception as exc:
            errors.append(f"{client.source_name}: {exc}")
    if not successful_sources:
        raise RuntimeError("All configured football providers failed: " + "; ".join(errors))
    save_fixtures(list(combined.values()))
    return len(combined)


def sync_team_history(
    team_ids,
    last: int = 10,
    include_stats: bool = True,
    max_teams: int = 8,
    max_stat_fixtures: int = 15,
):
    """Refresh available historical results without assuming every provider has stats."""
    selected_ids = sorted({int(value) for value in team_ids if value})[:max_teams]
    combined, stat_rows, errors = {}, [], []
    clients = get_configured_providers()
    if not clients:
        raise RuntimeError("No football data provider is configured.")

    for client in clients:
        try:
            if isinstance(client, APIFootballClient):
                provider_rows = {}
                for team_id in selected_ids:
                    for raw in client.team_recent_fixtures(team_id, last=last):
                        row = normalize_fixture(raw)
                        if row["status"] in {"FT", "AET", "PEN"} and row["home_goals"] is not None and row["away_goals"] is not None:
                            provider_rows[row["fixture_id"]] = row
                combined.update(provider_rows)
                if include_stats:
                    recent_ids = [
                        row["fixture_id"] for row in sorted(
                            provider_rows.values(), key=lambda item: item["date"], reverse=True
                        )
                    ][:max_stat_fixtures]
                    for fixture_id in recent_ids:
                        try:
                            stat_rows.extend(extract_team_match_stats(client, fixture_id))
                        except Exception:
                            # Missing match statistics remain missing, never zero-filled.
                            continue
            elif isinstance(client, OpenFootballClient):
                combined.update({row["fixture_id"]: row for row in client.historical_fixtures()})
            elif isinstance(client, FootballDataClient):
                end = date.today()
                start = end - timedelta(days=365)
                rows = client.historical_fixtures(start.isoformat(), end.isoformat())
                combined.update({row["fixture_id"]: row for row in rows})
        except Exception as exc:
            errors.append(f"{client.source_name}: {exc}")

    if not combined and errors:
        raise RuntimeError("Historical refresh failed: " + "; ".join(errors))
    save_fixtures(list(combined.values()))
    if stat_rows:
        save_stats(stat_rows)
    return len(combined), len(stat_rows)
