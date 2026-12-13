from __future__ import annotations

from .provider import APIFootballClient, normalize_fixture, extract_team_match_stats
from .storage import save_fixtures, save_stats


def sync_date(day: str, timezone: str = "Africa/Nairobi"):
    """Fetch all fixtures returned by the provider for a calendar date."""
    client = APIFootballClient()
    raw = client.fixtures(day, timezone)
    rows = [normalize_fixture(item) for item in raw]
    save_fixtures(rows)
    return len(rows)


def sync_team_history(
    team_ids,
    last: int = 10,
    include_stats: bool = True,
    max_teams: int = 8,
    max_stat_fixtures: int = 15,
):
    """Quota-conscious history refresh.

    Limits team history requests and per-fixture statistics calls so a single
    dashboard action does not unexpectedly exhaust a low-quota API plan.
    """
    client = APIFootballClient()
    selected_ids = sorted({int(value) for value in team_ids if value})[:max_teams]
    fixtures = {}
    for team_id in selected_ids:
        for raw in client.team_recent_fixtures(team_id, last=last):
            row = normalize_fixture(raw)
            if (
                row["status"] in {"FT", "AET", "PEN"}
                and row["home_goals"] is not None
                and row["away_goals"] is not None
            ):
                fixtures[row["fixture_id"]] = row

    save_fixtures(list(fixtures.values()))
    stat_rows = []
    if include_stats:
        # Recent fixtures first; unavailable statistics remain missing, not zero.
        recent_ids = [
            row["fixture_id"]
            for row in sorted(fixtures.values(), key=lambda item: item["date"], reverse=True)
        ][:max_stat_fixtures]
        for fixture_id in recent_ids:
            try:
                stat_rows.extend(extract_team_match_stats(client, fixture_id))
            except Exception:
                # Coverage is competition/fixture-specific; retain the raw match
                # record and do not fabricate statistics.
                continue
        save_stats(stat_rows)
    return len(fixtures), len(stat_rows)
