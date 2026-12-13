from __future__ import annotations

import os
import requests


class APIFootballClient:
    """Minimal API-Football v3 client with Streamlit Secrets support."""

    source_name = "api-football"

    def __init__(self, api_key: str | None = None, base_url: str | None = None):
        secret_key = ""
        try:
            import streamlit as st
            secret_key = str(st.secrets.get("API_FOOTBALL_KEY", ""))
        except Exception:
            pass

        self.api_key = api_key or os.getenv("API_FOOTBALL_KEY", "") or secret_key
        self.base_url = (
            base_url
            or os.getenv("API_FOOTBALL_BASE_URL", "https://v3.football.api-sports.io")
        ).rstrip("/")
        if not self.api_key:
            raise ValueError(
                "API_FOOTBALL_KEY is missing. Add it to Streamlit App Settings → Secrets."
            )

        self.session = requests.Session()
        self.session.headers.update({"x-apisports-key": self.api_key})

    def get(self, endpoint: str, **params):
        response = self.session.get(
            f"{self.base_url}/{endpoint.lstrip('/')}", params=params, timeout=30
        )
        response.raise_for_status()
        payload = response.json()
        if payload.get("errors"):
            raise RuntimeError(f"API-Football error: {payload['errors']}")
        return payload.get("response", [])

    def leagues(self, season: int | None = None):
        return self.get("leagues", **({"season": season} if season else {}))

    def fixtures(self, match_date: str, timezone: str = "Africa/Nairobi"):
        return self.get("fixtures", date=match_date, timezone=timezone)

    def team_recent_fixtures(self, team_id: int, last: int = 10, season: int | None = None):
        params = {"team": team_id, "last": last}
        if season:
            params["season"] = season
        return self.get("fixtures", **params)

    def fixture_statistics(self, fixture_id: int):
        return self.get("fixtures/statistics", fixture=fixture_id)


def normalize_fixture(raw: dict) -> dict:
    teams = raw["teams"]
    goals = raw.get("goals") or {}
    league = raw["league"]
    fixture = raw["fixture"]
    return {
        "fixture_id": fixture["id"],
        "source_fixture_id": fixture["id"],
        "data_source": "api-football",
        "source_url": "https://www.api-football.com/",
        "kickoff_precision": "datetime",
        "date": fixture["date"],
        "status": fixture["status"].get("short"),
        "league_id": league["id"],
        "league": league["name"],
        "country": league.get("country"),
        "season": league.get("season"),
        "home_id": teams["home"]["id"],
        "home_team": teams["home"]["name"],
        "away_id": teams["away"]["id"],
        "away_team": teams["away"]["name"],
        "home_logo": teams["home"].get("logo"),
        "away_logo": teams["away"].get("logo"),
        "league_logo": league.get("logo"),
        "country_flag": league.get("flag"),
        "venue": (fixture.get("venue") or {}).get("name"),
        "home_goals": goals.get("home"),
        "away_goals": goals.get("away"),
    }


def extract_team_match_stats(client: APIFootballClient, fixture_id: int) -> list[dict]:
    """Extract available corners/cards; unavailable statistics remain null."""
    output = []
    for team_row in client.fixture_statistics(fixture_id):
        stats = {
            item.get("type", "").lower(): item.get("value")
            for item in team_row.get("statistics", [])
        }

        def number(key):
            value = stats.get(key)
            if value is None:
                return None
            try:
                return float(str(value).replace("%", ""))
            except (TypeError, ValueError):
                return None

        output.append({
            "fixture_id": fixture_id,
            "team_id": team_row["team"]["id"],
            "corners": number("corner kicks"),
            "yellow_cards": number("yellow cards"),
            "red_cards": number("red cards"),
            "fouls": number("fouls"),
        })
    return output
