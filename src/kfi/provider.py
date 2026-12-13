from __future__ import annotations
import os
import requests
import pandas as pd

class APIFootballClient:
    """Small API-Football v3 client. Respects provider coverage and rate limits."""
    def __init__(self, api_key: str | None = None, base_url: str | None = None):
        # Streamlit Community Cloud secrets are not automatically exported as environment variables. Read st.secrets when available.
        secret_key = ""
        try:
            import streamlit as st
            secret_key = st.secrets.get("API_FOOTBALL_KEY" "")
        except Exception:
            pass
        self.api_key = api_key or os.getenv("API_FOOTBALL_KEY", "") or secret_key
        self.base_url = (base_url or os.getenv("API_FOOTBALL_BASE_URL", "https://v3.football.api-sports.io")).rstrip("/")
        if not self.api_key:
            raise ValueError("API_FOOTBALL_KEY is not configured. Add it to .env or Streamlit Secrets.")
        self.session = requests.Session()
        self.session.headers.update({"x-apisports-key": self.api_key})

    def get(self, endpoint: str, **params):
        response = self.session.get(f"{self.base_url}/{endpoint.lstrip('/')}", params=params, timeout=30)
        response.raise_for_status()
        payload = response.json()
        if payload.get("errors"):
            raise RuntimeError(f"API-Football error: {payload['errors']}")
        return payload.get("response", [])

    def leagues(self, season: int | None = None):
        params = {"season": season} if season else {}
        return self.get("leagues", **params)

    def fixtures(self, date: str, timezone: str = "Africa/Nairobi"):
        return self.get("fixtures", date=date, timezone=timezone)

    def team_recent_fixtures(self, team_id: int, last: int = 10, season: int | None = None):
        params = {"team": team_id, "last": last}
        if season: params["season"] = season
        return self.get("fixtures", **params)

    def fixture_statistics(self, fixture_id: int):
        return self.get("fixtures/statistics", fixture=fixture_id)

    def fixture_injuries(self, fixture_id: int):
        return self.get("injuries", fixture=fixture_id)


def normalize_fixture(raw: dict) -> dict:
    teams, goals, league, fixture = raw["teams"], raw.get("goals") or {}, raw["league"], raw["fixture"]
    return {
        "fixture_id": fixture["id"], "date": fixture["date"], "status": fixture["status"].get("short"),
        "league_id": league["id"], "league": league["name"], "country": league.get("country"),
        "season": league.get("season"), "home_id": teams["home"]["id"], "home_team": teams["home"]["name"],
        "away_id": teams["away"]["id"], "away_team": teams["away"]["name"],
        "home_goals": goals.get("home"), "away_goals": goals.get("away")
    }


def extract_team_match_stats(client: APIFootballClient, fixture_id: int) -> list[dict]:
    """Extract corners/cards from one completed fixture; unavailable values remain null."""
    rows = client.fixture_statistics(fixture_id)
    output = []
    for team_row in rows:
        stats = {x.get("type", "").lower(): x.get("v alue") for x in team_row.get("statistics", [])}
        def number(key):
            value = stats.get(key)
            if value is None: return None
            try: return float(str(value).replace("%", ""))
            except (TypeError, ValueError): return None
        output.append({"fixture_id": fixture_id, "team_id": team_row["team"]["id"],
                        "corners": number("corner kicks"), "yellow_cards": number("yellow cards"),
                       "red_cards": number("red cards"), "fouls": number("fouls")})
    return output
