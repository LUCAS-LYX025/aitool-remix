"""Guards for the automated tool-discovery pipeline (issue: dynamic catalogue)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import discover_tools  # noqa: E402


def test_normalize_name_folds_case_punctuation_and_aliases():
    assert discover_tools.normalize_name("ChatGPT") == discover_tools.normalize_name("chat-gpt")
    assert discover_tools.normalize_name("Claude AI") == discover_tools.normalize_name("claude.ai")
    assert discover_tools.normalize_name("  ") == ""


def test_normalize_url_strips_tracking_and_www():
    a = discover_tools.normalize_url("https://www.Example.com/tool/?utm_source=x&a=1")
    b = discover_tools.normalize_url("http://example.com/tool?a=1#frag")
    assert a == b == "example.com/tool?a=1"


def test_existing_index_covers_five_sections_and_legacy_aliases():
    data = json.loads((ROOT / "data.json").read_text(encoding="utf-8"))
    names, urls = discover_tools.existing_index(data)
    assert discover_tools.normalize_name("ChatGPT") in names
    # OpenClaw legacy alias from learning data must also block duplicates.
    assert discover_tools.normalize_url(data["aiTools"][0]["url"]) in urls
    assert discover_tools.is_duplicate(
        {"name": "chat gpt", "url": "https://openai.com/chatgpt?utm_source=bot"}, names, urls)


def test_suggest_category_is_advisory_and_transparent():
    assert discover_tools.suggest_category("AI 文案写作助手") == "AI写作"
    assert discover_tools.suggest_category("something unrecognised") == ""


def test_render_report_never_claims_auto_merge():
    report = discover_tools.render_report(
        [{"name": "Example", "url": "https://example.com", "description": "demo",
          "source": "GitHub", "status": "ok"}], ["github: 429"], {"raw": 2, "duplicates": 1,
          "unhealthy": 0, "sources": ["github"]})
    assert "不会直接写入" in report
    assert "Example" in report and "429" in report
    assert "| 名称 | 链接 |" in report


def test_create_issue_without_token_is_a_noop():
    assert discover_tools.create_issue("report", "owner/repo", "") == "skipped: GITHUB_TOKEN 未设置"


def test_discover_script_never_writes_data_json(tmp_path, monkeypatch):
    source = (ROOT / "data.json").read_bytes()
    monkeypatch.setattr(discover_tools, "collect", lambda *a, **k: ([], []))
    monkeypatch.setattr(discover_tools, "verify", lambda *a, **k: [])
    monkeypatch.setattr(discover_tools, "OUT_DIR", tmp_path)
    monkeypatch.setattr(discover_tools, "DATA", ROOT / "data.json")
    sys.argv = ["discover_tools.py"]
    assert discover_tools.main() == 0
    assert (ROOT / "data.json").read_bytes() == source
    assert list(tmp_path.glob("*.md")), "candidate report must be written"
