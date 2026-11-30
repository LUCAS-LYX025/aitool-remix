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
        "title": "offline fixture",
        "link": "https://example.com/",
        "published_ts": now,
        "tier": "A",
        "source": "offline",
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
# AppTest coverage
# --------------------------------------------------------------------------- #
def test_cold_start_has_no_exception(offline_app):
    at = _app(offline_app / "app.py")
    at.run()
    assert not at.exception, [str(e.value) for e in at.exception]
    assert at.radio[0].value == "🚀 前线快报"


def test_deep_link_restores_tab_keyword_and_category(offline_app):
    at = _app(offline_app / "app.py")
    at.query_params["tab"] = "软件测试工具"
    at.query_params["q"] = "selenium"
    at.query_params["category"] = "性能测试工具"
    at.run()

    assert not at.exception, [str(e.value) for e in at.exception]
    assert at.radio[0].value == "软件测试工具", "?tab= must select the section"
    assert _ss(at, "search") == "selenium", "?q= must survive the radio update"
    assert _ss(at, "category_by_tab", {}).get("软件测试工具") == "性能测试工具"


def test_deep_link_opens_announcement(offline_app, data):
    ann_id = data["announcement"]["sections"][0]["id"]
    at = _app(offline_app / "app.py")
    at.query_params["tab"] = "公告"
    at.query_params["ann"] = ann_id
    at.run()

    assert not at.exception, [str(e.value) for e in at.exception]
    assert at.radio[0].value == "公告"
    assert _ss(at, "ann_section") == ann_id


def test_switching_section_clears_keyword(offline_app):
    at = _app(offline_app / "app.py")
    at.run()
    at.radio[0].set_value("AI工具")
    at.run()

    assert not at.exception, [str(e.value) for e in at.exception]
    assert at.radio[0].value == "AI工具"
    assert _ss(at, "search") == ""


@pytest.mark.parametrize(
    "tab",
    ["AI工具", "Prompt", "Skill", "MCP", "OpenClaw", "软件测试工具", "软件测试学习网站"],
)
def test_every_tool_section_renders(offline_app, tab):
    """Guards the st.pills compatibility fix: 1.37 has no st.pills at all."""
    at = _app(offline_app / "app.py")
    at.run()
    at.radio[0].set_value(tab)
    at.run()
    assert not at.exception, [f"{tab}: {e.value}" for e in at.exception]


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
