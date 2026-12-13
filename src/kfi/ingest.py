from datetime import date, timedelta
from .provider import APIFootballClient, normalize_fixture, extract_team_match_stats
from .storage import save_fixtures, save_stats


def sync_date(day: str, timezone: str = "Africa/Nairobi"):
    client = APIFootballClient()
    raw = client.fixtures(day, timezone)
    rows = [normalize_fixture(x) for x in raw]
    save_fixtures(rows)
    return len(rows)


def sync_team_history(team_ids, last: int = 10, include_stats: bool = True):
    client = APIFootballClient()
    fixtures = {}
    for team_id in set(int(x) for x in team_ids if x):
        for raw in client.team_recent_fixtures(team_id, last=last):
            row = normalize_fixture(raw)
            if row["status"] == "FT" and row["home_goals"] is not None and row["away_goals"] is not None:
                fixtures[row["fixture_id"]] = row
    save_fixtures(list(fixtures.values()))
    stat_rows = []
    if include_stats:
        for fixture_id in fixtures:
            try: stat_rows.extend(extract_team_match_stats(client, fixture_id))
            except Exception: pass  # statistics are not covered for every competition
        save_stats(stat_rows)
    return len(fixtures), len(stat_rows)
