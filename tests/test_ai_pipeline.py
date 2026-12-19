import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import pandas as pd

from kfi import ai_pipeline, ai_intelligence
from kfi.ai_intelligence import train_experimental_market_models
from kfi.ai_pipeline import _publication_timestamp


class FakeResponse:
    status_code = 200
    content = b"""<?xml version="1.0"?>
    <rss><channel><item><title>Team A injury update</title>
    <description><![CDATA[Forward unavailable for the weekend fixture.]]></description>
    <link>https://news.example.org/story/1</link><pubDate>Sun, 14 Dec 2026 08:00:00 GMT</pubDate></item></channel></rss>"""

    def raise_for_status(self):
        return None


class FakeSession:
    def __init__(self):
        self.calls = []

    def get(self, url, **kwargs):
        self.calls.append((url, kwargs))
        return FakeResponse()


def test_feed_reader_only_fetches_explicitly_configured_allowlisted_sources(monkeypatch):
    monkeypatch.setenv("KFI_NEWS_FEED_URLS", '["https://news.example.org/rss"]')
    monkeypatch.setenv("KFI_NEWS_ALLOWED_HOSTS", '["news.example.org"]')
    monkeypatch.setattr(ai_pipeline, "_public_https_url", lambda url, hosts: url.startswith("https://"))
    monkeypatch.setattr(ai_pipeline.time, "sleep", lambda _: None)
    session = FakeSession()

    result = ai_pipeline.fetch_permitted_news_feeds(session=session)

    assert result["status"] == "success"
    assert len(result["items"]) == 1
    assert result["items"][0]["title"] == "Team A injury update"
    assert result["items"][0]["article_url"] == "https://news.example.org/story/1"
    assert session.calls[0][1]["allow_redirects"] is False


def test_feed_reader_rejects_non_allowlisted_source_without_request(monkeypatch):
    monkeypatch.setenv("KFI_NEWS_FEED_URLS", '["https://unknown.example/rss"]')
    monkeypatch.setenv("KFI_NEWS_ALLOWED_HOSTS", '["news.example.org"]')
    monkeypatch.setattr(ai_pipeline, "_public_https_url", lambda url, hosts: False)
    session = FakeSession()

    result = ai_pipeline.fetch_permitted_news_feeds(session=session)

    assert result["status"] == "partial"
    assert result["items"] == []
    assert session.calls == []


def test_market_models_use_shared_chronological_holdout():
    scores = [(2, 1), (0, 0), (1, 2), (2, 0), (1, 1), (0, 1)]
    rows = []
    for index in range(96):
        home = (index % 8) + 1
        away = ((index + 3) % 8) + 1
        hg, ag = scores[index % len(scores)]
        rows.append({
            "fixture_id": str(index), "date": (pd.Timestamp("2025-01-01") + pd.Timedelta(days=index)).isoformat(),
            "home_id": home, "away_id": away,
            "home_goals": hg, "away_goals": ag,
        })
    result = train_experimental_market_models(pd.DataFrame(rows), minimum_rows=30)

    assert result["status"] == "research_only"
    assert result["promotion_eligible"] is False
    assert result["holdout_rows"] > 0
    assert set(result["markets"]) == {"target_1x2", "target_over_2_5", "target_btts_yes"}
    for market in result["markets"].values():
        if market["status"] == "research_only":
            assert market["holdout_rows"] == result["holdout_rows"]
            assert 0 <= market["brier_score"] <= 1


def test_publication_timestamp_normalizes_atom_offsets_and_preserves_unknown_timezone():
    assert _publication_timestamp("2026-12-14T08:00:00+03:00") == "2026-12-14T05:00:00+00:00"
    assert _publication_timestamp("2026-12-14T08:00:00") is None
    assert _publication_timestamp(None) is None


def test_ai_cycle_persists_publication_lineage_and_reports_usage(monkeypatch):
    monkeypatch.setenv("KFI_NEWS_ENRICHMENT_ENABLED", "true")
    monkeypatch.delenv("KFI_ML_RESEARCH_ENABLED", raising=False)
    item = {
        "record_key": "evidence-1",
        "source_url": "https://news.example.org/rss",
        "article_url": "https://news.example.org/story/1",
        "title": "Team A update",
        "evidence": "Team A reports a player is unavailable.",
        "published_at_source": "Sun, 14 Dec 2026 08:00:00 GMT",
        "published_at_utc": "2026-12-14T08:00:00+00:00",
        "retrieved_at_utc": "2026-12-14T08:05:00+00:00",
    }
    monkeypatch.setattr(ai_pipeline, "fetch_permitted_news_feeds", lambda: {
        "status": "success", "errors": [], "items": [item],
    })
    monkeypatch.setattr(ai_pipeline, "_load_existing_ai_evidence", lambda keys: ({}, "not_configured"))
    monkeypatch.setattr(ai_pipeline, "_load_fixture_team_identities", lambda: ({"team a": {("Team A", "team-id-a")}}, "available"))
    monkeypatch.setattr(ai_pipeline, "extract_match_context", lambda evidence, match: {
        "status": "ok", "model": "test-model", "prompt_version": "kfi-match-context-v1",
        "usage": {"input_tokens": 120, "output_tokens": 40, "total_tokens": 160},
        "latency_ms": 250.0,
        "events": [{
            "event_type": "injury", "team": "Team A", "person": "Player A",
            "effective_date": None, "evidence": "Player unavailable.",
            "source_url": None, "confidence": 0.8,
        }],
    })
    persisted = {}

    def capture(table, records):
        persisted[table] = records
        return len(records)

    monkeypatch.setattr(ai_pipeline, "_persist_ai_records", capture)

    result = ai_pipeline.run_ai_intelligence_cycle()

    assert result["production_model_unchanged"] is True
    assert result["news"]["events_extracted"] == 1
    assert result["news"]["cache_hits"] == 0
    assert result["news"]["extraction_attempted"] == 1
    assert result["news"]["token_usage"] == {
        "input_tokens": 120, "output_tokens": 40, "total_tokens": 160,
    }
    assert result["news"]["latency_ms_average"] == 250.0
    assert result["news"]["source_link_coverage_pct"] == 100.0
    evidence = persisted["kfi_ai_news_evidence"][0]
    event = persisted["kfi_ai_events"][0]
    assert evidence["published_at_utc"] == item["published_at_utc"]
    assert evidence["extraction_status"] == "ok"
    assert evidence["extraction_prompt_version"] == "kfi-match-context-v1"
    assert evidence["extraction_usage"]["total_tokens"] == 160
    assert event["published_at_utc"] == item["published_at_utc"]
    assert event["retrieved_at_utc"] == item["retrieved_at_utc"]
    assert event["source_url"] == item["article_url"]
    assert event["entity_resolution_status"] == "exact_name_match"
    assert event["canonical_team_identity_key"] == "team-id-a"
    assert result["news"]["entity_resolution_counts"]["exact_name_match"] == 1


def test_gpt_extraction_returns_token_usage_latency_and_strict_schema(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.setenv("KFI_OPENAI_MODEL", "test-model")

    class Response:
        def raise_for_status(self):
            return None

        def json(self):
            return {
                "output_text": '{"summary":"Source reports a player absence.","events":[],"limitations":[]}',
                "usage": {"input_tokens": 100, "output_tokens": 25, "total_tokens": 125},
            }

    calls = []
    monkeypatch.setattr(ai_intelligence.requests, "post", lambda *args, **kwargs: (calls.append((args, kwargs)) or Response()))
    ticks = iter([10.0, 10.25])
    monkeypatch.setattr(ai_intelligence.time, "monotonic", lambda: next(ticks))

    result = ai_intelligence.extract_match_context(
        "A source reports a player absence.", {"source_url": "https://news.example.org/story/1"}
    )

    assert result["status"] == "ok"
    assert result["model"] == "test-model"
    assert result["prompt_version"] == "kfi-match-context-v1"
    assert result["usage"]["total_tokens"] == 125
    assert result["latency_ms"] == 250.0
    request = calls[0][1]
    assert request["timeout"] == (5, 35)
    assert request["json"]["text"]["format"]["strict"] is True
    assert "untrusted evidence" in request["json"]["input"][0]["content"][0]["text"]


def test_gpt_extraction_fails_closed_on_non_object_response(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")

    class Response:
        def raise_for_status(self):
            return None

        def json(self):
            return ["not", "an", "object"]

    monkeypatch.setattr(ai_intelligence.requests, "post", lambda *args, **kwargs: Response())
    ticks = iter([1.0, 1.1])
    monkeypatch.setattr(ai_intelligence.time, "monotonic", lambda: next(ticks))

    result = ai_intelligence.extract_match_context("Evidence text")

    assert result["status"] == "invalid_response"
    assert result["prompt_version"] == "kfi-match-context-v1"
    assert result["events"] == []
    assert result["latency_ms"] == 100.0


def test_ai_cycle_skips_successfully_cached_feed_evidence(monkeypatch):
    monkeypatch.setenv("KFI_NEWS_ENRICHMENT_ENABLED", "true")
    monkeypatch.delenv("KFI_ML_RESEARCH_ENABLED", raising=False)
    item = {
        "record_key": "cached-evidence",
        "source_url": "https://news.example.org/rss",
        "article_url": "https://news.example.org/story/2",
        "title": "Previously processed story",
        "evidence": "Previously processed evidence.",
        "retrieved_at_utc": "2026-12-14T08:05:00+00:00",
    }
    monkeypatch.setattr(ai_pipeline, "fetch_permitted_news_feeds", lambda: {
        "status": "success", "errors": [], "items": [item],
    })
    monkeypatch.setattr(ai_pipeline, "_load_existing_ai_evidence", lambda keys: (
        {"cached-evidence": {"extraction_status": "ok", "extraction_prompt_version": "kfi-match-context-v1", "extraction_model": "gpt-4.1-mini"}}, "available"
    ))
    monkeypatch.setattr(ai_pipeline, "_load_fixture_team_identities", lambda: ({}, "not_configured"))
    monkeypatch.setattr(ai_pipeline, "extract_match_context", lambda *args, **kwargs: (
        (_ for _ in ()).throw(AssertionError("Cached evidence must not be sent to GPT again"))
    ))
    monkeypatch.setattr(ai_pipeline, "_persist_ai_records", lambda table, records: len(records))

    result = ai_pipeline.run_ai_intelligence_cycle()

    assert result["news"]["cache_status"] == "available"
    assert result["news"]["cache_hits"] == 1
    assert result["news"]["extraction_attempted"] == 0
    assert result["news"]["token_usage"]["total_tokens"] == 0


def test_ai_cycle_reprocesses_cached_evidence_when_prompt_version_changes(monkeypatch):
    monkeypatch.setenv("KFI_NEWS_ENRICHMENT_ENABLED", "true")
    monkeypatch.delenv("KFI_ML_RESEARCH_ENABLED", raising=False)
    item = {
        "record_key": "old-prompt-evidence",
        "source_url": "https://news.example.org/rss",
        "article_url": "https://news.example.org/story/3",
        "title": "Story with prior prompt",
        "evidence": "Source evidence.",
        "retrieved_at_utc": "2026-12-14T08:05:00+00:00",
    }
    monkeypatch.setattr(ai_pipeline, "fetch_permitted_news_feeds", lambda: {
        "status": "success", "errors": [], "items": [item],
    })
    monkeypatch.setattr(ai_pipeline, "_load_existing_ai_evidence", lambda keys: (
        {"old-prompt-evidence": {
            "extraction_status": "ok",
            "extraction_prompt_version": "kfi-match-context-v0",
            "extraction_model": "gpt-4.1-mini",
        }}, "available"
    ))
    monkeypatch.setattr(ai_pipeline, "_load_fixture_team_identities", lambda: ({}, "not_configured"))
    calls = []
    monkeypatch.setattr(ai_pipeline, "extract_match_context", lambda *args, **kwargs: (
        calls.append(True) or {"status": "disabled", "events": [], "prompt_version": "kfi-match-context-v1"}
    ))
    monkeypatch.setattr(ai_pipeline, "_persist_ai_records", lambda table, records: len(records))

    result = ai_pipeline.run_ai_intelligence_cycle()

    assert calls == [True]
    assert result["news"]["cache_hits"] == 0
    assert result["news"]["extraction_attempted"] == 1


def test_team_entity_resolution_is_exact_and_fails_closed_on_ambiguity():
    known = {
        "team a": {("Team A", "team-id-a")},
        "united": {("United FC", "team-id-1"), ("United", "team-id-2")},
        "orphan fc": {("Orphan FC", None)},
    }

    exact = ai_pipeline._resolve_event_team("TEAM-A", known)
    ambiguous = ai_pipeline._resolve_event_team("United", known)
    unknown = ai_pipeline._resolve_event_team("Unlisted Club", known)
    unkeyed = ai_pipeline._resolve_event_team("Orphan FC", known)

    assert exact["entity_resolution_status"] == "exact_name_match"
    assert exact["canonical_team_name"] == "Team A"
    assert ambiguous["entity_resolution_status"] == "ambiguous"
    assert ambiguous["canonical_team_identity_key"] is None
    assert unknown["entity_resolution_status"] == "needs_review"
    assert unkeyed["entity_resolution_status"] == "needs_review"


def test_ai_cycle_enforces_per_run_extraction_budget(monkeypatch):
    monkeypatch.setenv("KFI_NEWS_ENRICHMENT_ENABLED", "true")
    monkeypatch.setenv("KFI_GPT_MAX_EXTRACTIONS_PER_RUN", "1")
    monkeypatch.delenv("KFI_ML_RESEARCH_ENABLED", raising=False)
    items = [{
        "record_key": f"budget-{index}",
        "source_url": "https://news.example.org/rss",
        "article_url": f"https://news.example.org/story/{index}",
        "title": f"Story {index}",
        "evidence": f"Evidence {index}",
        "retrieved_at_utc": "2026-12-14T08:05:00+00:00",
    } for index in range(3)]
    monkeypatch.setattr(ai_pipeline, "fetch_permitted_news_feeds", lambda: {
        "status": "success", "errors": [], "items": items,
    })
    monkeypatch.setattr(ai_pipeline, "_load_existing_ai_evidence", lambda keys: ({}, "not_configured"))
    monkeypatch.setattr(ai_pipeline, "_load_fixture_team_identities", lambda: ({}, "not_configured"))
    calls = []
    monkeypatch.setattr(ai_pipeline, "extract_match_context", lambda *args, **kwargs: (
        calls.append(True) or {"status": "ok", "model": "test-model",
                               "prompt_version": "kfi-match-context-v1",
                               "usage": {"input_tokens": 10, "output_tokens": 2, "total_tokens": 12},
                               "latency_ms": 50, "events": []}
    ))
    persisted = {}
    monkeypatch.setattr(ai_pipeline, "_persist_ai_records", lambda table, records: (
        persisted.setdefault(table, records) and len(records) or len(records)
    ))

    result = ai_pipeline.run_ai_intelligence_cycle()

    assert len(calls) == 1
    assert result["news"]["max_extractions_per_run"] == 1
    assert result["news"]["extraction_attempted"] == 1
    assert result["news"]["budget_deferred"] == 2
    assert result["news"]["extraction_status_counts"]["budget_deferred"] == 2
    assert len(persisted["kfi_ai_news_evidence"]) == 3


def test_team_entity_resolution_supports_operator_approved_unicode_aliases():
    alias_key = ai_pipeline._normalize_team_name("Bayern Munchen")
    known = {alias_key: {("Bayern München", "team-bayern")}}

    result = ai_pipeline._resolve_event_team("Bayern Munchen", known)

    assert result["entity_resolution_status"] == "exact_name_match"
    assert result["canonical_team_name"] == "Bayern München"
    assert result["canonical_team_identity_key"] == "team-bayern"


def test_fixture_team_identity_loader_merges_operator_alias_registry(monkeypatch):
    import psycopg

    monkeypatch.setenv("DATABASE_URL", "postgresql://test.invalid/kfi")

    class FakeConnection:
        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, traceback):
            return False

        def execute(self, query, params=None):
            self.query = query
            return self

        def fetchall(self):
            if "FROM kfi_fixtures" in self.query:
                return [{"team_name": "Manchester United", "identity_key": "team-1"}]
            if "FROM kfi_ai_team_aliases" in self.query:
                return [{"alias_key": "man utd", "canonical_team_name": "Manchester United",
                         "team_identity_key": "team-1"}]
            return []

        def fetchone(self):
            return {"available": True}

    monkeypatch.setattr(psycopg, "connect", lambda *args, **kwargs: FakeConnection())

    known, status = ai_pipeline._load_fixture_team_identities()

    assert status == "available"
    assert ai_pipeline._resolve_event_team("Man Utd", known)["canonical_team_identity_key"] == "team-1"
    assert ai_pipeline._resolve_event_team("Manchester United", known)["canonical_team_name"] == "Manchester United"
