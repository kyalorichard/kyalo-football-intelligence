import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import pandas as pd

from kfi import ai_pipeline
from kfi.ai_intelligence import train_experimental_market_models\nfrom kfi.ai_pipeline import _publication_timestamp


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
