from __future__ import annotations

from datetime import date, datetime, timedelta, timezone as dt_timezone

from .provider import normalize_fixture, extract_team_match_stats
from .providers import get_configured_providers, OpenFootballClient, FootballDataClient, APIFootballClient, SportmonksClient
from .storage import save_fixtures, save_stats
from .operations import record_provider_run
import time
import uuid
import hashlib
import json

_LAST_CATALOG_REPORT = {}


def get_last_catalog_report():
    """Return per-provider diagnostics from the most recent catalogue import."""
    return dict(_LAST_CATALOG_REPORT)


def _validate_fixture_rows(rows):
    """Reject malformed provider rows before they can overwrite trusted catalogue data."""
    accepted, rejected = [], []
    for index, row in enumerate(rows):
        reason = None
        if not isinstance(row, dict):
            rejected.append({"row": index, "reason": "invalid_row_type"})
            continue
        fixture_id = row.get("fixture_id")
        if fixture_id is None or str(fixture_id).strip().lower() in {"", "nan", "none"}:
            reason = "missing_fixture_id"
        elif not row.get("date"):
            reason = "missing_fixture_date"
        else:
            try:
                date.fromisoformat(str(row["date"])[:10])
            except (TypeError, ValueError):
                reason = "invalid_fixture_date"

        home = str(row.get("home_team") or "").strip()
        away = str(row.get("away_team") or "").strip()
        if reason is None and (not home or not away):
            reason = "missing_team_name"
        if reason is None and home.casefold() == away.casefold():
            reason = "same_home_and_away_team"

        home_goals, away_goals = row.get("home_goals"), row.get("away_goals")
        if reason is None and ((home_goals is None) != (away_goals is None)):
            reason = "incomplete_score_pair"
        if reason is None and home_goals is not None:
            for value in (home_goals, away_goals):
                try:
                    numeric = float(value)
                    if not numeric.is_integer() or numeric < 0:
                        raise ValueError
                except (TypeError, ValueError, OverflowError):
                    reason = "invalid_score_value"
                    break

        if reason:
            rejected.append({"row": index, "reason": reason})
        else:
            accepted.append(row)
    return accepted, rejected


def _precision_rank(row):
    return {
        "datetime": 3,
        "local_time_timezone_unknown": 2,
        "date": 1,
    }.get(row.get("kickoff_precision"), 0)


def _merge_fixture(existing, incoming):
    """Merge complementary provider metadata without regressing known results."""
    preferred, secondary = (
        (incoming, existing) if _precision_rank(incoming) > _precision_rank(existing)
        else (existing, incoming)
    )
    merged = dict(preferred)

    # Prefer non-empty descriptive metadata from either provider. In particular,
    # an older row with a date-only kickoff must not erase country/season details
    # supplied by a later catalogue refresh.
    for field in (
        "country", "season", "league", "round", "venue", "kickoff_time_local",
        "kickoff_timezone", "home_logo", "away_logo", "league_logo", "country_flag",
        "identity_version", "competition_identity_key", "home_identity_key", "away_identity_key",
    ):
        if merged.get(field) in (None, "") and secondary.get(field) not in (None, ""):
            merged[field] = secondary[field]

    completed = {"FT", "AET", "PEN"}
    existing_finished = str(existing.get("status") or "").upper() in completed
    incoming_finished = str(incoming.get("status") or "").upper() in completed
    existing_has_score = existing.get("home_goals") is not None and existing.get("away_goals") is not None
    incoming_has_score = incoming.get("home_goals") is not None and incoming.get("away_goals") is not None

    # A scheduled/empty provider response must never roll back a completed result.
    if existing_finished and existing_has_score and not (incoming_finished and incoming_has_score):
        merged["status"] = existing["status"]
        merged["home_goals"] = existing["home_goals"]
        merged["away_goals"] = existing["away_goals"]
    elif incoming_finished and incoming_has_score:
        merged["status"] = incoming["status"]
        merged["home_goals"] = incoming["home_goals"]
        merged["away_goals"] = incoming["away_goals"]
    elif str(incoming.get("status") or "").upper() in {"LIVE", "1H", "2H", "HT", "ET", "P"}:
        merged["status"] = incoming["status"]
        for field in ("home_goals", "away_goals"):
            if incoming.get(field) is not None:
                merged[field] = incoming[field]
    elif str(existing.get("status") or "").upper() in {"LIVE", "1H", "2H", "HT", "ET", "P"} and str(incoming.get("status") or "").upper() in {"NS", "TBD", ""}:
        merged["status"] = existing["status"]
        for field in ("home_goals", "away_goals"):
            if existing.get(field) is not None:
                merged[field] = existing[field]
    else:
        for field in ("home_goals", "away_goals"):
            if merged.get(field) is None and secondary.get(field) is not None:
                merged[field] = secondary[field]

    sources = set()
    urls = set()
    provenance = {}
    for row in (existing, incoming):
        for item in row.get("_kfi_source_provenance", []) or []:
            if isinstance(item, dict):
                key = (item.get("provider_id"), item.get("source_id"), item.get("source_payload_hash"))
                provenance[key] = item
        sources.update(x for x in str(row.get("data_sources") or row.get("data_source") or "").split(";") if x and x != "nan")
        urls.update(x for x in str(row.get("source_urls") or row.get("source_url") or "").split(";") if x and x != "nan")
    merged["data_sources"] = ";".join(sorted(sources))
    merged["source_urls"] = ";".join(sorted(urls))
    if provenance:
        merged["_kfi_source_provenance"] = list(provenance.values())

    # Keep one immutable observation per provider payload so contradictory
    # completed scores are visible instead of being silently hidden by the
    # existing deterministic score-precedence rule above.
    observations = {}
    for row in (existing, incoming):
        for item in row.get("_kfi_reconciliation_evidence", []) or []:
            if isinstance(item, dict):
                key = (item.get("provider"), item.get("source_id"), item.get("source_payload_hash"))
                observations[key] = item
        source = str(row.get("data_source") or row.get("data_sources") or "unknown")
        source_id = str(row.get("source_id") or row.get("source_url") or row.get("fixture_id"))
        digest = str(row.get("source_payload_hash") or "")
        observation = {
            "provider": source, "source_id": source_id,
            "source_payload_hash": digest or None,
            "status": str(row.get("status") or "").upper(),
            "home_goals": row.get("home_goals"), "away_goals": row.get("away_goals"),
            "kickoff_precision": row.get("kickoff_precision"),
            "date": row.get("date"),
        }
        observations[(source, source_id, digest)] = observation
    evidence = list(observations.values())
    completed_scores = {
        (int(item["home_goals"]), int(item["away_goals"]))
        for item in evidence
        if item.get("status") in completed
        and item.get("home_goals") is not None and item.get("away_goals") is not None
    }
    merged["_kfi_reconciliation_evidence"] = evidence
    merged["reconciliation_source_count"] = len({item.get("provider") for item in evidence})
    merged["reconciliation_status"] = (
        "score_conflict" if len(completed_scores) > 1
        else "reconciled" if len(completed_scores) == 1 and len(evidence) > 1
        else "single_source" if len(evidence) <= 1
        else "pending_result"
    )
    merged["reconciliation_conflicts"] = (
        [{"type": "completed_score_mismatch", "observed_scores": [
            {"home_goals": score[0], "away_goals": score[1]}
            for score in sorted(completed_scores)
        ]}] if len(completed_scores) > 1 else []
    )
    return merged



def _attach_source_provenance(row, retrieved_at: str, run_id: str):
    """Attach source-level evidence metadata to a fixture payload.

    Provider adapters supply hashes of their source match objects. Unknown
    adapters are explicitly marked as normalized-record hashes.
    """
    source = str(row.get("data_source") or row.get("data_sources") or "unknown")
    source_id = str(row.get("source_id") or row.get("source_url") or row.get("fixture_id"))
    digest = row.get("source_payload_hash")
    hash_basis = row.get("source_hash_basis")
    if not digest:
        normalized = {key: value for key, value in row.items()
                      if key not in {"_kfi_source_provenance", "source_payload_hash"}}
        digest = hashlib.sha256(
            json.dumps(normalized, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")
        ).hexdigest()
        hash_basis = "normalized_provider_record"
    entry = {
        "provider_id": source, "source_id": source_id,
        "source_payload_hash": str(digest),
        "hash_basis": hash_basis or "normalized_provider_record",
        "retrieved_at": retrieved_at,
        "licence_ref": row.get("source_licence_ref") or f"provider-terms:{source}",
        "run_id": run_id, "canonical_fixture_id": str(row.get("fixture_id")),
    }
    existing = row.get("_kfi_source_provenance") or []
    by_key = {(item.get("provider_id"), item.get("source_id"), item.get("source_payload_hash")): item
              for item in existing if isinstance(item, dict)}
    by_key[(entry["provider_id"], entry["source_id"], entry["source_payload_hash"])] = entry
    row["_kfi_source_provenance"] = list(by_key.values())
    return row

def _add_fixture(target, row):
    key = row.get("match_key") or f"fixture:{row['fixture_id']}"
    target[key] = _merge_fixture(target[key], row) if key in target else row


def sync_fixture_catalog(days_back: int = 365, days_forward: int = 180):
    """Import the available season/history catalogue, not just one selected date."""
    clients = get_configured_providers()
    if not clients:
        raise RuntimeError("No football data provider is configured.")
    today = date.today()
    # football-data.org's match-list endpoint rejects broad catalogue windows
    # on some plans. OpenFootball supplies the season catalogue; use FD only
    # as a short recent/upcoming enrichment window here.
    date_from = (today - timedelta(days=5)).isoformat()
    date_to = (today + timedelta(days=5)).isoformat()
    combined, errors, successful_sources, provider_reports = {}, [], [], []
    run_id = str(uuid.uuid4())
    for client in clients:
        provider_started = datetime.now(dt_timezone.utc)
        monotonic_started = time.monotonic()
        provider_status = "success"
        provider_error = None
        provider_count = 0
        rejected_rows = []
        try:
            if isinstance(client, OpenFootballClient):
                raw = client.all_fixtures()
            elif isinstance(client, FootballDataClient):
                raw = client.historical_fixtures(date_from, date_to)
            elif isinstance(client, APIFootballClient):
                # API-Football remains opt-in; retrieve only the selected date
                # through its supported adapter rather than assuming bulk access.
                raw = []
            else:
                raw = client.historical_fixtures(date_from, date_to)
            rows = [normalize_fixture(item) for item in raw] if isinstance(client, APIFootballClient) else raw
            rows, rejected_rows = _validate_fixture_rows(rows)
            retrieved_at = datetime.now(dt_timezone.utc).isoformat()
            for row in rows:
                row.setdefault("retrieved_at_utc", retrieved_at)
                _attach_source_provenance(row, retrieved_at, run_id)
                _add_fixture(combined, row)
            successful_sources.append(client.source_name)
            provider_count = len(rows)
            report = getattr(client, "last_report", {})
            if (
                report.get("errors")
                or int(report.get("missing_datasets") or 0) > 0
                or int(report.get("parse_failures") or 0) > 0
                or int(report.get("download_failures") or 0) > 0
                or int(report.get("empty_datasets") or 0) > 0
                or bool(rejected_rows)
            ):
                provider_status = "partial"
            provider_reports.append({
                "provider": client.source_name,
                "status": provider_status,
                "fixtures_returned": len(rows),
                "fixtures_rejected": len(rejected_rows),
                "rejection_reasons": sorted({item["reason"] for item in rejected_rows}),
                "datasets_requested": report.get("requested_datasets"),
                "datasets_loaded": report.get("loaded_datasets"),
                "datasets_missing": report.get("missing_datasets"),
                "datasets_downloaded": report.get("downloaded_datasets"),
                "datasets_parse_failed": report.get("parse_failures", 0),
                "datasets_download_failed": report.get("download_failures", 0),
                "dataset_outcomes": report.get("dataset_outcomes", []),
                "datasets_empty": report.get("empty_datasets", 0),
                "error_count": report.get("error_count", len(report.get("errors", []))),
                "record_error_count": report.get("record_error_count", report.get("records_skipped", 0)),
                "seasons_requested": report.get("seasons_requested", []),
                "catalogue_fixture_rows": report.get("fixture_rows", len(rows)),
                "errors": "; ".join(report.get("errors", [])),
            })
        except Exception as exc:
            provider_status = "failed"
            provider_error = type(exc).__name__
            message = f"{type(exc).__name__}: {exc}"
            errors.append(f"{client.source_name}: {message}")
            report = getattr(client, "last_report", {})
            provider_reports.append({
                "provider": client.source_name,
                "status": "failed",
                "fixtures_returned": 0,
                "datasets_requested": report.get("requested_datasets"),
                "datasets_loaded": report.get("loaded_datasets"),
                "datasets_missing": report.get("missing_datasets"),
                "dataset_outcomes": report.get("dataset_outcomes", []),
                "seasons_requested": report.get("seasons_requested", []),
                "catalogue_fixture_rows": report.get("fixture_rows", 0),
                "errors": message + (("; " + "; ".join(report.get("errors", []))) if report.get("errors") else ""),
            })
        finally:
            record_provider_run(
                client.source_name, "fixture_catalogue",
                provider_status, provider_started,
                int((time.monotonic() - monotonic_started) * 1000),
                provider_count, provider_error,
                {"datasets_requested": getattr(client, "last_report", {}).get("requested_datasets"),
                 "datasets_loaded": getattr(client, "last_report", {}).get("loaded_datasets"),
                 "datasets_missing": getattr(client, "last_report", {}).get("missing_datasets"),
                 "datasets_downloaded": getattr(client, "last_report", {}).get("downloaded_datasets"),
                 "datasets_parse_failed": getattr(client, "last_report", {}).get("parse_failures", 0),
                 "datasets_download_failed": getattr(client, "last_report", {}).get("download_failures", 0),
                 "datasets_empty": getattr(client, "last_report", {}).get("empty_datasets", 0),
                 "error_count": getattr(client, "last_report", {}).get("error_count", len(getattr(client, "last_report", {}).get("errors", []))),
                 "errors": getattr(client, "last_report", {}).get("errors", [])[:25],
                 "seasons_requested": getattr(client, "last_report", {}).get("seasons_requested"),
                 "fixture_rows": getattr(client, "last_report", {}).get("fixture_rows"),
                 "dataset_outcomes": getattr(client, "last_report", {}).get("dataset_outcomes", []),
                 "diagnostics": json.dumps({
                     "record_error_count": getattr(client, "last_report", {}).get("record_error_count", 0),
                     "datasets_with_record_errors": [
                         {
                             "season": item.get("season"),
                             "competition_code": item.get("competition_code"),
                             "dataset_url": item.get("dataset_url"),
                             "records_received": item.get("records_received", 0),
                             "records_skipped": item.get("records_skipped", 0),
                             "record_errors": item.get("record_errors", [])[:5],
                         }
                         for item in getattr(client, "last_report", {}).get("dataset_outcomes", [])
                         if item.get("records_skipped")
                     ][:12],
                     "dataset_errors": getattr(client, "last_report", {}).get("errors", [])[:10],
                     "rejected_fixture_rows": rejected_rows[:10],
                 }, default=str)[:2400],
                 "fixtures_rejected": len(rejected_rows),
                 "rejection_reasons": sorted({item["reason"] for item in rejected_rows})}
            )
    global _LAST_CATALOG_REPORT
    _LAST_CATALOG_REPORT = {
        "fixtures_retrieved": len(combined),
        "fixtures_saved_or_merged": 0,
        "providers": provider_reports,
        "provider_errors": errors,
        "successful_sources": successful_sources,
    }
    if not combined:
        detail = "; ".join(errors) if errors else "Providers returned no fixture records."
        raise RuntimeError("Fixture catalogue import returned no data. " + detail)
    saved = save_fixtures(list(combined.values()))
    _LAST_CATALOG_REPORT["fixtures_saved_or_merged"] = saved
    return len(combined)


def sync_date(day: str, timezone: str = "Africa/Nairobi", *, skip_sources=None):
    """Synchronise one date from configured providers.

    Provider failures are isolated so a healthy source can still update KFI.
    Use skip_sources after a full catalogue refresh to avoid downloading a
    complete season catalogue again for each individual date.
    """
    clients = get_configured_providers()
    if not clients:
        raise RuntimeError(
            "No football data provider is configured. OpenFootball is enabled by default; "
            "add FOOTBALL_DATA_TOKEN for football-data.org or configure KFI_DATA_PROVIDERS."
        )
    skipped = {str(source).strip().lower() for source in (skip_sources or set())}
    clients = [
        client for client in clients
        if str(getattr(client, "source_name", "")).strip().lower() not in skipped
    ]
    if not clients:
        return 0
    combined, errors = {}, []
    successful_sources = []
    run_id = str(uuid.uuid4())
    for client in clients:
        provider_started = datetime.now(dt_timezone.utc)
        monotonic_started = time.monotonic()
        provider_status = "success"
        provider_error = None
        provider_count = 0
        rejected_rows = []
        try:
            raw = client.fixtures(day, timezone)
            rows = [normalize_fixture(item) for item in raw] if isinstance(client, APIFootballClient) else raw
            rows, rejected_rows = _validate_fixture_rows(rows)
            if rejected_rows:
                provider_status = "partial"
            retrieved_at = datetime.now(dt_timezone.utc).isoformat()
            for row in rows:
                row.setdefault("data_source", client.source_name)
                row.setdefault("retrieved_at_utc", retrieved_at)
                _attach_source_provenance(row, retrieved_at, run_id)
                _add_fixture(combined, row)
            successful_sources.append(client.source_name)
            provider_count = len(rows)
        except Exception as exc:
            provider_status = "failed"
            provider_error = type(exc).__name__
            errors.append(f"{client.source_name}: {type(exc).__name__}")
        finally:
            record_provider_run(
                client.source_name, "date_sync", provider_status,
                provider_started,
                int((time.monotonic() - monotonic_started) * 1000),
                provider_count, provider_error,
                {"requested_date": day,
                 "fixtures_rejected": len(rejected_rows) if "rejected_rows" in locals() else 0,
                 "rejection_reasons": sorted({item["reason"] for item in rejected_rows}) if "rejected_rows" in locals() else []}
            )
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
    """Fetch team-specific history only from providers that expose that endpoint.

    The season catalogue is already stored by sync_fixture_catalog. Re-downloading
    every OpenFootball season file here duplicates work and can make a sidebar
    action appear to hang. football-data.org's current adapter is date-window
    based, not team-history based, so it is intentionally not called here.
    """
    selected_ids = sorted({int(value) for value in team_ids if value})[:max_teams]
    combined, stat_rows, errors = {}, [], []
    clients = get_configured_providers()
    history_clients = [
        client for client in clients
        if (
            str(getattr(client, "source_name", "")).lower()
            in {"api-football", "api_football", "apifootball"}
            or isinstance(client, APIFootballClient)
        )
    ]
    if not clients:
        raise RuntimeError("No football data provider is configured.")
    if not history_clients:
        # Existing stored fixtures remain the source for local form/history features.
        return 0, 0

    for client in history_clients:
        try:
            retrieved_at = datetime.now(dt_timezone.utc).isoformat()
            provider_rows = {}
            for team_id in selected_ids:
                for raw in client.team_recent_fixtures(team_id, last=last):
                    row = normalize_fixture(raw)
                    if (
                        row["status"] in {"FT", "AET", "PEN"}
                        and row["home_goals"] is not None
                        and row["away_goals"] is not None
                    ):
                        provider_rows[row["fixture_id"]] = row
            for row in provider_rows.values():
                row.setdefault("retrieved_at_utc", retrieved_at)
                _add_fixture(combined, row)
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
                        continue
        except Exception as exc:
            errors.append(f"{client.source_name}: {exc}")

    if not combined and errors:
        raise RuntimeError("Historical refresh failed: " + "; ".join(errors))
    if combined:
        save_fixtures(list(combined.values()))
    if stat_rows:
        save_stats(stat_rows)
    return len(combined), len(stat_rows)


def sync_live_scores():
    """Fetch the current Sportmonks livescore board and persist canonical fixtures."""
    clients = [client for client in get_configured_providers() if isinstance(client, SportmonksClient)]
    if not clients:
        raise RuntimeError("Sportmonks is not configured. Set SPORTMONKS_API_TOKEN and include sportmonks in KFI_DATA_PROVIDERS.")
    combined, reports, errors = {}, [], []
    run_id = str(uuid.uuid4())
    for client in clients:
        started = datetime.now(dt_timezone.utc)
        monotonic_started = time.monotonic()
        status, error_type, count = "success", None, 0
        try:
            rows, rejected = _validate_fixture_rows(client.live_fixtures())
            retrieved_at = datetime.now(dt_timezone.utc).isoformat()
            for row in rows:
                row["retrieved_at_utc"] = retrieved_at
                _attach_source_provenance(row, retrieved_at, run_id)
                _add_fixture(combined, row)
            count = len(rows)
            if rejected or getattr(client, "last_report", {}).get("fixtures_skipped"):
                status = "partial"
            reports.append({"provider": client.source_name, "status": status, "fixtures_returned": count,
                            "fixtures_rejected": len(rejected), "provider_report": getattr(client, "last_report", {})})
        except Exception as exc:
            status, error_type = "failed", type(exc).__name__
            errors.append(f"{client.source_name}: {type(exc).__name__}: {exc}")
            reports.append({"provider": client.source_name, "status": status, "error": str(exc)})
        finally:
            record_provider_run(client.source_name, "live_score_sync", status, started,
                                int((time.monotonic() - monotonic_started) * 1000), count, error_type,
                                {"errors": errors[:5]})
    if not combined and errors:
        raise RuntimeError("Sportmonks live-score sync failed. " + "; ".join(errors))
    if not combined:
        return {"fixtures_received": 0, "fixtures_saved_or_merged": 0, "providers": reports,
                "errors": [], "retrieved_at_utc": datetime.now(dt_timezone.utc).isoformat()}
    saved = save_fixtures(list(combined.values()))
    return {"fixtures_received": len(combined), "fixtures_saved_or_merged": saved,
            "providers": reports, "errors": errors,
            "retrieved_at_utc": datetime.now(dt_timezone.utc).isoformat()}
