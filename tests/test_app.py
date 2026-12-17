"""Application tests: pure helpers + Streamlit AppTest smoke/deep-link coverage.

These tests run the real app script offline: a temporary copy of the app is
created with a fresh, fake news snapshot so no network access is needed.
"""

from __future__ import annotations

import importlib.util
import json
import shutil
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent

pytest.importorskip("streamlit")
import streamlit as st  # noqa: E402
from streamlit.testing.v1 import AppTest  # noqa: E402


# --------------------------------------------------------------------------- #
# Load app.py as a module for pure-function tests
# --------------------------------------------------------------------------- #
@pytest.fixture(scope="session")
def app_module():
    spec = importlib.util.spec_from_file_location("aitool_app", ROOT / "app.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules["aitool_app"] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="session")
def data():
    return json.loads((ROOT / "data.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="session")
def offline_app(tmp_path_factory):
    """Copy the app into a temp dir with fresh snapshot caches (no network)."""
    target = tmp_path_factory.mktemp("aitool-app")
    shutil.copy(ROOT / "app.py", target / "app.py")
    shutil.copy(ROOT / "data.json", target / "data.json")
    shutil.copytree(ROOT / "icons", target / "icons")

    cache = target / ".cache"
    cache.mkdir()
    now = int(time.time())
    event = {
        "id": "ev_1",
        "title": "offline fixture",
        "link": "https://example.com/",
        "published_ts": now,
        "timestamp": now,
        "tier": "A",
        "source": "offline",
        "sources": ["offline"],
        "source_line": "offline",
        "regions": ["CN"],
        "summary": "offline",
        "heat_score": 100,
    }
    (cache / "ai_news_snapshot.json").write_text(
        json.dumps(
            {"quick": {"updated_ts": now, "events": [event]}, "full": {"updated_ts": now, "events": [event]}},
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    (cache / "skill_hotspots_snapshot.json").write_text(
        json.dumps(
            {"updated_ts": now, "groups": [{"category": "offline", "updatedAt": "", "items": []}]},
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    return target


def _app(url_or_path) -> AppTest:
    return AppTest.from_file(str(url_or_path), default_timeout=120)


def _ss(at: AppTest, key: str, default=None):
    # SessionStateProxy.get() is missing on older Streamlit AppTest builds.
    return at.session_state[key] if key in at.session_state else default


# --------------------------------------------------------------------------- #
# Pure helpers
# --------------------------------------------------------------------------- #
def test_compare_price_ignores_prompt_substring(app_module):
    """`pro` must not match prompt / product / professional."""
    for name in ("Prompt 教程", "Product Hunt", "Professional AI"):
        assert app_module._compare_price(
            {"name": name, "tags": [], "description": name}
        ) != "付费", name


def test_compare_price_still_detects_paid_plans(app_module):
    assert app_module._compare_price(
        {"name": "付费工具", "tags": ["订阅制"], "description": "按订阅收费"}
    ) == "付费"
    assert app_module._compare_price(
        {"name": "Pro 版", "tags": [], "description": "Pro plan only"}
    ) == "付费"


def test_compare_price_prefers_explicit_field(app_module):
    item = {"compare": {"price": "免费+付费"}, "tags": ["pro"], "description": "pro"}
    assert app_module._compare_price(item) == "免费+付费"


def test_safe_href_rejects_dangerous_schemes(app_module):
    assert app_module._safe_href("javascript:alert(1)") == "#"
    assert app_module._safe_href("data:text/html,<script>alert(1)</script>") == "#"
    assert app_module._safe_href("ftp://example.com/a") == "#"
    assert app_module._safe_href("https://example.com/?a=1&b=2") == "https://example.com/?a=1&amp;b=2"


def test_parse_github_repo(app_module):
    assert app_module._parse_github_repo("https://github.com/a/b") == ("a", "b")
    assert app_module._parse_github_repo("https://github.com/a/b.git") == ("a", "b")
    assert app_module._parse_github_repo("https://github.com/a/b/tree/main") == ("a", "b")
    assert app_module._parse_github_repo("https://gitlab.com/a/b") is None


def test_build_upcoming_events_skips_expired_and_keeps_all_valid(app_module):
    now = datetime.now(timezone.utc)
    payload = {
        "aiUpcomingEvents": [
            {"title": "past", "target_at": (now - timedelta(days=2)).isoformat()},
            {"title": "soon", "target_at": (now + timedelta(hours=3)).isoformat()},
            *[
                {"title": f"future-{i}", "target_at": (now + timedelta(days=10 + i)).isoformat()}
                for i in range(12)
            ],
        ]
    }
    events = app_module._build_upcoming_events(payload)
    titles = [e["title"] for e in events]
    assert "past" not in titles
    # 13 valid events must not be silently truncated to 8 anymore.
    assert len(events) == 13


def test_filter_items_matches_name_description_tags(app_module, data):
    items = data["aiTools"]
    by_name = app_module.filter_items(items, "ChatGPT", None)
    assert by_name and all("chatgpt" in app_module.text_blob(i) for i in by_name)
    assert app_module.filter_items(items, "  ", None) == items
    only_images = app_module.filter_items(items, "", "AI图像")
    assert only_images and all(i["category"] == "AI图像" for i in only_images)


# --------------------------------------------------------------------------- #
# News tab (前线快报) regression tests
# --------------------------------------------------------------------------- #
PLAIN_RSS = """<?xml version="1.0"?><rss version="2.0"><channel><title>t</title>
<item><title>First post</title><link>https://a.example/1</link><pubDate>Mon, 30 Nov 2026 06:00:00 GMT</pubDate></item>
<item><title>Second post</title><link>https://a.example/2</link><pubDate>Mon, 30 Nov 2026 05:00:00 GMT</pubDate></item>
</channel></rss>"""

NS_RSS = """<?xml version="1.0"?><rss xmlns:dc="http://purl.org/dc/elements/1.1/" version="2.0">
<channel><title>t</title>
<item><title>First post</title><link>https://a.example/1</link><dc:date>2026-11-30T06:00:00Z</dc:date></item>
<item><title>Second post</title><link>https://a.example/2</link><dc:date>2026-11-30T05:00:00Z</dc:date></item>
</channel></rss>"""

FEED = {"name": "Test源", "url": "https://example.com/rss.xml", "tier": "S", "weight": 700, "region": "CN"}


def test_parse_feed_items_plain_rss_is_not_visited_twice(app_module, monkeypatch):
    """findall('item') + findall('{*}item') used to duplicate every entry (#9)."""
    monkeypatch.setattr(app_module, "_fetch_text", lambda url, timeout=6.0: PLAIN_RSS)
    items = app_module._parse_feed_items(dict(FEED), max_items=10)
    assert len(items) == 2, "each plain-RSS item must appear exactly once"
    assert len({x["link"] for x in items}) == 2


def test_parse_feed_items_namespaced_rss(app_module, monkeypatch):
    monkeypatch.setattr(app_module, "_fetch_text", lambda url, timeout=6.0: NS_RSS)
    items = app_module._parse_feed_items(dict(FEED), max_items=10)
    assert len(items) == 2


def test_parse_feed_items_dedupes_repeated_links(app_module, monkeypatch):
    doubled = PLAIN_RSS.replace("</channel>", "</channel>")  # same feed parsed twice below
    monkeypatch.setattr(app_module, "_fetch_text", lambda url, timeout=6.0: doubled)
    first = app_module._parse_feed_items(dict(FEED), max_items=10)
    assert len(first) == 2
    # Same links arriving from a second pass must not accumulate (#9 hardening).
    seen = {x["link"] for x in first}
    second = app_module._parse_feed_items(dict(FEED), max_items=10)
    assert {x["link"] for x in second} == seen


def test_relative_news_time_future_is_unknown(app_module):
    now = datetime.now(timezone.utc).timestamp()
    assert app_module._relative_news_time(now + 8 * 3600) == "时间未知"
    assert app_module._relative_news_time(now - 90) == "1 分钟前"
    assert app_module._relative_news_time(0) == "时间未知"


def test_build_news_events_clamps_future_timestamps(app_module):
    now = datetime.now(timezone.utc).timestamp()
    raw = {
        "title": "future news", "link": "https://x/1", "summary": "s",
        "source": "Src", "tier": "A", "source_weight": 500, "region": "CN",
        "published_at": "时间未知", "summary": "s",
        "timestamp": now + 8 * 3600,
    }
    events = app_module._build_news_events([raw])
    assert events and events[0]["relative_time"] == "时间未知"


def _ev(title, ts, sources=("S",), regions=("CN",)):
    return {
        "id": title, "title": title, "summary": "", "source": sources[0],
        "sources": list(sources), "source_line": " | ".join(sources),
        "regions": list(regions), "tier": "A", "heat_score": 100,
        "published_at": "", "relative_time": "", "timestamp": ts,
        "mentions": 1, "source_mentions": len(sources), "related_count": 0,
        "is_breaking": False, "is_just": False, "hot_emoji": "", "emotion_tag": "",
    }


def test_filter_news_events_unknown_time_excluded_from_windows(app_module):
    now = datetime.now(timezone.utc).timestamp()
    events = [_ev("old", now - 300 * 86400), _ev("unknown", 0.0)]
    kept = app_module._filter_news_events(
        events, keyword="", keep_seconds=86400, selected_sources=None, selected_regions=None, now_ts=now
    )
    assert [e["title"] for e in kept] == [], "both must be excluded from the 24h window"
    kept_all = app_module._filter_news_events(
        events, keyword="", keep_seconds=None, selected_sources=None, selected_regions=None, now_ts=now
    )
    assert [e["title"] for e in kept_all] == ["old", "unknown"]


def test_filter_news_events_empty_selection_means_no_filter(app_module):
    now = datetime.now(timezone.utc).timestamp()
    events = [_ev("a", now), _ev("b", now, sources=("T",), regions=("US",))]
    kept = app_module._filter_news_events(
        events, keyword="", keep_seconds=None, selected_sources=[], selected_regions=[], now_ts=now
    )
    assert [e["title"] for e in kept] == ["a", "b"]
    kept_src = app_module._filter_news_events(
        events, keyword="", keep_seconds=None, selected_sources=["T"], selected_regions=None, now_ts=now
    )
    assert [e["title"] for e in kept_src] == ["b"]


def test_reconcile_news_options_adds_new_and_drops_gone(app_module):
    # New source discovered by auto-refresh: must be auto-selected (#11).
    seen, sel = app_module._reconcile_news_options(["A", "B", "C"], ["A", "B"], ["A", "B"])
    assert seen == ["A", "B", "C"] and sel == ["A", "B", "C"]
    # Vanished source: dropped from both tracking and selection.
    seen, sel = app_module._reconcile_news_options(["A", "B"], ["A", "B", "C"], ["A", "B", "C"])
    assert seen == ["A", "B"] and sel == ["A", "B"]
    # Explicit user deselection must survive an unchanged option set.
    seen, sel = app_module._reconcile_news_options(["A", "B", "C"], ["A", "B", "C"], ["A"])
    assert seen == ["A", "B", "C"] and sel == ["A"]
    # First render: widget not yet instantiated -> default= takes over.
    seen, sel = app_module._reconcile_news_options(["A", "B"], None, None)
    assert seen == ["A", "B"] and sel is None


def test_news_snapshot_meta_gate(app_module, monkeypatch, tmp_path):
    """Snapshots produced with different fetch settings must not be reused (#13)."""
    now = int(time.time())
    snap = tmp_path / "ai_news_snapshot.json"
    snap.write_text(json.dumps(
        {"quick": {"updated_ts": now, "events": [{"title": "x"}], "meta": {"max_per_feed": 8}}},
        ensure_ascii=False,
    ), encoding="utf-8")
    monkeypatch.setattr(app_module, "NEWS_SNAPSHOT_PATH", snap)
    assert app_module._read_news_snapshot(False, max_age_seconds=900, max_per_feed=8) == [{"title": "x"}]
    assert app_module._read_news_snapshot(False, max_age_seconds=900, max_per_feed=12) is None
    # Legacy snapshots without meta stay compatible.
    legacy = tmp_path / "legacy.json"
    legacy.write_text(json.dumps({"quick": {"updated_ts": now, "events": [{"title": "y"}]}}), encoding="utf-8")
    monkeypatch.setattr(app_module, "NEWS_SNAPSHOT_PATH", legacy)
    assert app_module._read_news_snapshot(False, max_age_seconds=900, max_per_feed=99) == [{"title": "y"}]


# --------------------------------------------------------------------------- #
# AppTest coverage
# --------------------------------------------------------------------------- #
def test_cold_start_has_no_exception(offline_app):
    at = _app(offline_app / "app.py")
    at.run()
    assert not at.exception, [str(e.value) for e in at.exception]
    # #169: 门面是 AI资源库，实时快报虽然排在 tab 首位但不再抢首屏。
    assert at.radio[0].value == "AI资源库"


def test_deep_link_restores_tab_keyword_and_category(offline_app):
    at = _app(offline_app / "app.py")
    at.query_params["tab"] = "技术资源库"
    at.query_params["q"] = "selenium"
    at.query_params["category"] = "性能测试工具"
    at.run()

    assert not at.exception, [str(e.value) for e in at.exception]
    assert at.radio[0].value == "技术资源库", "?tab= must select the section"
    assert _ss(at, "search") == "selenium", "?q= must survive the radio update"
    assert _ss(at, "category_by_tab", {}).get("技术资源库") == "测试工具", "旧原子分类深链应解析到大分类"


def test_deep_link_opens_about_us_section(offline_app, data):
    ann_id = data["announcement"]["sections"][0]["id"]
    at = _app(offline_app / "app.py")
    at.query_params["tab"] = "关于我们"
    at.query_params["ann"] = ann_id
    at.run()

    assert not at.exception, [str(e.value) for e in at.exception]
    assert at.radio[0].value == "关于我们"
    assert _ss(at, "ann_section") == ann_id


def test_switching_section_clears_keyword(offline_app):
    at = _app(offline_app / "app.py")
    at.run()
    at.radio[0].set_value("AI资源库")
    at.run()

    assert not at.exception, [str(e.value) for e in at.exception]
    assert at.radio[0].value == "AI资源库"
    assert _ss(at, "search") == ""


def test_new_feature_tabs_render_without_exception(offline_app):
    for tab in ("方案中心",):
        at = _app(offline_app / "app.py")
        at.query_params["tab"] = tab
        at.run()
        assert not at.exception, (tab, [str(e.value) for e in at.exception])
        assert at.radio[0].value == tab


def test_category_groups_follow_directory_order(app_module):
    """#166: 右侧板块顺序必须等于左侧目录 categories 顺序，不是数量倒序。"""
    items = [
        {"name": "z", "category": "小分类"},   # 数量少
        {"name": "a", "category": "大分类"},   # 数量多
        {"name": "b", "category": "大分类"},
        {"name": "c", "category": "中分类"},
    ]
    # 目录顺序刻意与数量倒序相反：小分类排第一、大分类排最后
    categories = ["小分类", "中分类", "大分类"]
    groups = app_module._category_groups(items, categories)
    assert [cat for cat, _ in groups] == ["小分类", "中分类", "大分类"]

    # 目录里没列出的分类兜底到末尾
    groups2 = app_module._category_groups(
        items + [{"name": "x", "category": "未登记"}], ["小分类", "中分类", "大分类"]
    )
    assert [cat for cat, _ in groups2][-1] == "未登记"

    # 不传 categories 时保持向后兼容（数量倒序）
    groups3 = app_module._category_groups(items)
    assert groups3[0][0] == "大分类"


def test_tool_cards_render_in_one_grid_block(offline_app):
    """Tool cards ship as ONE block-level grid wrapper (#19/#137/#145).

    AI资源库 栏现在按分类拆成多个板块，每块一个 .mini-grid；其他栏目仍是 .card-grid。

    #137 replaced the hard-coded st.columns(3) with a CSS grid so the column
    count can respond to the viewport. The block-level <div> still matters:
    st.markdown routes HTML through markdown-it, so a block starting with an
    inline <a> gets split into <p><a></a></p> plus unwrapped siblings.
    """
    at = _app(offline_app / "app.py")
    at.run()
    at.radio[0].set_value("AI资源库")
    at.run()

    assert not at.exception, [str(e.value) for e in at.exception]
    # NB: match the HTML attribute, not the CSS selector — both strings also
    # appear inside <style> blocks.
    grid_blocks = [m for m in at.markdown if "class='mini-grid'" in str(m.value)]
    assert grid_blocks, "AI资源库 cards must render inside a .mini-grid block"
    assert "class='mini-card'" in str(grid_blocks[0].value), "each card needs its own .mini-card"
    assert str(grid_blocks[0].value).startswith("<section class='tool-section"), (
        "the grid wrapper must be a block-level div or markdown-it breaks the "
        "first card's link"
    )


def test_ai_tools_data_grew_with_2026_tools(offline_app, data):
    """Agent/coding categories must carry the 2026 mainstream tools (#18)."""
    tools = {t["name"] for t in data["aiTools"]}
    for required in ("Manus", "Claude Code", "OpenAI Codex", "Suno", "Grok", "Gamma", "Dify"):
        assert required in tools, f"{required} missing from aiTools"
    agents = [t for t in data["aiTools"] if t["category"] == "AI智能体"]
    assert len(agents) >= 10, "智能体 category should no longer be a stub"


def test_news_tab_renders_filters_and_auto_refresh_fragment(offline_app):
    """News tab must render its filter widgets inside the fragment body (#10/#11)."""
    at = _app(offline_app / "app.py")
    at.query_params["tab"] = "🚀 前线快报"
    at.run()
    assert not at.exception, [str(e.value) for e in at.exception]
    labels = {m.label for m in at.multiselect}
    assert {"来源筛选", "区域筛选"} <= labels
    src = next(m for m in at.multiselect if m.label == "来源筛选")
    assert len(src.value) >= 1, "sources discovered on first render must be selected"
    # #214: 刷新按钮移到主内容区关键词筛选右侧，侧栏整块移除。
    assert any(b.label == "立即刷新快报" for b in at.button), "刷新按钮要在主内容区"


def test_news_sidebar_removed_and_refresh_in_main(offline_app):
    """#214: 侧栏「快报设置」整块移除，刷新按钮移到主内容区且点击可触发刷新。"""
    at = _app(offline_app / "app.py")
    at.query_params["tab"] = "🚀 前线快报"
    at.run()
    assert not at.exception, [str(e.value) for e in at.exception]
    # 侧栏不再有任何控件（快报 tab 无侧栏；其他 tab 的侧栏控件不会渲染）。
    assert not at.sidebar.button, "侧栏不应再有刷新按钮"
    assert not at.sidebar.markdown, "侧栏不应再有「快报设置」标题"
    assert not at.slider, "数量滑块不应再出现"
    assert not any(s.label == "信息量" for s in at.selectbox), "信息量预设已移除"
    assert not any(t.label == "极速模式（推荐）" for t in at.toggle), "极速模式开关已移除"
    assert not any(e.label == "高级设置（数量微调）" for e in at.expander), "高级设置折叠区已移除"
    # 刷新按钮在主内容区，点击后 nonce 自增并触发重新拉取。
    refresh = next((b for b in at.button if b.label == "立即刷新快报"), None)
    assert refresh is not None, "主内容区要有刷新按钮"
    before = int(_ss(at, "news_nonce", 0))
    refresh.click()
    at.run()
    assert not at.exception, [str(e.value) for e in at.exception]
    assert int(_ss(at, "news_nonce", 0)) == before + 1, "点击刷新应递增 nonce"


def test_news_digest_pagination(offline_app):
    """#212: many events are paged in the digest instead of being truncated."""
    cache = offline_app / ".cache" / "ai_news_snapshot.json"
    raw = json.loads(cache.read_text(encoding="utf-8"))
    now = int(time.time())
    events = [
        {
            "id": f"ev_{i}",
            "title": f"offline subscription story {i}",
            "link": f"https://example.com/story/{i}",
            "published_ts": now - i * 60,
            "timestamp": now - i * 60,
            "tier": "A",
            "source": "offline",
            "sources": ["offline"],
            "source_line": "offline",
            "regions": ["CN"],
            "summary": f"offline summary {i}",
            "heat_score": 100 - i,
        }
        for i in range(1, 46)
    ]
    for bucket in ("quick", "full"):
        raw[bucket]["updated_ts"] = now
        raw[bucket]["events"] = events
    cache.write_text(json.dumps(raw, ensure_ascii=False), encoding="utf-8")

    # fetch_ai_news is @st.cache_data; drop earlier fixture snapshots from cache.
    st.cache_data.clear()
    at = _app(offline_app / "app.py")
    at.query_params["tab"] = "🚀 前线快报"
    at.run()
    assert not at.exception, [str(e.value) for e in at.exception]
    assert _ss(at, "news_digest_page", 1) == 1
    next_buttons = [b for b in at.button if b.label == "›"]
    assert len(next_buttons) >= 2, "热榜与每日快讯都要有分页按钮"
    # 渲染顺序：热榜 → Claude（本用例无匹配，不分页）→ 每日快讯，最后一个 › 属于每日快讯。
    next_buttons[-1].click()
    at.run()
    assert not at.exception, [str(e.value) for e in at.exception]
    assert _ss(at, "news_digest_page") == 2
    # 三个板块都分页：热榜、Claude/Codex 专栏各有自己的页码状态。
    assert _ss(at, "news_hot_page", 1) == 1
    assert _ss(at, "news_agent_page", 1) == 1
    st.cache_data.clear()


def test_news_page_window_keeps_first_last_and_current(app_module):
    """#213: pager shows first/last page plus a window around current."""
    window = app_module.news_page_window
    assert window(1, 3438) == [1, 2, 3, 4, 5, "…", 3438]
    assert window(100, 3438) == [1, "…", 98, 99, 100, 101, 102, "…", 3438]
    assert window(3438, 3438)[-1] == 3438
    assert window(3, 4) == [1, 2, 3, 4]


def test_normalize_news_url_and_dedupe(app_module):
    """Cross-source duplicates are merged before clustering."""
    normalize = app_module.normalize_news_url
    assert normalize("https://www.Example.com/a/?utm_source=x&b=2") == "https://example.com/a?b=2"
    assert normalize("http://example.com/a/") == "http://example.com/a"
    items = [
        {"title": "Same Story", "link": "https://example.com/a?utm_source=x"},
        {"title": "Same Story", "link": "https://www.example.com/a"},
        {"title": "Other", "link": "https://example.com/b"},
    ]
    assert len(app_module.dedupe_news_items(items)) == 2


def test_qa_news_hub_items_maps_subscription_articles(app_module):
    articles = [
        {
            "title": "订阅源文章",
            "source_url": "https://juejin.cn/post/1?utm_source=x",
            "source_name": "掘金",
            "published_at": "2026-12-14T00:00:00.000Z",
            "summary": "<p>摘要</p>",
            "cover_image": "https://img.example.com/cover.jpg",
            "via_subscription": "sub_1",
        },
        {"title": "无链接", "source_url": "", "via_subscription": "sub_1"},
    ]
    items = app_module.qa_news_hub_items(articles)
    assert len(items) == 1
    item = items[0]
    assert item["source"] == "掘金"
    assert item["source_type"] == "subscription"
    assert item["link"] == "https://juejin.cn/post/1?utm_source=x"
    assert item["summary"] == "摘要"
    assert item["image"] == "https://img.example.com/cover.jpg"
    assert item["timestamp"] > 0


def test_merge_subscription_events_skips_existing_story(app_module):
    now = datetime.now(timezone.utc).timestamp()
    events = [{
        "id": "ev_1",
        "title": "Same Story",
        "link": "https://example.com/a",
        "sources": ["A"],
        "timestamp": now,
    }]
    hub = app_module.qa_news_hub_items([{
        "title": "Same Story",
        "source_url": "https://www.example.com/a?utm_source=x",
        "source_name": "B",
        "published_at": datetime.fromtimestamp(now, tz=timezone.utc).isoformat(),
        "summary": "dup",
    }], limit=5)
    assert app_module._merge_subscription_events(events, hub) == events

    fresh = app_module.qa_news_hub_items([{
        "title": "Fresh Story",
        "source_url": "https://example.com/fresh",
        "source_name": "B",
        "published_at": datetime.fromtimestamp(now, tz=timezone.utc).isoformat(),
        "summary": "new",
    }], limit=5)
    merged = app_module._merge_subscription_events(events, fresh)
    assert len(merged) == 2
    assert [str(e["id"]) for e in merged] == ["ev_1", "ev_2"]
    assert merged[1]["title"] == "Fresh Story"


def test_news_tab_deep_link_keyword(offline_app):
    at = _app(offline_app / "app.py")
    at.query_params["tab"] = "🚀 前线快报"
    at.query_params["q"] = "offline"
    at.run()
    assert not at.exception, [str(e.value) for e in at.exception]
    values = [t.value for t in at.text_input]
    assert "offline" in values, "?q= on the news tab must prefill 关键词筛选"


@pytest.mark.parametrize(
    "tab",
    ["AI资源库", "技术资源库"],
)
def test_every_tool_section_renders(offline_app, tab):
    """Guards the st.pills compatibility fix: 1.37 has no st.pills at all."""
    at = _app(offline_app / "app.py")
    at.run()
    at.radio[0].set_value(tab)
    at.run()
    assert not at.exception, [f"{tab}: {e.value}" for e in at.exception]


def test_hero_quick_tiles_match_tab_names(app_module):
    """四个快捷入口与顶栏 tab 一一对应：前线快报/方案中心/技术资源库/开源项目探索，
    不再用旧称「热门工具 / 场景配方」，且都落到对应栏目。"""
    data = json.loads((ROOT / "data.json").read_text(encoding="utf-8"))
    html = app_module._hero_after_search(data)
    assert html.count("feature-tile") == 4, "四个快捷入口都要在"
    for name in ("前线快报", "方案中心", "技术资源库", "开源项目探索"):
        assert name in html, f"{name} 入口要与顶栏 tab 名一致"
    assert "热门工具" not in html, "旧的「热门工具」入口名不应再出现"
    assert "场景配方" not in html, "旧的「场景配方」入口名不应再出现"
    assert "每日快讯" not in html, "旧的「每日快讯」入口名不应再出现"
    assert "提示词库" not in html, "旧的「提示词库」入口名不应再出现"
    # 技术资源库入口落到技术资源库栏目，不再带 AI提示指令 分类
    assert "tab=%E6%8A%80%E6%9C%AF%E8%B5%84%E6%BA%90%E5%BA%93" in html, "技术资源库入口要跳技术资源库栏目"
    assert "category=AI%E6%8F%90%E7%A4%BA%E6%8C%87%E4%BB%A4" not in html, "入口不再带旧分类深链"
    assert "tab=%E5%BC%80%E6%BA%90%E9%A1%B9%E7%9B%AE%E6%8E%A2%E7%B4%A2" in html, "开源项目探索入口要跳开源探索栏目"
    assert "tab=%E6%96%B9%E6%A1%88%E4%B8%AD%E5%BF%83" in html, "第二格快捷入口要跳方案中心"
    assert ">AI资源库</a>" not in html and ">AI资源库</span>" not in html, "快捷入口不再叫 AI资源库"


def test_category_selector_falls_back_without_pills(app_module, monkeypatch):
    """Simulate Streamlit 1.37 (no st.pills) and check the radio fallback path."""
    calls = {}

    class FakeState(dict):
        pass

    monkeypatch.setattr(app_module.st, "session_state", FakeState({"category_test": "全部"}))
    monkeypatch.delattr(app_module.st, "pills", raising=False)

    def fake_radio(label, options, **kwargs):
        calls["label"] = label
        calls["options"] = options
        calls["kwargs"] = kwargs
        return options[0]

    monkeypatch.setattr(app_module.st, "radio", fake_radio)
    selected = app_module._category_selector("t 子标签", ["全部", "A", "B"], "category_test")

    assert selected == "全部"
    assert calls["options"] == ["全部", "A", "B"]
    assert calls["kwargs"].get("key") == "category_test"
    assert calls["kwargs"].get("horizontal") is True


def test_l2_spotlight_head_unified_across_secondary_tabs(offline_app):
    """#160/#211: 所有次级栏目（含关于我们）统一 L2 聚焦头，首页 hero 不受影响。"""
    for tab in ("技术资源库", "方案中心", "关于我们"):
        at = _app(offline_app / "app.py")
        at.query_params["tab"] = tab
        at.run()
        assert not at.exception, (tab, [str(e.value) for e in at.exception])
        heads = [m for m in at.markdown if "<header class='spotlight'" in str(m.value)]
        assert len(heads) == 1, (tab, len(heads))
        assert "spotlight-title" in str(heads[0].value)
        assert f"data-spotlight='{tab}'" in str(heads[0].value)


@pytest.mark.parametrize("gone", ["MCP", "Prompt", "OpenClaw", "Skill"])
def test_merged_tabs_left_the_top_nav_but_keep_their_old_deep_links(offline_app, gone):
    """MCP / Prompt / OpenClaw / Skill 已迁到「AI资源库」大分类，顶栏不再有这些入口；
    老书签 ?tab=MCP、?tab=Skill 之类仍要落到「AI资源库 + 同名分类」。"""
    at = _app(offline_app / "app.py")
    at.run()
    assert gone not in list(at.radio[0].options), f"顶栏还留着 {gone} 入口"

    at = _app(offline_app / "app.py")
    at.query_params["tab"] = gone
    at.run()
    assert not at.exception, [str(e.value) for e in at.exception]
    assert at.radio[0].value == "AI资源库", f"老 {gone} 链接要落到 AI资源库"
    expected = {"Prompt": "AI提示指令"}.get(gone, gone)
    assert at.session_state["category_AI资源库"] == expected, f"且预选 {expected} 分类"


def test_subfilter_cards_pre_rendered_with_markers(offline_app):
    """#163: Streamlit 板块把全量卡片都渲染出来并带子分类标记，
    供前端就地显隐（不 rerun）；超出预览的初始 hidden。"""
    at = _app(offline_app / "app.py")
    at.query_params["tab"] = "AI资源库"
    at.run()
    assert not at.exception, [str(e.value) for e in at.exception]
    marked = [m for m in at.markdown if "data-subs=" in str(m.value) and "data-idx=" in str(m.value)]
    assert marked, "应有带子分类标记的卡片"
    blob = str(marked[0].value)
    assert "data-idx=" in blob
    assert "hidden" in blob, "超出预览数 / 不匹配当前子项的卡片初始 hidden"
    assert "data-sub-current=" in blob or any("data-sub-current=" in str(m.value) for m in at.markdown)


def test_software_testing_all_groups_every_left_side_category(offline_app):
    """#168/#195: 技术资源库的「全部」按左侧目录 12 个分类铺开板块。"""
    at = _app(offline_app / "app.py")
    at.query_params["tab"] = "技术资源库"
    at.run()
    assert not at.exception, [str(e.value) for e in at.exception]
    sections = [m for m in at.markdown if "data-section='cat:" in str(m.value)]
    assert len(sections) == 9, "九大分类各渲染一个板块"
    assert _ss(at, "category_by_tab", {}).get("技术资源库") == "全部"


def test_compare_switcher_picks_one_kind_at_a_time(offline_app):
    """#170: 两个对比面板改成选项切换，默认测试工具，选中项按 kind 隔离。"""
    at = _app(offline_app / "app.py")
    at.query_params["tab"] = "技术资源库"
    at.run()
    assert not at.exception, [str(e.value) for e in at.exception]
    assert _ss(at, "compare_kind_技术资源库") == "测试工具对比"
    assert "compare_selection_技术资源库_tool" in at.session_state
    assert "compare_selection_技术资源库_learning" not in at.session_state


def test_pick_news_image_prefers_media_thumbnail(app_module):
    """#197: 封面图优先 media:*, 其次正文首个 <img>, logo/图标不当作封面。"""
    import xml.etree.ElementTree as ET

    pick = app_module._pick_news_image

    rss = (
        '<item xmlns:media="http://search.yahoo.com/mrss/">'
        "<title>T</title>"
        '<description>&lt;img src="/img/cover.jpg"&gt;</description>'
        '<media:thumbnail url="https://cdn.example.com/thumb.png"/>'
        "</item>"
    )
    assert pick(ET.fromstring(rss), "", "https://example.com/") == "https://cdn.example.com/thumb.png"

    body_only = ET.fromstring('<item><description>&lt;img src="/img/a.png"&gt;</description></item>')
    assert pick(body_only, "", "https://example.com/") == "https://example.com/img/a.png"

    logo = ET.fromstring('<item><description>&lt;img src="/static/logo.png"&gt;</description></item>')
    assert pick(logo, "", "https://example.com/") == ""

    assert pick(ET.fromstring("<item><title>T</title></item>"), "", "") == ""


def test_news_category_covers_six_tabs(app_module):
    """#198: 每日快讯分五类 + 全部，关键词分流要落到对应分类。"""
    cats = app_module.NEWS_CATEGORIES
    assert cats[0] == "全部" and len(cats) == 6
    cls = app_module._news_category
    assert cls({"title": "OpenAI releases GPT-5.2 with longer context", "summary": ""}) == "大模型"
    assert cls({"title": "arXiv paper proposes a new benchmark", "summary": "实验结果"}) == "研究论文"
    assert cls({"title": "开源 agent 框架上线 GitHub", "summary": ""}) == "开源工具"
    assert cls({"title": "某公司完成 3 亿融资，估值翻倍", "summary": ""}) == "行业动态"
    assert cls({"title": "无关键词的一条快讯", "summary": ""}) == "行业动态"


# --------------------------------------------------------------------------- #
# #200 平替雷达
# --------------------------------------------------------------------------- #
def test_alternatives_normalized_and_filtered(app_module, data):
    groups = app_module.normalized_alternatives(data)
    assert len(groups) >= 8
    assert all(g["target"]["name"] and g["substitutes"] and g["reason"] for g in groups)
    names = [g["target"]["name"] for g in groups]
    assert "ChatGPT" in names and "Midjourney" in names
    # 关键词命中 target
    assert any(g["target"]["name"] == "ChatGPT" for g in app_module.filter_alternatives(groups, "ChatGPT"))
    # 关键词命中 substitute（DeepSeek 是 ChatGPT 的平替）
    assert any(g["target"]["name"] == "ChatGPT" for g in app_module.filter_alternatives(groups, "DeepSeek"))
    # 分类过滤：Midjourney 归在 AI图像
    cats = app_module.alternative_categories(groups)
    assert "AI图像" in cats
    assert any(g["target"]["name"] == "Midjourney" for g in app_module.filter_alternatives(groups, "", "AI图像"))
    assert app_module.filter_alternatives(groups, "", "不存在的分类") == []


def test_alternatives_reverse_lookup(app_module, data):
    groups = app_module.normalized_alternatives(data)
    back = app_module.reverse_alternatives(groups, "DeepSeek")
    targets = {g["target"]["name"] for g in back}
    assert "ChatGPT" in targets and "Claude" in targets
    assert app_module.reverse_alternatives(groups, "") == []


def test_alternatives_all_ids_reference_real_items(app_module, data):
    item_keys = ["aiTools", "aiResources", "techResources", "testTools", "learningSites",
                 "devResources", "archResources", "opsResources"]
    known = {t["id"] for key in item_keys for t in data.get(key, [])}
    for g in app_module.normalized_alternatives(data):
        assert g["target"]["id"] in known
        for s in g["substitutes"]:
            assert s["id"] in known


def test_alternatives_is_a_workbench_view(app_module):
    assert "平替雷达" in app_module.WORKBENCH_VIEWS
    assert app_module.ALTERNATIVES_TAB == "平替雷达"


def test_alternatives_view_renders_without_exception(offline_app, app_module, data):
    at = _app(offline_app / "app.py")
    at.query_params["tab"] = "方案中心"
    at.run()
    assert not at.exception, [str(e.value) for e in at.exception]
    # 渲染函数本身无异常（可视化断言交给静态端 jsdom / E2E）
    app_module.render_alternatives_tab(data)


# --------------------------------------------------------------------------- #
# #201 对比表导出 + 核验时间可见化
# --------------------------------------------------------------------------- #
def test_comparison_markdown_renders_gfm_table(app_module):
    md = app_module.comparison_markdown(
        ["ChatGPT", "Claude"],
        [["价格", "免费+付费", "免费+付费"], ["开源", "否|待定", "否"], ["适用场景", "问答\n写作", "编码"]],
        title="工具横向对比",
        note="对比对象：ChatGPT、Claude。",
    )
    lines = md.splitlines()
    assert lines[0] == "# 工具横向对比"
    assert "对比对象：ChatGPT、Claude。" in lines
    assert "| 对比维度 | ChatGPT | Claude |" in lines
    assert "| --- | --- | --- |" in lines
    # 管道符转义、换行折叠成空格
    assert "否\\|待定" in md
    assert "问答 写作" in md
    # 反斜杠先转义，避免 CodeQL incomplete-escaping 告警
    assert "C:\\\\path" in app_module.comparison_markdown(
        ["X"], [["路径", "C:\\path"]]
    )
    assert "数据来源" in md and "仅供参考" in md
    assert md.endswith("\n")


def test_comparison_markdown_handles_empty(app_module):
    md = app_module.comparison_markdown([], [], title="空对比")
    assert "（暂无对比数据）" in md
    assert "# 空对比" in md


def test_snapshot_date_text(app_module):
    assert app_module.snapshot_date_text("2026-12-08T08:47:46Z") == "2026-12-08"
    assert app_module.snapshot_date_text("2026-12-08 08:47:46") == "2026-12-08"
    assert app_module.snapshot_date_text("not-a-date") == ""
    assert app_module.snapshot_date_text("") == ""


def test_hero_omits_snapshot_date(app_module, offline_app, data):
    # #247: hero 不再展示核验日期，也不再展示「共收录 N 个资源 · 每周自动巡检链接」。
    checked = app_module.load_link_status().get("checkedAt", "")
    assert app_module.snapshot_date_text(checked), "fixture link-status.json should carry a valid checkedAt"
    hero = app_module._hero_after_search(data)
    assert "最近核验" not in hero
    assert "每周自动巡检链接" not in hero
    assert "hero-total" not in hero
    assert "共收录" not in hero


# --------------------------------------------------------------------------- #
# #202 场景配方：角色筛选 + 执行进度
# --------------------------------------------------------------------------- #
def test_recipe_roles_and_filter(app_module, data):
    recipes = data["recipes"]
    roles = app_module.recipe_roles(recipes)
    assert "测试工程师" in roles and "产品经理" in roles
    assert len(roles) == len(set(roles))  # 去重
    # 角色过滤
    qa = app_module.filter_recipes(recipes, role="测试工程师")
    assert qa and all("测试工程师" in r.get("roles", []) for r in qa)
    # 角色 + 关键词 + 分类组合
    combo = app_module.filter_recipes(recipes, keyword="接口", category="接口测试", role="测试工程师")
    assert any(r["scene"] == "接口自动化测试" for r in combo)
    assert app_module.filter_recipes(recipes, role="不存在的角色") == []
    assert len(app_module.filter_recipes(recipes, role="全部")) == len(recipes)


def test_recipe_progress_stats(app_module, data):
    recipe = data["recipes"][0]
    ident = recipe["id"]
    total = len(recipe.get("checklist", []))
    assert total > 0
    assert app_module.recipe_progress(recipe, {}) == {"done": 0, "total": total, "percent": 0}
    marks = {ident: {"0": True, "1": True}}
    stats = app_module.recipe_progress(recipe, marks)
    assert stats["done"] == 2 and stats["total"] == total
    assert stats["percent"] == int(2 * 100 / total)
    # 容忍脏数据（list 形态、None）
    assert app_module.recipe_progress(recipe, {ident: [True, False]})["done"] == 1
    assert app_module.recipe_progress(recipe, None)["done"] == 0


def test_recipe_role_is_rendered_in_workbench(offline_app, app_module, data):
    # 方案中心默认落在场景配方视图，渲染无异常；角色筛选下拉由 recipe_role key 驱动。
    at = _app(offline_app / "app.py")
    at.query_params["tab"] = "方案中心"
    at.run()
    assert not at.exception, [str(e.value) for e in at.exception]
    # session_state 里预置角色选择后，渲染函数仍可用（过滤口径由 core 覆盖）。
    at.session_state["recipe_role"] = "测试工程师"
    app_module.render_recipe_tab(data)
    assert not at.exception, [str(e.value) for e in at.exception]


# --------------------------------------------------------------------------- #
# #203 每日发现 + 学习路径
# --------------------------------------------------------------------------- #
def test_daily_picks_is_deterministic_and_unique(app_module, data):
    items = data["aiTools"]
    a = app_module.daily_picks(items, "2026-12-12", 3)
    b = app_module.daily_picks(items, "2026-12-12", 3)
    c = app_module.daily_picks(items, "2026-12-13", 3)
    assert [x["name"] for x in a] == [x["name"] for x in b]
    assert len({x["id"] for x in a}) == len(a) == 3
    assert [x["name"] for x in a] != [x["name"] for x in c]
    assert app_module.daily_picks([], "2026-12-12", 3) == []
    assert app_module.daily_picks(items, "2026-12-12", 0) == []


def test_learning_paths_reference_real_items(app_module, data):
    paths = app_module.normalized_learning_paths(data)
    assert len(paths) >= 3
    item_keys = ["aiTools", "aiResources", "techResources", "testTools", "learningSites",
                 "devResources", "archResources", "opsResources"]
    known_ids = {str(t["id"]) for key in item_keys for t in data.get(key, [])}
    recipe_ids = {str(r["id"]) for r in data.get("recipes", [])}
    for path in paths:
        assert path["title"] and path["steps"]
        for step in path["steps"]:
            assert step["label"]
            assert step["id"] in known_ids | recipe_ids
            assert step["kind"] in {"tool", "learning", "recipe", "site"}


def test_new_workbench_views_registered(app_module):
    assert app_module.DISCOVER_TAB == "每日发现"
    assert app_module.PATHS_TAB == "学习路径"
    assert "每日发现" in app_module.WORKBENCH_VIEWS
    assert "学习路径" in app_module.WORKBENCH_VIEWS


def test_discover_and_paths_render_without_exception(offline_app, app_module, data):
    at = _app(offline_app / "app.py")
    at.query_params["tab"] = "方案中心"
    at.run()
    assert not at.exception, [str(e.value) for e in at.exception]
    app_module.render_discover_tab(data)
    assert not at.exception, [str(e.value) for e in at.exception]
    app_module.render_paths_tab(data)
    assert not at.exception, [str(e.value) for e in at.exception]


# --------------------------------------------------------------------------- #
# #204 决策方案对比回放
# --------------------------------------------------------------------------- #
def test_decision_replay_table_compares_records(app_module):
    records = [
        {"name": "方案A·快速", "decision": {"task": "接口自动化", "open": True,
            "weights": {"price": 3, "openSource": 5}, "ranking": [{"name": "DeepSeek", "score": 18}]}},
        {"name": "方案B·商用", "decision": {"task": "接口自动化", "private": True,
            "weights": {"price": 1, "api": 4}, "ranking": [{"name": "GitHub Copilot", "score": 21}]}},
    ]
    md = app_module.decision_replay_table(records)
    assert "| 对比项 | 方案A·快速 | 方案B·商用 |" in md
    assert "接口自动化" in md
    assert "DeepSeek（18 分）" in md
    assert "GitHub Copilot（21 分）" in md
    assert "开源" in md and "私有部署" in md
    # 少于两份返回空串
    assert app_module.decision_replay_table(records[:1]) == ""
    assert app_module.decision_replay_table([]) == ""


def test_decision_replay_table_tolerates_dirty_data(app_module):
    records = [
        {"name": "A", "decision": {"ranking": []}},
        {"name": "B", "decision": {"ranking": [{"name": "X", "score": 5}], "weights": {"price": 0}}},
    ]
    md = app_module.decision_replay_table(records)
    assert "（无排名）" in md
    assert "X（5 分）" in md


# --------------------------------------------------------------------------- #
# #206 价格 / 许可徽标
# --------------------------------------------------------------------------- #
def test_price_license_badges_from_compare(app_module, data):
    byname = {t["name"]: t for t in data["aiTools"]}
    chatgpt = app_module.price_license_badges(byname["ChatGPT"])
    assert any(b["text"] == "免费增值" and b["tone"] == "mix" for b in chatgpt)
    assert any(b["text"] == "闭源" and b["tone"] == "closed" for b in chatgpt)
    ds = app_module.price_license_badges(byname["DeepSeek"])
    assert any(b["text"] == "开源" and b["tone"] == "open" for b in ds)


def test_price_license_badges_no_fallback_and_tolerance(app_module):
    """未收录不是一条信息：缺字段 / 脏字段一律不产徽标。"""
    assert app_module.price_license_badges({"name": "x"}) == []
    assert app_module.price_license_badges({"compare": "bad"}) == []
    assert app_module.price_license_badges(
        {"compare": {"price": "未知", "openSource": "未核实"}}
    ) == []


def test_price_license_badges_normalized_labels(app_module):
    """「免费+付费」换词、「免费/开源」不再与开源徽标重复。"""
    assert app_module.price_license_badges({"compare": {"price": "免费+付费"}}) == [
        {"text": "免费增值", "tone": "mix"}
    ]
    assert app_module.price_license_badges(
        {"compare": {"price": "免费/开源", "openSource": "是"}}
    ) == [
        {"text": "免费", "tone": "free"},
        {"text": "开源", "tone": "open"},
    ]
    assert app_module.price_license_badges({"compare": {"price": "按量付费"}}) == [
        {"text": "按量付费", "tone": "paid"}
    ]


def test_card_badges_are_short_and_no_update_link(app_module):
    """#206 无信息不显示标签，卡片不再挂「查更新」入口。"""
    plain = {"name": "无定价工具", "url": "https://example.com", "description": "d", "tags": []}
    mini = app_module._mini_card_html(plain, {}, {}, {})
    card = app_module._tool_card_html(plain, {}, {}, {})
    for html in (mini, card):
        assert "查更新" not in html
        assert "mini-update" not in html
        assert "价格/许可待核实" not in html
        assert "价格未收录" not in html
        assert "mini-badges" not in html and "card-badges" not in html

    rich = {
        "name": "混合定价工具", "url": "https://example.com", "description": "d", "tags": [],
        "compare": {"price": "免费+付费", "openSource": "是"},
    }
    for html in (
        app_module._mini_card_html(rich, {}, {}, {}),
        app_module._tool_card_html(rich, {}, {}, {}),
    ):
        assert "免费增值" in html and "开源" in html
        assert "免费+付费" not in html and "免费/开源" not in html
        assert "仅供参考" in html and "请以官网为准" in html


# --------------------------------------------------------------------------- #
# 方案B（静态优先 / P2）：双入口单一真相源 + 快报专页
# --------------------------------------------------------------------------- #
def test_site_meta_has_both_entry_urls(app_module, data):
    """静态门面与快报专页地址必须在 data.json 单一真相源里，且为 https。"""
    meta = data["siteMeta"]
    assert meta.get("staticSiteUrl", "").startswith("https://")
    assert meta.get("newsPageUrl", "").startswith("https://")
    assert "standalone=1" in meta["newsPageUrl"], "快报入口必须打开 standalone 专页"
    assert "%E5%89%8D%E7%BA%BF%E5%BF%AB%E6%8A%A5" in meta["newsPageUrl"], "快报入口带 ?tab=快报 深链"


def test_static_site_url_reads_meta_with_fallback(app_module, data):
    assert app_module._static_site_url(data) == data["siteMeta"]["staticSiteUrl"]
    assert app_module._static_site_url({}).startswith("https://")
    # 非法 scheme 不采纳，回退兜底
    bad = {"siteMeta": {"staticSiteUrl": "javascript:alert(1)"}}
    assert app_module._static_site_url(bad).startswith("https://")


def test_news_standalone_radio_narrows_to_news(offline_app):
    """?standalone=1 时栏目 radio 只剩快报一个，且渲染快报正文无异常。"""
    at = _app(offline_app / "app.py")
    at.query_params["tab"] = "🚀 前线快报"
    at.query_params["standalone"] = "1"
    at.run()
    assert not at.exception, [str(e.value) for e in at.exception]
    assert len(at.radio) == 1, "standalone 模式栏目 radio 收窄为单选"
    assert at.radio[0].value == "🚀 前线快报"
