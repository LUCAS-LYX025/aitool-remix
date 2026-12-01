"""Coverage for scenario recipes, the selection helper and workspace/link badges."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import build_static_data  # noqa: E402
import validate_data  # noqa: E402


def _load_app():
    spec = importlib.util.spec_from_file_location("aitool_new_features", ROOT / "app.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_new_tabs_and_recipes_are_published():
    data = validate_data.load_data()
    for tab in ("场景配方", "选型决策器", "我的工作台"):
        assert tab in data["tabs"]
    recipes = data["recipes"]
    assert len(recipes) >= 8
    for recipe in recipes:
        assert {"id", "scene", "category", "roles", "pain", "tools", "steps", "prompt", "checklist", "tags"} <= set(recipe)
        assert len(recipe["tools"]) >= 2
        assert len(recipe["steps"]) >= 2
        assert len(recipe["checklist"]) >= 2


def test_static_bundle_exposes_recipes_and_new_tabs():
    payload = build_static_data.build_payload()
    assert payload["recipes"]
    for tab in ("场景配方", "选型决策器", "我的工作台"):
        assert tab in payload["tabs"]
    ids = [r["id"] for r in payload["recipes"]]
    assert ids == [r["id"] for r in validate_data.load_data()["recipes"]]


def test_decision_metrics_and_score_are_deterministic():
    app = _load_app()
    strong = {
        "name": "Strong",
        "url": "https://example.com/",
        "compare": {
            "price": "免费",
            "openSource": "是",
            "api": "是",
            "chinese": "是",
            "scenarios": ["接口自动化测试"],
        },
        "tags": ["开源", "API", "中文"],
        "description": "持续更新的接口测试工具",
    }
    weak = {
        "name": "Weak",
        "url": "https://example.com/",
        "compare": {
            "price": "付费",
            "openSource": "否",
            "api": "否",
            "chinese": "否",
            "scenarios": ["游戏"],
        },
        "tags": ["商业版"],
        "description": "商业闭源工具",
    }
    weights = app.DECISION_DEFAULT_WEIGHTS
    strong_score, strong_metrics = app.decision_score(strong, "接口自动化测试", weights)
    weak_score, weak_metrics = app.decision_score(weak, "接口自动化测试", weights)
    assert strong_metrics["scenario"] == 5.0
    assert weak_metrics["scenario"] == 2.0
    assert strong_metrics["maintenance"] == 5.0
    assert strong_score > weak_score
    assert 0 <= weak_score <= 100
    assert app._verdict(strong_score) == "推荐"
    assert app._verdict(weak_score) == "不推荐"


def test_private_deploy_and_bad_link_helpers():
    app = _load_app()
    assert app.supports_private_deploy({"description": "支持私有部署与离线运行", "tags": ["docker"]})
    assert not app.supports_private_deploy({"description": "纯云端 SaaS", "tags": []})
    failed = {"https://dead.example.com": {"status": 404}}
    assert app._link_is_bad("https://dead.example.com", failed)
    assert not app._link_is_bad("https://alive.example.com", failed)


def test_workspace_markdown_contains_reference():
    app = _load_app()
    state = {
        "favorites": [
            {"kind": "工具", "section": "AI工具", "name": "ChatGPT", "url": "https://chatgpt.com/", "tags": ["候选"]}
        ]
    }
    markdown = app._workspace_markdown(state)
    assert "ChatGPT" in markdown
    assert "https://chatgpt.com/" in markdown
    assert "候选" in markdown


def test_link_status_snapshot_shape():
    snapshot = json.loads((ROOT / "link-status.json").read_text(encoding="utf-8"))
    assert set(snapshot) == {"checkedAt", "checked", "failed"}
    assert isinstance(snapshot["failed"], dict)
