"""Guards for the refresh/news-snapshot half of the content pipeline."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import check_links  # noqa: E402
import fetch_news  # noqa: E402
import fetch_qa_news_hub  # noqa: E402

sys.path.insert(0, str(ROOT))
from core.pure import news_category, news_quota_select  # noqa: E402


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


def test_hub_seed_bootstrap_balances_columns():
    """Bootstrap picks up to N per news column instead of one column winning."""
    articles = [
        {"title": "GPT 大模型 发布", "summary": ""},
        {"title": "开源 框架 上线", "summary": ""},
        {"title": "融资 并购 新闻", "summary": ""},
    ] * 4
    picked = news_quota_select(articles, 2, news_category)
    counts: dict[str, int] = {}
    for item in picked:
        col = news_category(item)
        counts[col] = counts.get(col, 0) + 1
    assert counts and max(counts.values()) <= 2
    assert len(counts) >= 2


def test_hub_seed_accumulates_without_duplicates():
    """Daily top-up keeps old articles and skips normalized-URL duplicates."""
    existing = [
        {"title": "Old A", "source_url": "https://example.com/a?utm_source=x"},
        {"title": "Old B", "source_url": "https://example.com/b"},
    ]
    fresh = [
        {"title": "New C", "source_url": "https://www.example.com/c"},
        {"title": "Dup A", "source_url": "https://example.com/a?utm_medium=feed"},
    ]
    merged = fetch_qa_news_hub.merge_articles(existing, fresh)
    assert len(merged) == 3
    assert merged[0]["title"] == "New C"  # fresh wins on duplicate URLs
    # Duplicate arrives with a fresh title/cover, so the fresh record wins;
    # only the truly old, unseen article is kept from the previous seed.
    assert {a["title"] for a in merged} == {"Dup A", "Old B", "New C"}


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


def test_news_refresh_uses_pull_request_not_direct_push():
    """#247: main 受 ruleset 保护（GH013），快照刷新必须走 PR，不能直推。"""
    news = (ROOT / ".github/workflows/news-refresh.yml").read_text(encoding="utf-8")
    assert "pull-requests: write" in news, "需要 PR 写权限"
    assert "GH_TOKEN" in news, "需要 gh CLI token"
    assert "gh pr create" in news, "必须开 PR"
    assert "gh pr merge" in news, "必须合并 PR"
    assert "git push origin \"$BRANCH\"" in news, "推到临时分支而非 main"
    # 不能再有裸的 `git push`（那会直推受保护的 main 并被 GH013 拒绝）
    bare_push = [ln.strip() for ln in news.splitlines() if ln.strip() == "git push"]
    assert not bare_push, f"发现直推 main 的命令: {bare_push}"
