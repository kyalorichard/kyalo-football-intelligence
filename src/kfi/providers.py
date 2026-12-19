"""Provider adapters for KFI's multi-source football data layer.

OpenFootball is the default no-token source. football-data.org is optional and
requires FOOTBALL_DATA_TOKEN. API-Football remains available as an opt-in
adapter while its account status is resolved.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
from datetime import date
from functools import lru_cache

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from .provider import APIFootballClient, normalize_fixture, extract_team_match_stats
from .identity import (
    canonical_team_key, canonical_competition_key, fixture_identity_key,
    normalize_identity_name, stable_identity_id,
)


def _build_http_session(*, retries: int = 3, backoff_factor: float = 0.6):
    """Create a GET-only session with bounded retries for transient provider failures."""
    session = requests.Session()
    retry = Retry(
        total=retries, connect=retries, read=retries, status=retries,
        backoff_factor=backoff_factor,
        status_forcelist=(429, 500, 502, 503, 504),
        allowed_methods=frozenset({"GET"}),
        respect_retry_after_header=True,
        raise_on_status=False,
    )
    adapter = HTTPAdapter(max_retries=retry, pool_connections=16, pool_maxsize=16)
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    return session

def _setting(name: str, default: str = "") -> str:
    value = os.getenv(name)
    if value is not None:
        return value.strip()
    try:
        import streamlit as st
        return str(st.secrets.get(name, default)).strip()
    except Exception:
        return default


def _stable_id(value: str) -> int:
    return int.from_bytes(hashlib.sha256(value.encode()).digest()[:8], "big") & 0x7FFFFFFFFFFFFFFF


def _name_key(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", str(value).lower()).strip()


def _match_key(day: str, home: str, away: str, country=None, competition=None) -> str:
    return fixture_identity_key(day, home, away, country, competition)


def _canonical_competition_id(country: str | None, competition: str) -> int:
    # Preserve historical IDs for already-canonical labels; aliases converge
    # onto the same ID without changing IDs for established exact-name records.
    key = f"{normalize_identity_name(country or '')}|{canonical_competition_key(country, competition)}"
    return stable_identity_id("competition", key)


def _canonical_team_id(team: str) -> int:
    return stable_identity_id("team", canonical_team_key(team))


_OPENFOOTBALL_COUNTRIES = {
    "at": "Austria", "au": "Australia", "be": "Belgium", "de": "Germany",
    "dz": "Algeria", "eg": "Egypt", "en": "England", "es": "Spain",
    "fr": "France", "gr": "Greece", "it": "Italy", "ma": "Morocco",
    "mx": "Mexico", "nl": "Netherlands", "pt": "Portugal", "sco": "Scotland",
    "tr": "Türkiye", "uefa": "Europe",
}


class OpenFootballClient:
    """Reads OpenFootball's CC0 football.json datasets; dates have day precision."""

    source_name = "openfootball"
    base_url = "https://raw.githubusercontent.com/openfootball/football.json/master"

    def __init__(self, session=None):
        self.session = session or _build_http_session()
        self.last_report = {"requested_datasets": 0, "loaded_datasets": 0,
                            "missing_datasets": 0, "fixture_rows": 0, "errors": []}

    @staticmethod
    def dataset_urls():
        """Return the five most recent season catalogues and known competition files.

        The per-season catalogue mirrors the files currently published upstream.
        A 404 is tolerated because competition availability changes over time.
        """
        configured = _setting("OPENFOOTBALL_DATASETS")
        if configured:
            try:
                urls = json.loads(configured)
            except json.JSONDecodeError as exc:
                raise ValueError("OPENFOOTBALL_DATASETS must be a JSON array of raw dataset URLs.") from exc
            if not isinstance(urls, list) or not all(isinstance(url, str) for url in urls):
                raise ValueError("OPENFOOTBALL_DATASETS must contain only URL strings.")
            return urls

        today = date.today()
        current_start = today.year if today.month >= 7 else today.year - 1
        current_season = f"{current_start}-{str(current_start + 1)[-2:]}"
        # Default research coverage spans the five most recent seasons.
        # Operators can narrow/expand this list without editing application code.
        configured_seasons = _setting("OPENFOOTBALL_SEASONS", "2022-23,2023-24,2024-25,2025-26,2026-27")
        seasons = [item.strip() for item in configured_seasons.split(",") if item.strip()]
        if not seasons:
            seasons = [current_season]
        catalogues = {
            "2022-23": ("at.1", "de.1", "de.2", "en.1", "en.2", "es.1", "fr.1", "it.1", "nl.1", "pt.1"),
            "2023-24": ("at.1", "de.1", "de.2", "en.1", "en.2", "es.1", "fr.1", "it.1", "nl.1", "pt.1"),
            "2024-25": ("at.1", "at.2", "au.1", "be.1", "de.1", "de.2", "dz.1", "eg.1",
                        "en.1", "en.2", "en.3", "en.4", "es.1", "es.2", "fr.1", "fr.2",
                        "gr.1", "it.1", "it.2", "ma.1", "mx.1", "nl.1", "pt.1",
                        "sco.1", "tr.1", "uefa.cl"),
            "2025-26": ("at.1", "at.2", "be.1", "de.1", "de.2", "en.1", "en.2", "en.3",
                        "en.4", "es.1", "es.2", "fr.1", "fr.2", "gr.1", "it.1", "it.2",
                        "nl.1", "pt.1", "sco.1", "tr.1"),
            "2026-27": ("de.1", "en.1", "en.2", "es.1", "fr.1", "it.1", "nl.1", "pt.1"),
        }
        unknown = [season for season in seasons if season not in catalogues]
        if unknown:
            raise ValueError(
                "No default OpenFootball catalogue is configured for season(s): "
                + ", ".join(unknown)
                + ". Set OPENFOOTBALL_SEASONS or OPENFOOTBALL_DATASETS."
            )
        return [
            f"{OpenFootballClient.base_url}/{season}/{code}.json"
            for season in seasons
            for code in catalogues[season]
        ]

    @lru_cache(maxsize=32)
    def _load(self, url):
        response = self.session.get(url, timeout=(4, 10))
        if response.status_code == 404:
            return {"_kfi_http_status": 404}
        response.raise_for_status()
        payload = response.json()
        # OpenFootball normally publishes {"name": ..., "matches": [...]},
        # but tolerate mirrors that expose the match array as the root JSON value.
        if isinstance(payload, list):
            # Validate individual records in _rows; a malformed item must not
            # discard every valid fixture in an otherwise usable dataset.
            return {"name": None, "matches": payload}
        if not isinstance(payload, dict) or not isinstance(payload.get("matches"), list):
            raise ValueError(f"Unexpected OpenFootball dataset format: {url}")
        return payload

    def _rows(self, payload, url):
        if isinstance(payload, list):
            payload = {"name": None, "matches": payload}
        if not isinstance(payload, dict):
            raise ValueError(f"Unexpected OpenFootball dataset format: {url}")
        competition = payload.get("name") or url.rsplit("/", 1)[-1].replace(".json", "")
        code, season = url.rsplit("/", 1)[-1].replace(".json", ""), url.split("/")[-2]
        country = _OPENFOOTBALL_COUNTRIES.get(code.split(".", 1)[0])
        competition_id = _canonical_competition_id(country, competition)
        competition_identity = canonical_competition_key(country, competition)
        rows, record_errors = [], []
        matches = payload.get("matches", [])
        for index, match in enumerate(matches):
            try:
                if not isinstance(match, dict):
                    raise ValueError("match record must be an object, got " + type(match).__name__)
                day = str(match.get("date") or "")[:10]
                home, away = match.get("team1"), match.get("team2")
                if not day or not isinstance(home, str) or not home.strip() or not isinstance(away, str) or not away.strip():
                    raise ValueError("match record is missing a valid date, team1 or team2")
                score = match.get("score")
                hg = ag = None
                if score is None or score == {}:
                    # Unplayed fixtures may omit score or publish an empty object.
                    pass
                elif isinstance(score, dict):
                    ft = score.get("ft")
                    if ft is not None:
                        if (
                            not isinstance(ft, (list, tuple)) or len(ft) != 2
                            or any(isinstance(value, bool) or not isinstance(value, int) or value < 0
                                   for value in ft)
                        ):
                            raise ValueError("score.ft must contain exactly two non-negative integer goals")
                        hg, ag = ft
                elif isinstance(score, (list, tuple)):
                    # Some current OpenFootball files use [0, 0] as an
                    # unplayed-match placeholder. Do not misclassify it as a
                    # completed 0-0 draw; completed scores use score.ft.
                    if len(score) != 2 or any(
                        isinstance(value, bool) or not isinstance(value, int) or value < 0
                        for value in score
                    ):
                        raise ValueError("score array must contain exactly two non-negative integer goals")
                    if score != [0, 0] and tuple(score) != (0, 0):
                        hg, ag = score
                else:
                    raise ValueError("score must be an object, a two-goal array, or null")
                identity = f"openfootball|{code}|{season}|{day}|{_name_key(home)}|{_name_key(away)}"
                source_payload_hash = hashlib.sha256(
                    json.dumps(match, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")
                ).hexdigest()
                rows.append({
                    "fixture_id": _stable_id(identity), "source_fixture_id": None,
                    "source_id": f"{url}#fixture:{identity}",
                    "source_payload_hash": source_payload_hash,
                    "source_hash_basis": "provider_match_payload",
                    "source_licence_ref": "CC0-1.0",
                    "match_key": _match_key(day, home, away, country, competition),
                    "identity_version": "kfi-identity-v1",
                    "competition_identity_key": competition_identity,
                    "home_identity_key": canonical_team_key(home),
                    "away_identity_key": canonical_team_key(away),
                    "data_source": self.source_name,
                    "source_url": url, "date": day, "kickoff_time_local": match.get("time"),
                    "kickoff_timezone": None,
                    "kickoff_precision": "local_time_timezone_unknown" if match.get("time") else "date",
                    "status": "FT" if hg is not None and ag is not None else "NS",
                    "league_id": competition_id, "source_league_id": code, "league": competition,
                    "country": country, "season": season,
                    "home_id": _canonical_team_id(home), "source_home_id": None, "home_team": home,
                    "away_id": _canonical_team_id(away), "source_away_id": None, "away_team": away,
                    "home_goals": hg, "away_goals": ag, "round": match.get("round"),
                    "venue": None, "home_logo": None, "away_logo": None,
                    "league_logo": None, "country_flag": None,
                })
            except (AttributeError, KeyError, TypeError, ValueError) as exc:
                record_errors.append({"record_index": index, "error_type": type(exc).__name__,
                                      "error_message": str(exc)[:300]})
        self._last_rows_report = {
            "records_received": len(matches),
            "records_skipped": len(record_errors),
            "record_errors": record_errors[:50],
        }
        return rows

    def all_fixtures(self):
        from concurrent.futures import ThreadPoolExecutor

        rows, errors = [], []
        urls = self.dataset_urls()
        downloaded, loaded, missing = 0, 0, 0
        download_failures, parse_failures, empty_datasets = 0, 0, 0
        dataset_outcomes = []
        # Historical backfills involve dozens of small files. Fetch concurrently
        # so the expanded catalogue does not turn a refresh into a long serial wait.
        def load_one(url):
            try:
                return self._load(url), None
            except Exception as exc:
                return None, exc

        with ThreadPoolExecutor(max_workers=8) as executor:
            for url, (payload, error) in zip(urls, executor.map(load_one, urls)):
                outcome = {"dataset_url": url, "season": url.split("/")[-2],
                           "competition_code": url.rsplit("/", 1)[-1].removesuffix(".json"),
                           "fixtures": 0, "status": "pending"}
                if error is not None:
                    download_failures += 1
                    outcome.update(status="download_failed", error_type=type(error).__name__)
                    errors.append(f"download {url}: {type(error).__name__}: {error}")
                    dataset_outcomes.append(outcome)
                    continue
                if isinstance(payload, dict) and payload.get("_kfi_http_status") == 404:
                    missing += 1
                    outcome["status"] = "missing"
                    dataset_outcomes.append(outcome)
                    continue
                if not payload:
                    missing += 1
                    outcome["status"] = "missing"
                    dataset_outcomes.append(outcome)
                    continue
                downloaded += 1
                try:
                    dataset_rows = self._rows(payload, url)
                    row_report = getattr(self, "_last_rows_report", {})
                    outcome.update(row_report)
                    if row_report.get("records_skipped"):
                        errors.append(
                            "parse records " + url + ": skipped "
                            + str(row_report["records_skipped"]) + " of "
                            + str(row_report.get("records_received", 0)) + " records"
                        )
                    if not dataset_rows:
                        empty_datasets += 1
                        outcome["status"] = "empty"
                        dataset_outcomes.append(outcome)
                        continue
                    rows.extend(dataset_rows)
                    # Count as loaded only after successful parsing produced fixtures.
                    loaded += 1
                    outcome.update(status="loaded", fixtures=len(dataset_rows))
                except Exception as exc:
                    parse_failures += 1
                    outcome.update(status="parse_failed", error_type=type(exc).__name__)
                    errors.append(f"parse {url}: {type(exc).__name__}: {exc}")
                dataset_outcomes.append(outcome)
        self.last_report = {
            "requested_datasets": len(urls),
            "downloaded_datasets": downloaded,
            "loaded_datasets": loaded,
            "missing_datasets": missing,
            "download_failures": download_failures,
            "parse_failures": parse_failures,
            "empty_datasets": empty_datasets,
            "fixture_rows": len(rows),
            "records_skipped": sum(item.get("records_skipped", 0) for item in dataset_outcomes),
            "record_error_count": sum(item.get("records_skipped", 0) for item in dataset_outcomes),
            "seasons_requested": sorted({url.split("/")[-2] for url in urls}),
            "error_count": len(errors),
            "dataset_outcomes": dataset_outcomes,
            "errors": errors[:25],
        }
        if not rows:
            detail = "; ".join(errors[:5]) if errors else "All requested dataset URLs returned 404 or empty matches."
            raise RuntimeError(
                "OpenFootball returned no fixture rows "
                f"({loaded} datasets loaded, {missing} missing of {len(urls)} requested). {detail}"
            )
        return rows

    def fixtures(self, match_date: str, timezone: str = "UTC"):
        del timezone  # The source has no kickoff time or timezone.
        return [row for row in self.all_fixtures() if row["date"] == match_date]

    def historical_fixtures(self, days: int = 730):
        del days  # The configured season files determine the available history.
        return self.all_fixtures()


class FootballDataClient:
    """football-data.org v4 adapter. Free plan requires a registered token."""

    source_name = "football-data.org"
    base_url = "https://api.football-data.org/v4"

    def __init__(self, token=None, session=None):
        self.token = token or _setting("FOOTBALL_DATA_TOKEN")
        if not self.token:
            raise ValueError("FOOTBALL_DATA_TOKEN is not configured.")
        self.session = session or _build_http_session()
        self.session.headers.update({"X-Auth-Token": self.token})

    def _get_matches(self, **params):
        response = self.session.get(f"{self.base_url}/matches", params=params, timeout=(5, 20))
        response.raise_for_status()
        return response.json().get("matches", [])

    @staticmethod
    def _normalise(match):
        comp, home, away = match.get("competition") or {}, match.get("homeTeam") or {}, match.get("awayTeam") or {}
        score = (match.get("score") or {}).get("fullTime") or {}
        day = str(match.get("utcDate") or "")[:10]
        hn, an = home.get("name"), away.get("name")
        if not day or not hn or not an:
            raise ValueError("football-data.org match is missing its date or team names.")
        status = {
            "FINISHED": "FT", "IN_PLAY": "LIVE", "PAUSED": "LIVE",
            "SCHEDULED": "NS", "TIMED": "NS", "POSTPONED": "PST",
            "SUSPENDED": "SUSP", "CANCELLED": "CANC",
        }.get(match.get("status"), match.get("status"))
        code = comp.get("code") or str(comp.get("id") or "unknown")
        country = (comp.get("area") or {}).get("name")
        competition_name = comp.get("name") or code
        competition_identity = canonical_competition_key(country, competition_name)
        season_meta = match.get("season") or {}
        season_start = str(season_meta.get("startDate") or "")[:4]
        season_end = str(season_meta.get("endDate") or "")[:4]
        if season_start.isdigit() and season_end.isdigit() and season_start != season_end:
            season_label = f"{season_start}-{season_end[-2:]}"
        else:
            season_label = season_start or None
        source_payload_hash = hashlib.sha256(
            json.dumps(match, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")
        ).hexdigest()
        return {
            "fixture_id": _stable_id(f"football-data.org|{match.get('id')}|{code}"),
            "source_fixture_id": match.get("id"),
            "source_id": f"football-data.org:match:{match.get('id')}",
            "source_payload_hash": source_payload_hash,
            "source_hash_basis": "provider_match_payload",
            "source_licence_ref": "provider-terms:football-data.org",
            "match_key": _match_key(day, hn, an, country, competition_name),
            "identity_version": "kfi-identity-v1",
            "competition_identity_key": competition_identity,
            "home_identity_key": canonical_team_key(hn),
            "away_identity_key": canonical_team_key(an),
            "data_source": "football-data.org",
            "source_url": f"https://www.football-data.org/match/{match.get('id')}",
            "date": match.get("utcDate"), "kickoff_precision": "datetime", "status": status,
            "league_id": _canonical_competition_id(country, competition_name),
            "source_league_id": comp.get("id"), "league": competition_name,
            "country": country,
            "season": season_label,
            "home_id": _canonical_team_id(hn), "source_home_id": home.get("id"), "home_team": hn,
            "away_id": _canonical_team_id(an), "source_away_id": away.get("id"), "away_team": an,
            "home_goals": score.get("home"), "away_goals": score.get("away"),
            "round": match.get("matchday"), "venue": match.get("venue"),
            "home_logo": home.get("crest"), "away_logo": away.get("crest"),
            "league_logo": None, "country_flag": None,
        }

    def fixtures(self, match_date: str, timezone: str = "UTC"):
        del timezone
        return [self._normalise(m) for m in self._get_matches(dateFrom=match_date, dateTo=match_date)]

    def historical_fixtures(self, date_from: str, date_to: str):
        return [self._normalise(m) for m in self._get_matches(dateFrom=date_from, dateTo=date_to)]



class SportmonksClient:
    """Sportmonks v3 live-score adapter. The API token is read server-side only."""
    source_name = "sportmonks"
    base_url = "https://api.sportmonks.com/v3/football"

    def __init__(self, token=None, session=None):
        self.token = token or _setting("SPORTMONKS_API_TOKEN")
        if not self.token:
            raise ValueError("SPORTMONKS_API_TOKEN is not configured.")
        self.session = session or _build_http_session()
        self.session.headers.update({"Authorization": self.token, "Accept": "application/json"})

    def _get(self, endpoint, **params):
        response = self.session.get(f"{self.base_url}/{endpoint.lstrip('/')}", params=params, timeout=(5, 20))
        response.raise_for_status()
        payload = response.json()
        if not isinstance(payload, dict) or not isinstance(payload.get("data"), list):
            raise ValueError("Sportmonks returned an unexpected response structure.")
        return payload["data"]

    @staticmethod
    def _status(state):
        name = state.get("name") if isinstance(state, dict) else state
        key = re.sub(r"[^a-z0-9]+", " ", str(name or "").casefold()).strip()
        mapping = {
            "not started": "NS", "scheduled": "NS", "to be played": "NS",
            "inplay": "LIVE", "in play": "LIVE", "in progress": "LIVE", "live": "LIVE",
            "1st half": "1H", "first half": "1H", "2nd half": "2H", "second half": "2H",
            "half time": "HT", "halftime": "HT", "extra time": "ET",
            "after extra time": "AET", "penalty shootout": "PEN", "penalties": "PEN",
            "finished": "FT", "full time": "FT", "after penalties": "PEN",
            "postponed": "PST", "cancelled": "CANC", "canceled": "CANC",
            "suspended": "SUSP", "abandoned": "ABD",
        }
        return mapping.get(key, "UNK")

    @staticmethod
    def _teams(fixture):
        home = away = None
        for participant in fixture.get("participants") or []:
            location = str((participant.get("meta") or {}).get("location") or "").casefold()
            if location == "home":
                home = participant
            elif location == "away":
                away = participant
        return home, away

    @staticmethod
    def _goals(fixture):
        goals = {"home": None, "away": None}
        for item in fixture.get("scores") or []:
            description = str(item.get("description") or "").upper()
            score = item.get("score") or {}
            participant = str(score.get("participant") or item.get("participant") or "").casefold()
            value = score.get("goals", score.get("score"))
            if participant in goals and value is not None and description in {
                "CURRENT", "2ND_HALF", "1ST_HALF", "ET", "PENALTY_SHOOTOUT", ""
            }:
                try:
                    goals[participant] = int(value)
                except (TypeError, ValueError):
                    pass
        return goals["home"], goals["away"]

    @staticmethod
    def _minute(fixture):
        values = []
        for period in fixture.get("periods") or []:
            value = period.get("minutes", period.get("minute"))
            try:
                if value is not None:
                    values.append(int(value))
            except (TypeError, ValueError):
                pass
        return max(values) if values else None

    @staticmethod
    def _normalise(fixture):
        home, away = SportmonksClient._teams(fixture)
        if not home or not away:
            raise ValueError("Sportmonks fixture is missing home/away participants.")
        home_name, away_name = home.get("name"), away.get("name")
        starting_at = str(fixture.get("starting_at") or "")
        day = starting_at[:10]
        if not day or not home_name or not away_name:
            raise ValueError("Sportmonks fixture is missing kickoff date or team names.")
        league = fixture.get("league") or {}
        country_obj = league.get("country")
        country = country_obj.get("name") if isinstance(country_obj, dict) else country_obj
        league_name = league.get("name") or str(fixture.get("league_id") or "Unknown competition")
        home_goals, away_goals = SportmonksClient._goals(fixture)
        state = fixture.get("state") or {}
        identity = f"sportmonks|{fixture.get('id')}|{day}|{normalize_identity_name(home_name)}|{normalize_identity_name(away_name)}"
        return {
            "fixture_id": _stable_id(identity),
            "source_fixture_id": fixture.get("id"),
            "source_id": f"sportmonks:fixture:{fixture.get('id')}",
            "data_source": "sportmonks",
            "source_url": "https://www.sportmonks.com/football-api/",
            "source_licence_ref": "provider-terms:sportmonks",
            "kickoff_precision": "datetime",
            "date": starting_at,
            "status": SportmonksClient._status(state),
            "league_id": _stable_id(f"sportmonks:league:{fixture.get('league_id')}"),
            "source_league_id": fixture.get("league_id"),
            "league": league_name,
            "country": country,
            "season": (fixture.get("season") or {}).get("name") if isinstance(fixture.get("season"), dict) else None,
            "home_id": _stable_id(f"sportmonks:team:{home.get('id')}"),
            "source_home_id": home.get("id"),
            "home_team": home_name,
            "away_id": _stable_id(f"sportmonks:team:{away.get('id')}"),
            "source_away_id": away.get("id"),
            "away_team": away_name,
            "home_goals": home_goals,
            "away_goals": away_goals,
            "match_key": _match_key(day, home_name, away_name, country, league_name),
            "identity_version": "kfi-identity-v1",
            "competition_identity_key": canonical_competition_key(country, league_name),
            "home_identity_key": canonical_team_key(home_name),
            "away_identity_key": canonical_team_key(away_name),
            "venue": (fixture.get("venue") or {}).get("name") if isinstance(fixture.get("venue"), dict) else None,
            "live_minute": SportmonksClient._minute(fixture),
            "sportmonks_state_id": fixture.get("state_id"),
            "sportmonks_events": fixture.get("events") or [],
            "sportmonks_periods": fixture.get("periods") or [],
        }

    def live_fixtures(self):
        # The daily livescores feed includes scheduled, in-play and recently completed games.
        payload = self._get("livescores", include="participants;scores;state;periods;events;league;season;venue")
        rows, errors = [], []
        for item in payload:
            try:
                rows.append(self._normalise(item))
            except (TypeError, ValueError, AttributeError) as exc:
                errors.append(str(exc))
        self.last_report = {"fixtures_received": len(payload), "fixtures_normalised": len(rows),
                            "fixtures_skipped": len(errors), "errors": errors[:10]}
        return rows


def get_configured_providers():
    """Default to open data; paid/suspended API-Football is never called implicitly."""
    names = [x.strip().lower() for x in _setting(
        "KFI_DATA_PROVIDERS", "openfootball,football_data,sportmonks"
    ).split(",") if x.strip()]
    # A configured Sportmonks token enables live scores even when an older
    # explicit provider list was set before Sportmonks was added.
    if _setting("SPORTMONKS_API_TOKEN") and not any(
        name in {"sportmonks", "sport_monks"} for name in names
    ):
        names.append("sportmonks")
    providers = []
    for name in names:
        if name in {"openfootball", "open-football"}:
            providers.append(OpenFootballClient())
        elif name in {"football_data", "football-data", "football-data.org"}:
            token = _setting("FOOTBALL_DATA_TOKEN")
            if token:
                providers.append(FootballDataClient(token=token))
        elif name in {"api_football", "api-football", "apifootball"}:
            key = _setting("API_FOOTBALL_KEY")
            if key:
                providers.append(APIFootballClient(api_key=key))
        elif name in {"sportmonks", "sport_monks"}:
            token = _setting("SPORTMONKS_API_TOKEN")
            if token:
                providers.append(SportmonksClient(token=token))
    return providers


def configured_provider_names():
    return [provider.source_name for provider in get_configured_providers()]


def fetch_team_crest_registry(competition_seasons):
    """Fetch official team crest URLs from football-data.org for supported leagues.

    competition_seasons is an iterable of (competition_code, season_start_year).
    Returns normalized-name rows and tolerates unavailable competitions/plans.
    """
    token = _setting("FOOTBALL_DATA_TOKEN")
    if not token:
        return []
    session = requests.Session()
    session.headers.update({"X-Auth-Token": token})
    results = {}
    for code, season in sorted(set(competition_seasons)):
        try:
            response = session.get(
                f"{FootballDataClient.base_url}/competitions/{code}/teams",
                params={"season": int(season)},
                timeout=(5, 15),
            )
            response.raise_for_status()
            for team in response.json().get("teams", []):
                name, crest = team.get("name"), team.get("crest")
                if not name or not isinstance(crest, str) or not crest.startswith("https://"):
                    continue
                key = re.sub(r"[^a-z0-9]+", " ", str(name).lower()).strip()
                if key:
                    results[key] = {"Normalized key": key, "Team": name, "Logo URL": crest,
                                    "Providers": "football-data.org", "Logo records": 1}
        except Exception:
            # A competition may be outside the user's subscription tier.
            continue
    return list(results.values())
