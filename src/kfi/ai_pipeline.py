"""Opt-in, auditable KFI AI enrichment and model research orchestration."""
from __future__ import annotations

import hashlib
import ipaddress
import json
import os
import re
import socket
import time
import unicodedata
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import urlparse

import requests

from .ai_intelligence import (\n    GPT_PROMPT_VERSION, extract_match_context,\n    train_experimental_market_models, evaluate_market_three_way_calibration,\n)
from .storage import load_fixtures


def _json_setting(name: str, default):
    try:
        value = json.loads(os.getenv(name, ""))
        return value
    except (TypeError, ValueError):
        return default


def _public_https_url(value: str, allowed_hosts: set[str]) -> bool:
    try:
        parsed = urlparse(value)
        host = (parsed.hostname or "").lower().rstrip(".")
        if parsed.scheme != "https" or not host or parsed.username or parsed.password:
            return False
        if parsed.port not in (None, 443) or host not in allowed_hosts:
            return False
        try:
            address = ipaddress.ip_address(host)
            return address.is_global
        except ValueError:
            addresses = {item[4][0] for item in socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)}
            return bool(addresses) and all(ipaddress.ip_address(item).is_global for item in addresses)
    except (ValueError, OSError):
        return False


def _plain_text(value: str, limit: int = 4000) -> str:
    value = re.sub(r"<[^>]*>", " ", str(value or ""))
    value = re.sub(r"\s+", " ", value).strip()
    return value[:limit]


def _entry_value(entry, names: set[str]) -> str | None:
    for node in entry.iter():
        local_name = str(node.tag).rsplit("}", 1)[-1].lower()
        if local_name in names and (node.text or "").strip():
            return (node.text or "").strip()
    return None


def _publication_timestamp(raw_value: str | None) -> str | None:
    """Normalize an explicitly supplied feed timestamp; never infer one from retrieval time."""
    if not raw_value:
        return None
    parsed = None
    try:
        parsed = parsedate_to_datetime(raw_value)
    except (TypeError, ValueError, OverflowError):
        try:
            parsed = datetime.fromisoformat(raw_value.strip().replace("Z", "+00:00"))
        except (TypeError, ValueError, OverflowError):
            return None
    if parsed.tzinfo is None:
        return None
    return parsed.astimezone(timezone.utc).isoformat()


def fetch_permitted_news_feeds(session=None, maximum_feeds: int = 5, maximum_items: int = 20) -> dict:
    """Fetch explicitly allowlisted HTTPS RSS/Atom feeds; no arbitrary-site crawling."""
    feed_urls = _json_setting("KFI_NEWS_FEED_URLS", [])
    allowed = _json_setting("KFI_NEWS_ALLOWED_HOSTS", [])
    if not isinstance(feed_urls, list) or not isinstance(allowed, list):
        return {"status": "invalid_configuration", "items": [], "errors": ["Feed URLs and hosts must be JSON arrays."]}
    allowed_hosts = {str(host).strip().lower().rstrip(".") for host in allowed if isinstance(host, str)}
    if not feed_urls or not allowed_hosts:
        return {"status": "not_configured", "items": [], "errors": []}
    client = session or requests.Session()
    items, errors = [], []
    for feed_url in feed_urls[:maximum_feeds]:
        if not isinstance(feed_url, str) or not _public_https_url(feed_url, allowed_hosts):
            errors.append("A feed URL was rejected by the HTTPS hostname allowlist.")
            continue
        try:
            response = client.get(
                feed_url, timeout=(4, 8), allow_redirects=False,
                headers={"User-Agent": "KyaloFootballIntelligence/1.0 (+configured feed reader)",
                         "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml"},
            )
            response.raise_for_status()
            if len(response.content) > 1_000_000:
                errors.append("A feed exceeded the 1 MB response limit.")
                continue
            root = ET.fromstring(response.content)
            entries = root.findall(".//item") or root.findall(".//{*}entry")
            for entry in entries:
                if len(items) >= maximum_items:
                    break
                title = _plain_text(entry.findtext("title") or entry.findtext("{*}title") or "")
                summary = _plain_text(
                    entry.findtext("description") or entry.findtext("{*}summary")
                    or entry.findtext("{*}content") or ""
                )
                link_node = entry.find("link")
                if link_node is None:
                    link_node = entry.find("{*}link")
                link = ""
                if link_node is not None:
                    link = link_node.attrib.get("href") or (link_node.text or "")
                link = link.strip() or feed_url
                if not title and not summary:
                    continue
                evidence = (title + "\n" + summary).strip()
                published_raw = _entry_value(entry, {"pubdate", "published", "updated", "date"})
                digest = hashlib.sha256((feed_url + "|" + link + "|" + evidence).encode()).hexdigest()
                items.append({
                    "record_key": digest, "source_url": feed_url, "article_url": link,
                    "title": title, "evidence": evidence[:4000],
                    "published_at_source": published_raw,
                    "published_at_utc": _publication_timestamp(published_raw),
                    "retrieved_at_utc": datetime.now(timezone.utc).isoformat(),
                })
            time.sleep(0.25)
        except (requests.RequestException, ET.ParseError, OSError, ValueError) as exc:
            errors.append(f"{urlparse(feed_url).hostname}: {type(exc).__name__}")
    return {"status": "partial" if errors else "success", "items": items, "errors": errors}


def _persist_ai_records(table: str, records: list[dict]) -> int:
    """Idempotently persist JSON records in dedicated AI tables."""
    if table not in {"kfi_ai_news_evidence", "kfi_ai_events", "kfi_ml_experiment_runs"}:
        raise ValueError("Unsupported AI persistence table.")
    if not records:
        return 0
    import psycopg
    database_url = os.getenv("DATABASE_URL") or os.getenv("SUPABASE_DB_URL")
    if not database_url:
        return 0
    saved = 0
    with psycopg.connect(database_url, connect_timeout=10) as conn:
        with conn.cursor() as cur:
            cur.execute(f"""CREATE TABLE IF NOT EXISTS {table} (
                record_key TEXT PRIMARY KEY,
                payload JSONB NOT NULL,
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
            )""")
            for record in records:
                key = str(record.get("record_key") or hashlib.sha256(
                    json.dumps(record, sort_keys=True, default=str).encode()
                ).hexdigest())
                cur.execute(
                    f"""INSERT INTO {table} (record_key, payload)
                        VALUES (%s, %s::jsonb)
                        ON CONFLICT (record_key) DO UPDATE
                        SET payload=EXCLUDED.payload, updated_at=NOW()""",
                    (key, json.dumps(record, default=str)),
                )
                saved += 1
    return saved


def _load_existing_ai_evidence(record_keys: list[str]) -> tuple[dict[str, dict], str]:
    """Read prior successful extractions so recurring feeds do not incur duplicate GPT calls."""
    database_url = os.getenv("DATABASE_URL") or os.getenv("SUPABASE_DB_URL")
    if not database_url or not record_keys:
        return {}, "not_configured"
    try:
        import psycopg
        with psycopg.connect(database_url, connect_timeout=8, row_factory=psycopg.rows.dict_row) as conn:
            rows = conn.execute(
                "SELECT record_key, payload FROM kfi_ai_news_evidence WHERE record_key = ANY(%s)",
                (record_keys,),
            ).fetchall()
        return {str(row["record_key"]): (row["payload"] or {}) for row in rows}, "available"
    except Exception as exc:
        # A missing table on first run or a transient cache-read failure must not
        # block the explicitly enabled enrichment stage. The diagnostic is type-only.
        return {}, f"unavailable:{type(exc).__name__}"


def _normalize_team_name(value: str) -> str:
    normalized = unicodedata.normalize("NFKC", str(value or "")).casefold()
    return " ".join("".join(char if char.isalnum() else " " for char in normalized).split())


def _resolve_event_team(team_name: str, known_teams: dict[str, set[tuple[str, str | None]]]) -> dict:
    """Resolve only a unique normalized exact name; ambiguous and unknown names need review."""
    key = _normalize_team_name(team_name)
    matches = known_teams.get(key, set()) if key else set()
    if len(matches) == 1:
        canonical_name, identity_key = next(iter(matches))
        if identity_key:
            return {
                "entity_resolution_status": "exact_name_match",
                "canonical_team_name": canonical_name,
                "canonical_team_identity_key": identity_key,
            }
        return {
            "entity_resolution_status": "needs_review",
            "canonical_team_name": None,
            "canonical_team_identity_key": None,
        }
    if len(matches) > 1:
        return {
            "entity_resolution_status": "ambiguous",
            "canonical_team_name": None,
            "canonical_team_identity_key": None,
        }
    return {
        "entity_resolution_status": "needs_review",
        "canonical_team_name": None,
        "canonical_team_identity_key": None,
    }


def _load_fixture_team_identities() -> tuple[dict[str, set[tuple[str, str | None]]], str]:
    """Read canonical team names and identity keys from persisted fixtures."""
    database_url = os.getenv("DATABASE_URL") or os.getenv("SUPABASE_DB_URL")
    if not database_url:
        return {}, "not_configured"
    try:
        import psycopg
        with psycopg.connect(database_url, connect_timeout=8, row_factory=psycopg.rows.dict_row) as conn:
            rows = conn.execute(
                """SELECT DISTINCT team_name, identity_key FROM (
                     SELECT payload->>'home_team' AS team_name,
                            NULLIF(payload->>'home_identity_key','') AS identity_key
                     FROM kfi_fixtures
                     UNION ALL
                     SELECT payload->>'away_team' AS team_name,
                            NULLIF(payload->>'away_identity_key','') AS identity_key
                     FROM kfi_fixtures
                   ) teams
                   WHERE NULLIF(team_name,'') IS NOT NULL"""
            ).fetchall()
        known: dict[str, set[tuple[str, str | None]]] = {}
        for row in rows:
            name = str(row["team_name"]).strip()
            known.setdefault(_normalize_team_name(name), set()).add((name, row.get("identity_key")))
        alias_table = conn.execute(
            "SELECT to_regclass(%s) IS NOT NULL AS available",
            ("public.kfi_ai_team_aliases",),
        ).fetchone()
        alias_status = "available"
        if alias_table and alias_table["available"]:
            alias_rows = conn.execute(
                "SELECT alias_key, canonical_team_name, team_identity_key FROM kfi_ai_team_aliases"
            ).fetchall()
            for alias in alias_rows:
                known.setdefault(str(alias["alias_key"]), set()).add(
                    (str(alias["canonical_team_name"]), str(alias["team_identity_key"]))
                )
        else:
            alias_status = "available_without_alias_registry"
        return known, alias_status
    except Exception as exc:
        return {}, f"unavailable:{type(exc).__name__}"


def run_ai_intelligence_cycle() -> dict:
    """Run explicitly enabled AI enrichment and research; never changes production forecasts."""
    report = {"news": {"status": "disabled", "items_seen": 0, "events_extracted": 0},
              "models": {"status": "disabled", "markets": {}}, "production_model_unchanged": True}
    if os.getenv("KFI_NEWS_ENRICHMENT_ENABLED", "").strip().lower() in {"1", "true", "yes"}:
        feed_report = fetch_permitted_news_feeds()
        report["news"] = {key: feed_report.get(key) for key in ("status", "errors")}
        report["news"]["items_seen"] = len(feed_report.get("items", []))
        evidence_rows, event_rows = [], []
        extraction_status_counts: dict[str, int] = {}
        token_totals = {"input_tokens": 0, "output_tokens": 0, "total_tokens": 0}
        latency_values = []
        feed_items = feed_report.get("items", [])
        existing_evidence, cache_status = _load_existing_ai_evidence(
            [str(item.get("record_key")) for item in feed_items if item.get("record_key")]
        )
        known_teams, entity_registry_status = _load_fixture_team_identities()
        entity_resolution_counts: dict[str, int] = {}
        cache_hits = 0
        try:
            max_extractions_per_run = int(os.getenv("KFI_GPT_MAX_EXTRACTIONS_PER_RUN", "10"))
        except (TypeError, ValueError):
            max_extractions_per_run = 10
        max_extractions_per_run = min(20, max(1, max_extractions_per_run))
        extraction_calls = 0
        budget_deferred = 0
        active_model = os.getenv("KFI_OPENAI_MODEL", "gpt-4.1-mini").strip() or "gpt-4.1-mini"
        for item in feed_items:
            prior = existing_evidence.get(str(item.get("record_key")))
            if (
                prior
                and prior.get("extraction_status") == "ok"
                and prior.get("extraction_prompt_version") == GPT_PROMPT_VERSION
                and prior.get("extraction_model") == active_model
            ):
                cache_hits += 1
                continue
            if extraction_calls >= max_extractions_per_run:
                budget_deferred += 1
                extraction_status_counts["budget_deferred"] = extraction_status_counts.get("budget_deferred", 0) + 1
                evidence_rows.append({
                    **item, "record_key": item["record_key"],
                    "extraction_status": "budget_deferred",
                    "extraction_model": active_model,
                    "extraction_prompt_version": GPT_PROMPT_VERSION,
                    "extraction_usage": {}, "extraction_latency_ms": None,
                    "extraction_reason": "Per-run GPT extraction cap reached; retry on a later scheduled run.",
                })
                continue
            extraction_calls += 1
            extracted = extract_match_context(
                item["evidence"], {"source_url": item["article_url"], "title": item["title"]}
            )
            extraction_status = str(extracted.get("status") or "unknown")
            extraction_status_counts[extraction_status] = extraction_status_counts.get(extraction_status, 0) + 1
            usage = extracted.get("usage") if isinstance(extracted.get("usage"), dict) else {}
            for key in token_totals:
                value = usage.get(key)
                if isinstance(value, (int, float)) and value >= 0:
                    token_totals[key] += int(value)
            latency = extracted.get("latency_ms")
            if isinstance(latency, (int, float)) and latency >= 0:
                latency_values.append(float(latency))
            evidence_rows.append({
                **item,
                "record_key": item["record_key"],
                "extraction_status": extraction_status,
                "extraction_model": extracted.get("model"),
                "extraction_prompt_version": extracted.get("prompt_version"),
                "extraction_usage": usage,
                "extraction_latency_ms": latency,
                "extraction_reason": str(extracted.get("reason") or "")[:300] or None,
            })
            if extraction_status == "ok":
                for index, event in enumerate(extracted.get("events", [])):
                    resolution = _resolve_event_team(str(event.get("team") or ""), known_teams)
                    resolution_status = resolution["entity_resolution_status"]
                    entity_resolution_counts[resolution_status] = entity_resolution_counts.get(resolution_status, 0) + 1
                    event_rows.append({
                        "record_key": hashlib.sha256(
                            f"{item['record_key']}|{index}|{event.get('event_type')}".encode()
                        ).hexdigest(),
                        **event, **resolution,
                        "team": resolution.get("canonical_team_name") or event.get("team"),
                        "source_url": item["article_url"],
                        "source_feed_url": item["source_url"],
                        "evidence_key": item["record_key"],
                        "published_at_source": item.get("published_at_source"),
                        "published_at_utc": item.get("published_at_utc"),
                        "retrieved_at_utc": item["retrieved_at_utc"],
                        "extracted_at_utc": datetime.now(timezone.utc).isoformat(),
                        "extraction_model": extracted.get("model"),
                        "extraction_prompt_version": extracted.get("prompt_version"),
                    })
        report["news"]["evidence_persisted"] = _persist_ai_records("kfi_ai_news_evidence", evidence_rows)
        report["news"]["events_persisted"] = _persist_ai_records("kfi_ai_events", event_rows)
        report["news"]["events_extracted"] = len(event_rows)
        report["news"]["entity_registry_status"] = entity_registry_status
        report["news"]["entity_resolution_counts"] = entity_resolution_counts
        report["news"]["cache_status"] = cache_status
        report["news"]["cache_hits"] = cache_hits
        report["news"]["max_extractions_per_run"] = max_extractions_per_run
        report["news"]["extraction_attempted"] = extraction_calls
        report["news"]["budget_deferred"] = budget_deferred
        report["news"]["extraction_status_counts"] = extraction_status_counts
        report["news"]["token_usage"] = token_totals
        report["news"]["latency_ms_total"] = round(sum(latency_values), 2)
        report["news"]["latency_ms_average"] = round(sum(latency_values) / len(latency_values), 2) if latency_values else None
        report["news"]["source_link_coverage_pct"] = (
            round(100 * sum(bool(item.get("source_url") and item.get("evidence_key")) for item in event_rows) / len(event_rows), 1)
            if event_rows else None
        )
    if os.getenv("KFI_ML_RESEARCH_ENABLED", "").strip().lower() in {"1", "true", "yes"}:
        fixtures = load_fixtures()
        if fixtures.empty:
            model_report = {"status": "insufficient_data", "markets": {}, "rows": 0}
            calibration_report = {
                "status": "insufficient_data", "evaluation": "train_calibrate_test",
                "markets": {}, "promotion_eligible": False, "reason": "empty_fixture_catalogue",
            }
        else:
            model_report = train_experimental_market_models(fixtures)
            # A disjoint train/calibration/final-test evaluation is recorded beside
            # the ordinary chronological experiment. It never changes serving.
            try:
                calibration_report = evaluate_market_three_way_calibration(fixtures)
            except Exception as exc:
                calibration_report = {
                    "status": "evaluation_failed",
                    "evaluation": "train_calibrate_test",
                    "reason": type(exc).__name__,
                    "promotion_eligible": False,
                }
        safe_report = {key: value for key, value in model_report.items() if key != "model"}
        safe_report["record_key"] = hashlib.sha256(
            json.dumps(safe_report, sort_keys=True, default=str).encode()
        ).hexdigest()
        calibration_record = {
            **calibration_report,
            "experiment_type": "three_window_market_calibration",
            "created_at_utc": datetime.now(timezone.utc).isoformat(),
        }
        calibration_record["record_key"] = hashlib.sha256(
            json.dumps(calibration_record, sort_keys=True, default=str).encode()
        ).hexdigest()
        persisted = _persist_ai_records(
            "kfi_ml_experiment_runs", [safe_report, calibration_record]
        )
        report["models"] = {
            **safe_report,
            "calibration_evaluation": {
                key: value for key, value in calibration_report.items()
                if key != "model"
            },
            "experiment_records_persisted": persisted,
            "production_model_unchanged": True,
        }
    return report
