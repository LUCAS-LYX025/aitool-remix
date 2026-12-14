"""Guards for the refresh/news-snapshot half of the content pipeline."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import check_links  # noqa: E402
import fetch_news  # noqa: E402


def test_sections_cover_live_catalogue_and_legacy_mirrors():
    for section in ("aiTools", "aiResources", "techResources", "testTools", "learningSites",
                    "prompts", "skills", "mcps", "openClaw"):
        assert section in check_links.SECTIONS


def test_meaningful_meta_filters_anti_bot_placeholders():
    assert check_links.is_meaningful_meta("OpenAI")
    assert not check_links.is_meaningful_meta("Just a moment")
    assert not check_links.is_meaningful_meta("")
    assert not check_links.is_meaningful_meta("403 Forbidden")


def test_content_changes_reports_only_meaningful_diffs():
    baseline = {"sites": {
        "https://a.example": {"title": "Old Name", "description": "old description"},
        "https://b.example": {"title": "Just a moment", "description": ""},
        "https://c.example": {"title": "Stable", "description": "same"},
    }}
    fresh = {"sites": {
        "https://a.example": {"title": "New Name", "description": "old description"},
        "https://b.example": {"title": "New Name", "description": "new description"},
        "https://c.example": {"title": "Stable", "description": "same"},
        "https://d.example": {"title": "Brand New", "description": "unseen"},
    }}
    changes = check_links.content_changes(fresh, baseline)
    assert changes == [{"url": "https://a.example", "field": "title",
                        "was": "Old Name", "now": "New Name"}]


def test_news_seed_carries_fetch_settings_for_cache_invalidation():
    snapshot = fetch_news.render_snapshot({"quick": [{"title": "x"}], "full": []}, 12)
    assert set(snapshot) == {"quick", "full"}
    assert snapshot["quick"]["meta"] == {"max_per_feed": 12}
    assert snapshot["full"]["events"] == []
    assert snapshot["quick"]["updated_ts"] > 0


def test_workflows_commit_only_review_artifacts():
    link = (ROOT / ".github/workflows/link-check.yml").read_text(encoding="utf-8")
    news = (ROOT / ".github/workflows/news-refresh.yml").read_text(encoding="utf-8")
    discovery = (ROOT / ".github/workflows/content-discovery.yml").read_text(encoding="utf-8")
    assert "--track-content" in link
    assert "content-status.json" in link
    assert "news_seed.json" in news
    assert "news-snapshot.json" not in news  # no unused root copy for the static facade
    assert "discover_tools.py" in discovery
    assert "--create-issue" in discovery
