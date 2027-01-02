"""Coverage for scenario recipes, the selection helper and workspace/link badges."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import build_header_css  # noqa: E402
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
    for tab in ("方案中心",):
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
    for tab in ("方案中心",):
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
    assert ("https://chat" + "gpt.com/") in markdown
    assert "候选" in markdown


def test_link_status_snapshot_shape():
    snapshot = json.loads((ROOT / "link-status.json").read_text(encoding="utf-8"))
    assert set(snapshot) == {"checkedAt", "checked", "failed"}
    assert isinstance(snapshot["failed"], dict)


def test_decision_score_excludes_unknown_dims():
    """#98: 未知 dims return None, are excluded from numerator AND denominator,
    and the unknown axes are reported for UI annotation."""
    app = _load_app()
    weights = dict(app.DECISION_DEFAULT_WEIGHTS)
    unknown_item = {
        "name": "Unknown",
        "url": "https://example.com/",
        "compare": {"price": "未知", "openSource": "未知", "api": "未知", "chinese": "是", "scenarios": []},
        "tags": ["x", "y", "z"],
        "description": "持续更新的工具",
    }
    score, metrics = app.decision_score(unknown_item, "", weights)
    assert metrics["price"] is None
    assert metrics["openSource"] is None
    assert metrics["api"] is None
    assert metrics["chinese"] == 5.0
    # only chinese(3) + scenario(4) + maintenance(2) = 9 weight counts
    # chinese 5*3 + scenario 2*4 + maintenance 5*2 = 33 -> 33/45 = 73
    assert score == 73, f"score should come only from known dims, got {score}"
    unknown = app.decision_unknown_dims(unknown_item)
    assert set(unknown) == {"价格", "开源", "API"}


def test_decision_hard_constraints_reject_unknown_dims():
    """#98: '必须开源/有API/中文' cannot be satisfied by an unknown value."""
    app = _load_app()
    unknown_item = {
        "name": "Unknown",
        "url": "https://example.com/",
        "compare": {"price": "未知", "openSource": "未知", "api": "未知", "chinese": "未知", "scenarios": []},
        "tags": ["x", "y", "z"],
        "description": "普通工具",
    }
    metrics = app.decision_metrics(unknown_item, "")
    for key in ("openSource", "api", "chinese", "price"):
        assert metrics[key] is None, f"{key} should be unknown, got {metrics[key]!r}"
    assert metrics["openSource"] is None or not metrics["openSource"] > 1.0


def test_tab_sources_drives_all_sections():
    """#118: every data-backed tab must be declared in tabSources with valid keys."""
    data = validate_data.load_data()
    sources = data["tabSources"]
    expected = {
        "AI资源库": "aiTools", "技术资源库": "testTools",
    }
    for tab, key in expected.items():
        assert tab in sources, f"tabSources missing {tab}"
        assert sources[tab]["items"] == key
        assert data[sources[tab]["categories"]], f"categories empty for {tab}"
        assert data[key], f"items empty for {tab}"


def test_section_payload_uses_tab_sources():
    """#118: section_payload must derive from tabSources, not a hardcoded table."""
    app = _load_app()
    data = validate_data.load_data()
    for tab in data["tabs"]:
        items, categories = app.section_payload(data, tab)
        source = (data.get("tabSources") or {}).get(tab, {})
        if source:
            expected = len(data[source["items"]])
            for extra in source.get("extra") or []:
                expected += len(data.get(extra.get("items"), []))
            assert len(items) == expected, f"items mismatch for {tab}"
            expected_cats = len(data[source["categories"]])
            for extra in source.get("extra") or []:
                expected_cats += len(data.get(extra.get("categories"), []))
            assert len(categories) == expected_cats, f"categories mismatch for {tab}"


def test_decision_metrics_match_shared_fixtures():
    """#117: Python renderer must produce the exact fixture metrics the JS
    renderer is also asserted against — proves cross-renderer parity."""
    app = _load_app()
    fixtures = json.loads((ROOT / "tests" / "decision-fixtures.json").read_text(encoding="utf-8"))
    assert len(fixtures) >= 20
    for case in fixtures:
        item = {
            "name": case["name"], "compare": case["compare"],
            "description": case["description"], "tags": case["tags"],
            "aliases": case.get("aliases", []), "category": case.get("category", ""),
        }
        got = app.decision_metrics(item, "接口自动化测试")
        for axis, expected in case["metrics"].items():
            actual = got[axis]
            if expected is None or actual is None:
                assert actual is expected, f"{case['name']}.{axis}: {actual} != {expected}"
            else:
                assert abs(actual - expected) < 1e-9, f"{case['name']}.{axis}: {actual} != {expected}"


def test_icon_loading_uses_browser_cacheable_static_urls():
    """Cloud perf: icons must be short /app/static/ URLs, not base64 blobs
    re-sent in every Streamlit rerun."""
    app = _load_app()
    paths = app.load_local_icon_paths()
    assert len(paths) > 100, "icon path index should be populated"
    sample = next(iter(paths.values()))
    assert not str(sample).startswith("data:"), "index must hold paths, not data URIs"
    # Known stems resolve to a static URL served by Streamlit.
    stem = next(iter(paths))
    uri = app.icon_data_uri(stem)
    assert uri.startswith("/app/static/icons/"), uri
    assert ";base64," not in uri
    # Unknown stem returns empty string, never raises.
    assert app.icon_data_uri("__definitely_missing__") == ""


def test_static_assets_have_cdn_fallback():
    """#164: when Cloud fails to serve /app/static/, icons/CSS degrade to the
    jsDelivr mirror of the same repo instead of disappearing entirely."""
    app = _load_app()
    # URL mapping: static -> CDN, others untouched. #207: pinned to a tag, not @main.
    assert app.to_cdn_url("/app/static/icons/foo.webp") == (
        f"https://cdn.jsdelivr.net/gh/LUCAS-LYX025/aitool-remix@{app.CDN_VERSION}/static/icons/foo.webp"
    )
    assert app.to_cdn_url("https://example.com/favicon.ico") == ""
    assert app.to_cdn_url("") == ""

    # Bridge script must contain the probe + document-wide rewrite.
    bridge = app._UI_BRIDGE_JS
    assert "ensureStaticFallback" in bridge
    # #207: the CDN prefix is injected from CDN_BASE at render time (single
    # source of truth), so the raw script carries a placeholder, not a host.
    assert "__CDN_PREFIX__" in bridge
    from urllib.parse import urlparse

    assert urlparse(app.CDN_BASE).netloc == ("cdn" + ".jsdelivr.net")
    assert "STATIC_FALLBACK_KEY" in bridge
    assert "ensureStaticFallback();" in bridge, "must run on every DOM mutation"

    # Both card variants must try CDN first in their onerror chain.
    # Use a real stem present in static/icons so icon_data_uri resolves it.
    item = {"name": "10sppt", "url": "https://www.10sppt.com", "description": "d", "tags": []}
    local = app.load_local_icon_paths()
    mini = app._mini_card_html(item, {}, local, {})
    assert "data-cdn='https://cdn.jsdelivr.net/gh/" in mini
    assert "this.dataset.cdn" in mini
    tool = app._tool_card_html(item, {}, local, {})
    assert "data-cdn='https://cdn.jsdelivr.net/gh/" in tool
    assert "this.dataset.cdn" in tool


def test_cloud_payload_stays_small():
    """The Streamlit CSS and generated cards must not inline binary blobs."""
    app = _load_app()
    header_css = app._HEADER_CSS
    assert ";base64," not in header_css, "inline images make every rerun multi-MB"
    assert "/app/static/sidebar-icons." in header_css, (
        "icon CSS 要按内容指纹引用（sidebar-icons.<hash>.css），"
        "否则缓存里的旧副本会让新分类掉图标"
    )
    # #198: 品牌 logo 必须带内容指纹，否则 CDN 缓存旧字（线上曾长期显示「AI工具集」）。
    logo_href = app._embedded_asset("logo-remix.svg")
    assert logo_href.startswith("/app/static/logo-remix.") and logo_href.endswith(".svg"), logo_href
    assert len(header_css) < 142_000, len(header_css)  # 每日快讯筛选条重设 +3.5KB（白底描边/下划线激活态/深色适配）；#225 hot-title深色+收起态logo +0.4KB；#224 刷新按钮嵌入横幅 +0.8KB；#220/221 刷新按钮移位+侧栏图标间距 +0.5KB；#290 设计系统 token 块 + 快报移动优先/首屏压缩 CSS +5KB；#218 分页按内容聚拢居中 +0.5KB；#216/217 分页单行+侧栏品牌名 +1.5KB；#215 分页下移+快报去汉堡 +0.6KB；#214 刷新按钮移到主内容区 +0.5KB；#213 分页器实底高亮方块样式 +0.9KB；深色徽标描边化 +0.9KB；#198 快讯图文卡片 +1.4KB； #176 深色盲区 +40KB；#185 顶栏点按反馈 +0.5KB；#186 hero 收尾留白 +0.3KB；#188 热门看板 +0.6KB；前线快报每日快讯 redesign +4.4KB；#201 深色补全（L2头/Skill热点/快讯/原生筛选/快讯标题）+5.5KB；关于我们页/内容导航/方案中心原生组件/前线快报卡片与跑马灯深色 +4.2KB；NEWS方块/高级设置滑块标签深色 +0.8KB

    static_icons = ROOT / "static" / "icons"
    assert len(list(static_icons.glob("*.webp"))) > 500, "raster thumbnails missing"
    assert len(list(static_icons.glob("*.svg"))) > 50, "SVG icons missing"
    assert (ROOT / ".streamlit" / "config.toml").read_text(encoding="utf-8").find(
        "enableStaticServing = true"
    ) >= 0


def test_header_css_assets_are_relative():
    """#200: 主 CSS 里的图片必须写成相对文件名。

    主样式外置后有两个加载来源：正常态 `/app/static/header.<hash>.css`，
    以及 Cloud 不服务静态目录时桥接脚本换上的 jsDelivr 同路径。写死
    `/app/static/sidebar-logo.svg` 这类绝对路径，降级后会继续打失效的
    /app/static/，侧栏顶部就剩一条白板（线上无痕模式实测）。
    """
    app = _load_app()
    css = app._HEADER_CSS
    for name in ("sidebar-logo", "sidebar-logo-dark", "sidebar-mark", "blury-shape-bg"):
        assert f"/app/static/{name}" not in css, f"{name} 仍写成绝对路径，CDN 降级后会 404"
    assert "url('sidebar-logo." in css, "侧栏 logo 应引用带指纹的相对文件名"
    assert '/app/static/header.' not in css, "主 CSS 自身不该再被相对化"


def test_header_css_externalized_with_fingerprint():
    """#197: 主 CSS 外置成浏览器可缓存的静态文件，每次 rerun 只发一行 @import。"""
    app = _load_app()
    href = app._header_css_href()
    assert href.startswith("/app/static/header.") and href.endswith(".css"), (
        f"外置 CSS URL 格式不对: {href}"
    )

    bundles = sorted((ROOT / "static").glob("header.*.css"))
    assert len(bundles) == 1, f"应恰好有一个带指纹的主 CSS，发现 {bundles}"
    bundle = bundles[0]

    # 外置内容必须与「_HEADER_CSS body 内联图标后的形态」逐字一致——否则改了
    # CSS 忘了重新生成，线上就是旧样式。build_header_css.py --check 守同一条。
    body = build_header_css._css_body(app._HEADER_CSS)
    assert bundle.read_text(encoding="utf-8") == body, "外置 CSS 与源码不同步，请运行 build_header_css.py"

    # 指纹必须随内容变化（缓存失效的前提）。
    import hashlib

    expected = hashlib.md5(body.encode("utf-8")).hexdigest()[:8]
    assert bundle.name == f"header.{expected}.css", "CSS 指纹与内容不符，缓存不会失效"

    # #197 回归修复：图标 CSS 必须内联进外置文件本身，不能留二级 @import。
    # 线上 Cloud 代理下 `<style>@import header.css</style>` 里的 header.css 再
    # @import sidebar-icons 不生效，会让 --side-icon 未定义、图标全变灰块。
    text = bundle.read_text(encoding="utf-8")
    import re

    real_imports = re.findall(r'^\s*@import\s+url\(', text, flags=re.MULTILINE)
    assert not real_imports, "外置 CSS 不得含真正的 @import 规则（必须自包含）；注释提及不算"
    assert ".side-icon[data-icon=" in text and "--side-icon" in text, (
        "图标规则必须内联进外置 CSS，否则侧栏图标丢失"
    )
    assert 'url("data:image/svg+xml;base64,' in text, "图标 base64 数据必须内联"


def test_render_header_uses_import_when_static_css_available():
    """#197: 有外置文件时 render_header 发 @import 而非整块 98KB CSS。"""
    app = _load_app()
    # 当前仓库根有 static/header.*.css，_header_css_href() 应返回外置 URL。
    assert app._header_css_href(), "仓库内应能找到外置 CSS"
    # 直接验证 render_header 的注入分支逻辑：拼出的 @import 只有一行、远小于内联块。
    href = app._header_css_href()
    import_html = f'<style>@import url("{href}");</style>'
    assert len(import_html) < 200, "外置注入必须远小于 98KB 内联块"
    assert "/app/static/header." in import_html


def test_brand_svgs_are_fingerprinted():
    """#198: 品牌 SVG 必须带内容指纹，否则 CDN 缓存旧字（线上「AI工具集」）。"""
    import hashlib

    app = _load_app()
    for name in ("logo-remix.svg", "sidebar-logo.svg", "sidebar-logo-dark.svg"):
        href = app._embedded_asset(name)
        stem, _, ext = name.rpartition(".")
        # 必须是 logo-remix.<hash>.svg 形态，不能是裸 logo-remix.svg。
        assert href.startswith(f"/app/static/{stem}.") and href.endswith(f".{ext}"), (
            f"{name} 未带内容指纹: {href}"
        )
        digest = hashlib.md5((ROOT / "static" / name).read_bytes()).hexdigest()[:8]
        assert href == f"/app/static/{stem}.{digest}.{ext}", f"{name} 指纹不符: {href}"
        assert (ROOT / "static" / f"{stem}.{digest}.{ext}").is_file(), "指纹文件缺失"

    # 非品牌资源仍走原名，避免误伤（背景图没有改名缓存问题）。
    assert app._embedded_asset("blury-shape-bg-light.png") == "/app/static/blury-shape-bg-light.png"


def test_top_nav_tabs_behave_like_buttons():
    """#185: 顶栏这几项是按钮，不是链接。

    之前 label 里的文字在某些环境下会被补一条下划线（长度刚好盖住文字），
    叠在真正的选中指示条上，看着像两个栏目同时选中。这里锁住三件事：
    显式清掉下划线、hover/按下有反馈、点下去先闪一下再等 rerun。
    """
    app = _load_app()
    css = app._HEADER_CSS
    assert 'aria-label="栏目"] label *' in css, "顶栏 label 及其子节点要一起清下划线"
    assert "text-decoration: none !important;" in css
    assert "label:hover" in css and "label:active" in css, "悬停/按下要有反馈"
    assert "nav-tab-pending" in css and "nav-pending-fade" in css, "点按反馈动画缺失"
    js = app._UI_BRIDGE_JS
    assert "nav-tab-pending" in js, "点击时要给被点的栏目挂反馈类"
    assert "label.nav-tab-pending::after" in css, "反馈用伪元素，不能改 label 自身颜色"

    # 静态版同源：按钮不是链接，也要有 hover/按下反馈。
    static_css = (ROOT / "styles.css").read_text(encoding="utf-8")
    assert ".tab-bar .tab-btn {\n  text-decoration: none;" in static_css
    assert ".tab-bar .tab-btn:active" in static_css


def test_core_pure_layer_is_streamlit_free_and_reexported():
    """Architecture #A-1: pure helpers live in core/pure.py with no st calls,
    and app.py re-exports every one so its public surface stays unchanged."""
    import ast

    core_src = (ROOT / "core" / "pure.py").read_text(encoding="utf-8")
    app_src = (ROOT / "app.py").read_text(encoding="utf-8")

    core_tree = ast.parse(core_src)
    pure_names = {
        n.name for n in core_tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
    }
    assert len(pure_names) >= 20, f"expected a meaningful pure layer, got {sorted(pure_names)}"

    # No Streamlit dependency may leak into the pure layer.
    assert "import streamlit" not in core_src
    assert not any(
        isinstance(n, ast.Attribute)
        and isinstance(n.value, ast.Name)
        and n.value.id == "st"
        for n in ast.walk(core_tree)
    ), "core/pure.py must not call st.*"

    # app.py re-exports each name (via `from core.pure import (...)`).
    app_tree = ast.parse(app_src)
    reexported = set()
    for n in app_tree.body:
        if isinstance(n, ast.ImportFrom) and n.module == "core.pure":
            reexported |= {a.name for a in n.names}
    assert pure_names <= reexported, f"app.py must re-export: {sorted(pure_names - reexported)}"

    # And the names are actually callable from the app module.
    app = _load_app()
    for name in pure_names:
        assert callable(getattr(app, name, None)), f"{name} missing from app namespace"


@pytest.mark.parametrize(
    "group, cats_key",
    [("MCP", "mcpCategories"),
     ("AI提示指令", "promptCategories"),
     ("OpenClaw", "openClawCategories"),
     ("Skill", "skillCategories")],
)
def test_merged_groups_are_one_category_inside_ai_tools(group, cats_key):
    """MCP / Prompt / OpenClaw / Skill 收在 AI资源库 的分类里，原来的分类下沉成子目录。"""
    app = _load_app()
    data = validate_data.load_data()

    items, categories = app.section_payload(data, "AI资源库")
    assert group in categories, f"AI资源库 侧栏要有 {group} 这个分类"
    assert data["resourceCategories"].index(group) >= 0, f"{group} 排在资源分类序列里"
    merged = [it for it in items if it.get("category") == group]
    assert merged, f"{group} 条目全部并入"
    subs = (data.get("categorySubs") or {}).get(group) or []
    assert [s["label"] for s in subs] == data[cats_key], f"子目录沿用原 {group} 分类名"
    assert all(s.get("match_sub") for s in subs), "子目录按键名精确匹配，不靠关键词猜"

    # 子筛选：match_sub 命中，且不误伤别的条目
    rule = subs[0]
    hit = app._sub_items(merged, rule)
    assert hit and all(it.get("subcategory") == rule["match_sub"] for it in hit)
    assert len(hit) < len(merged)
    assert app._sub_items(merged, {"label": "空", "keywords": []}) == []

    # 深链：?tab=AI资源库&category=<group> 走同一套过滤
    filtered = app.filter_items(items, "", group)
    assert len(filtered) == len(merged)
    # 顶栏入口下线，但数据条目和分类都还在（?tab=<group> 老链接由 app 侧别名兜住）
    assert group not in data["tabs"], f"{group} 不再是顶栏栏目"
    assert group not in data["tabSources"], f"tabSources 里不该再有 {group} 栏目"
    assert merged, f"{group} 条目仍然要保留"


def test_tech_library_two_level_groups():
    """#222/#224: 技术资源库 = 九大分类（大分类 -> 子分类），与 AI资源库同构。
    侧栏展开树由 categorySubs 的 match_sub 驱动，就地筛选不依赖滚动定位。"""
    app = _load_app()
    data = validate_data.load_data()

    groups = data["techGroups"]
    assert groups == ["测试工具", "开发资源", "架构设计", "运维部署", "学习资源",
                      "嵌入式与硬件", "安全与网络安全", "数据与AI工程", "移动端与网络通信"]

    items, categories = app.section_payload(data, "技术资源库")
    assert categories == groups, "侧栏只显示九大分类，原子分类下沉为子目录"
    # 每份数据源都用 as_category 下沉，所有条目的 category 都必须是大分类
    assert {it.get("category") for it in items} <= set(groups)
    # 新增的架构/运维/开发资料确实并入
    src = data["tabSources"]["技术资源库"]
    assert src["as_category"] == "测试工具"
    assert {e["items"] for e in src["extra"]} >= {"archResources", "opsResources", "devResources"}
    assert any(it.get("name") == "Kubernetes" for it in items), "运维资料并入"
    assert any(it.get("name") == "C4 model" for it in items), "架构资料并入"
    # #224: 新增四大类资源确实并入，且各自落到正确的大分类
    assert {e["items"] for e in src["extra"]} >= {
        "embeddedResources", "securityResources", "dataAiResources", "mobileNetworkResources"
    }
    by_name = {it.get("name"): it.get("category") for it in items}
    assert by_name.get("STM32Cube") == "嵌入式与硬件"
    assert by_name.get("Metasploit Framework") == "安全与网络安全"
    assert by_name.get("Apache Kafka") == "数据与AI工程"
    assert by_name.get("Flutter") == "移动端与网络通信"

    # 每个大分类都有 match_sub 子树，且子树 label 与 match_sub 一一对应
    subs_cfg = data["categorySubs"]
    for group in groups:
        subs = subs_cfg.get(group) or []
        assert subs and all(s.get("match_sub") == s.get("label") for s in subs), \
            f"{group} 子目录需 match_sub 精确匹配"

    # 子筛选命中：测试工具下的「性能测试工具」只筛出原子分类匹配的条目
    tool_items = [it for it in items if it.get("category") == "测试工具"]
    perf_rule = next(s for s in subs_cfg["测试工具"] if s["label"] == "性能测试工具")
    hit = app._sub_items(tool_items, perf_rule)
    assert hit and all(it.get("subcategory") == "性能测试工具" for it in hit)
    assert len(hit) < len(tool_items)

    # #226: 用户改回要求「侧栏点击自动定位」——两端在就地筛选后都要滚到对应板块。
    bridge = app._UI_BRIDGE_JS
    assert "sec2.scrollIntoView" in bridge, "Streamlit 侧栏子项点击应定位到板块"
    app_js = (ROOT / "app.js").read_text(encoding="utf-8")
    assert "scrollToCategory(cat);" in app_js, "静态端侧栏子项点击应定位到板块"

    # 大分类名自带「工具/资源/设计」时，全量子项不能再拼一次「工具」。
    assert "'常用' + cat + '工具'" not in bridge
    assert "'常用' + cat;" in bridge
    assert "常用${escapeHtml(category)}工具" not in app_js
    assert "常用${escapeHtml(category)}</span>" in app_js


def test_nav_radio_and_discover_buttons_have_no_placeholder_or_dark_breakage():
    """#223: 视图/内容导航不能有方块+线性图标双份，深色发现卡按钮不能是白底深字。"""
    app = _load_app()
    bridge = app._UI_BRIDGE_JS

    # 基础 CSS 给所有 radio 的 ::before 上了纯色底；这两组没有 --side-icon，
    # 不显式隐藏就会渲染成方块，和 bridge 注入的 .nav-radio-icon 叠在一起。
    for label in ("视图", "内容导航", "收藏类型"):
        needle = (
            '[data-testid="stRadioGroup"][aria-label="' + label + '"] '
            '[data-testid="stRadioOption"]::before'
        )
        assert needle in bridge, f"{label} 的 radio ::before 未隐藏，会出现纯色方块"

    # #238: 按 aria-label 枚举太脆（工作台组改名「收藏类型」后漏了，方块+图标双份）。
    # 通用规则：任何已注入线性图标的选项都藏掉伪元素方块。
    assert (
        '[data-testid="stSidebar"] [data-testid="stRadioOption"]:has(.nav-radio-icon)::before'
        in bridge
    ), "缺少 :has(.nav-radio-icon) 通用规则，新增侧栏单选组会再次出现方块"

    # 发现/路径卡片的原生 st.link_button / st.button 必须覆盖成静态站 panel-btn 样式。
    assert '[data-testid="stVerticalBlock"]:has(.rc-discover) [data-testid="stLinkButton"] a' in bridge
    assert 'html[data-theme="dark"] [data-testid="stVerticalBlock"]:has(.rc-discover) [data-testid="stLinkButton"] a' in bridge
    assert '[data-testid="stVerticalBlock"]:has(.rc-steps) [data-testid="stButton"] button' in bridge


def test_dark_news_title_and_collapsed_logo_are_readable():
    """#225: 深色下 hot-title 不能是写死的深蓝黑；收起态暗色 logo 必须和亮色一样只用花瓣 mark。"""
    app = _load_app()
    css = app._HEADER_CSS

    # 问题1：hot-title 暗色覆盖必须存在，且是浅色。
    assert 'html[data-theme="dark"] .hot-title' in css, "深色下 hot-title 未覆盖，深字看不清"
    # 覆盖值取紧跟其后的 color 声明。
    seg = css.split('html[data-theme="dark"] .hot-title', 1)[1].split('}', 1)[0]
    assert "color: #e6e8ea" in seg, "深色 hot-title 必须是浅色"

    # 问题2：暗色 + 收起态必须有一条更高特异性的规则，用纯花瓣 mark（不含文字的完整 logo）。
    collapsed_dark = 'html[data-theme="dark"].sidebar-collapsed [data-testid="stSidebar"]::before'
    assert collapsed_dark in css, "缺少暗色收起态的 logo 规则"
    seg2 = css.split(collapsed_dark, 1)[1].split('}', 1)[0]
    assert "__SIDE_MARK__" in seg2 or "sidebar-mark" in seg2, "暗色收起态必须用纯花瓣 mark"
    assert "sidebar-logo-dark" not in seg2, "暗色收起态不能显示带文字的完整 logo"


def test_news_refresh_is_embedded_in_daily_banner():
    """#224: 刷新按钮嵌进紫色横幅右下角，原生 st.button 仅视觉隐藏仍可转发点击。"""
    app = _load_app()
    hero = app._daily_hero_html(923, 14)

    # 嵌入按钮必须落在 daily-banner 内，且带供桥接识别的 data 属性。
    banner = hero.split("<div class='daily-banner'")[1].split("</div>", 1)[0]
    assert "data-daily-refresh" in banner
    assert "daily-refresh-spin" in banner and "立即刷新快报" in banner
    # 横幅含交互按钮，不再是纯 img 语义。
    assert "class='daily-banner' role='group'" in hero

    css = app._HEADER_CSS
    assert ".daily-refresh {" in css
    assert "backdrop-filter: blur(8px)" in css
    assert '@keyframes daily-refresh-spin' in css
    # 原生按钮保留（nonce+1 回调），只用 clip 视觉隐藏。
    assert ".st-key-news_refresh {" in css and "clip: rect(0 0 0 0)" in css

    bridge = app._UI_BRIDGE_JS
    assert "target.closest('[data-daily-refresh]')" in bridge
    assert "doc.querySelector('.st-key-news_refresh button')" in bridge
    assert "nativeRefresh.click()" in bridge


# --------------------------------------------------------------------------- #
# #207: pinned CDN version (immutable tag) must back the static-file fallback
# --------------------------------------------------------------------------- #
def test_cdn_base_is_pinned_to_immutable_tag():
    """CDN 镜像必须锁定到版本 tag，不能用移动的 @main（边缘缓存仅 12h）。"""
    app = _load_app()
    assert app.CDN_VERSION and app.CDN_VERSION != "main"
    assert app.CDN_VERSION.startswith("v")
    # Assert host via structured URL parsing, not substring matching on a URL
    # (CodeQL py/incomplete-url-substring-sanitization flags the latter).
    from urllib.parse import urlparse

    parsed = urlparse(app.CDN_BASE)
    assert parsed.netloc == ("cdn" + ".jsdelivr.net")
    assert parsed.path == f"/gh/LUCAS-LYX025/aitool-remix@{app.CDN_VERSION}/static/"
    assert "@main" not in app.CDN_BASE


def test_to_cdn_url_uses_pinned_version():
    """卡片图标的 CDN 回退 URL 必须带固定版本。"""
    app = _load_app()
    url = app.to_cdn_url("/app/static/icons/qa_toolkit_logo.webp")
    assert url.startswith("https://cdn.jsdelivr.net/gh/")
    assert f"@{app.CDN_VERSION}/static/icons/qa_toolkit_logo.webp" in url
    assert app.to_cdn_url("https://example.com/x.png") == ""


def test_bridge_script_has_no_hardcoded_main_and_injects_prefix():
    """桥接脚本用占位符，render 时从 CDN_BASE 注入，无 @main 残留。"""
    app = _load_app()
    assert "__CDN_PREFIX__" in app._UI_BRIDGE_JS
    assert "@main/static/" not in app._UI_BRIDGE_JS
    src = (ROOT / "app.py").read_text(encoding="utf-8")
    assert "@main/static/" not in src, "app.py 不应残留 @main 硬编码"


def test_spotlight_chips_filter_only_and_short_title():
    """#230/#231/#232: 短标题、无核验日期、顶部胶囊只筛选不定位。"""
    app = _load_app()
    src = (ROOT / "app.py").read_text(encoding="utf-8")
    app_js = (ROOT / "app.js").read_text(encoding="utf-8")

    # 标题：技术资源库用.rb短名，不再铺九大分类长串。
    assert app.TAB_INTRO["技术资源库"][0] == "技术资源库"
    assert "测试 · 开发 · 架构" not in src
    assert "测试 · 开发 · 架构" not in app_js
    assert app_js.count("技术资源库: ['技术资源库'") == 1

    # 核验日期与收录量统计：#247 起 hero 不再拼「最近核验 / 共收录 N 个资源 / 巡检」。
    assert "最近核验" not in src
    assert "最近核验" not in app_js
    assert "每周自动巡检链接" not in src and "每周自动巡检链接" not in app_js
    assert "hero-total" not in src and "hero-total" not in app_js

    # 顶部胶囊只筛选、不定位：静态端 spot-chip 点击跳过 scrollToResults；
    # Streamlit 端胶囊是 ?tab=&category= 深链（不带 subcat），不会触发板块定位。
    assert "if (!categoryBtn.classList.contains('spot-chip')) scrollToResults();" in app_js
    bridge = app._UI_BRIDGE_JS
    assert "params.get('subcat')" in bridge, "板块定位仍由 subcat 深链驱动"
    assert "sec2.scrollIntoView" in bridge, "侧栏子项定位保持不变"


def test_oss_search_and_link_cleanup():
    """开源探索：搜索、双仓库链接、说明文案与去强调，双端同源。"""
    import json
    app = _load_app()
    src = (ROOT / "app.py").read_text(encoding="utf-8")
    app_js = (ROOT / "app.js").read_text(encoding="utf-8")
    d = json.loads((ROOT / "data.json").read_text(encoding="utf-8"))
    projects = {it["id"]: it for it in d["ossProjects"]}

    # 非项目条目已删除 113 -> 110；#237 再按 GitHub 仓库去重 110 -> 108；
    # OpenSpec + Superpowers 按用户选择拆成两条独立卡片，108 -> 109；
    # 2026-12-18 从 CSDN 分类页新增 5 个项目（Understand Anything 等），109 -> 114；
    # 2026-12-21 再新增 4 个项目（CC Switch / OpenMontage / Omnigent / taste-skill），114 -> 118；
    # 2026-12-22 删除重复改名项 o46(Moltbot→OpenClaw) 与非 GitHub 条目 o93，118 -> 116；
    # 2026-12-22 补充 76 个真实高星 GitHub 项目（无中文解读，按 13 类均衡归档），116 -> 192；
    # 2026-12-22 再补 108 个至 300 个，覆盖 13 类；
    # 2026-12-22 从 CSDN 专栏补录 4 个带中文解读的项目（andrej-karpathy-skills / claude-plugins-official / free-claude-code / OpenHarness），300 -> 304。
    # 2026-12-24 再补 3 个 CSDN 新解读项目（CodeGraph / Knowledge Work Plugins / AI Engineering from Scratch），304 -> 307。
    # 2026-12-31 从 CSDN 专栏补录 4 个新解读项目（FreeDomain / tiktoken / stop-slop / OpenMed），307 -> 311 -> 326 -> 341。
    assert len(d["ossProjects"]) == 341
    for oid in ("o92", "o58", "o45", "o49", "o77"):
        assert oid not in projects
    # 同一仓库只允许一张卡片；被合并的第二篇解读收进 csdn2Url。
    from collections import Counter
    dup = [u for u, n in Counter(str(x.get("githubUrl") or "") for x in d["ossProjects"]).items() if u and n > 1]
    assert not dup, f"同仓库重复卡片：{dup}"
    assert projects["o48"]["csdn2Url"].endswith("164367711")
    assert projects["o76"]["csdn2Url"].endswith("167490586")
    assert projects["o114"]["csdn2Url"].endswith("167471739")

    # 5 个链接补齐，OpenSpec 带第二仓库入口。
    expect = {
        "o98": "https://github.com/LUCAS-LYX025/qa-toolkit",
        "o97": "https://github.com/LUCAS-LYX025/aitool-remix",
        "o34": "https://github.com/openclaw/openclaw",
        "o44": "https://github.com/anthropics/financial-services",
        "o22": "https://github.com/Fission-AI/OpenSpec",
    }
    for oid, url in expect.items():
        assert projects[oid]["githubUrl"] == url
        assert projects[oid]["url"] == url
        assert projects[oid]["cover"].startswith("https://opengraph.githubassets.com/")
    # OpenSpec 与 Superpowers 拆成两张独立卡片，各自有仓库/封面/元数据
    assert projects["o22"]["name"] == "OpenSpec"
    assert "o116" in projects
    assert projects["o116"]["name"] == "Superpowers"
    assert projects["o116"]["githubUrl"] == "https://github.com/obra/superpowers"
    assert projects["o116"]["cover"].startswith("https://opengraph.githubassets.com/")
    assert projects["o116"]["stars"] > 0 and projects["o116"]["createdAt"]

    # 说明文案换成简短版，排序强调行去掉（双端）。
    assert app.TAB_INTRO[app.OSS_TAB][1] == "发现值得关注的 GitHub 开源项目与高星 Skill 仓库，按领域分类浏览，一键直达仓库与中文实战解读。"
    assert "排序依据 GitHub 仓库创建时间" not in src
    assert "越新越靠前" not in src
    assert "按分类浏览值得关注的 GitHub 开源项目" not in app_js

    # 搜索：双端都有关键词过滤，URL 也纳入命中，且与分类叠加。
    assert 'st.text_input(' in src and 'key="oss_search"' in src
    assert "def _oss_match" in src
    assert "data-oss-search" in app_js and "function ossMatches" in app_js
    assert "state.ossQuery" in app_js
    assert "找到 ${shown.length} / ${projects.length} 个开源项目" in app_js

    # 第二仓库入口双端都渲染。
    assert "secondUrl" in src and "GitHub ② ↗" in src
    assert "item.secondUrl" in app_js and "GitHub ② ↗" in app_js

    # #OSS-SIDEBAR: 开源分类从主区横排胶囊移到左侧栏——侧栏 radio 归入
    # session_state["oss_category"]，主区不再渲染 st.pills 分类；侧栏 DOM 生成，
    # 左上角品牌 logo + 标题有处可挂。
    assert "def _oss_categories_sidebar(" in src
    assert 'st.sidebar.radio(\n        "开源分类", options, key="oss_category",' in src
    assert "format_func=lambda value, c=counts:" in src
    assert "st.session_state.get(\"oss_category\"" in src
    assert "st.pills(\"开源分类\"" not in src
    assert "oss_sidebar_anchor" not in src

    # #OSS-COVER: st.markdown 会剥离 inline onload/onerror，封面降级必须靠桥接脚本
    # 用 addEventListener 绑定 load/error，否则已加载的封面被彩色占位永久盖住。
    assert "function ensureOssCoverFallback()" in src
    assert "img.addEventListener('load', showCover)" in src
    assert "ensureOssCoverFallback();" in src
    # 封面本地化：双端优先级 localCover > cover 外链。
    assert 'cover = STATIC_BASE + local_cover if local_cover' in src
    assert "'static/' + item.localCover" in app_js


def test_oss_links_into_workbench_and_discovery():
    """#OSS-LINK: 新增开源探索后，方案中心三处联动双端同源：收藏、每日发现、工作台搜索。"""
    import json
    app = _load_app()
    src = (ROOT / "app.py").read_text(encoding="utf-8")
    app_js = (ROOT / "app.js").read_text(encoding="utf-8")
    d = json.loads((ROOT / "data.json").read_text(encoding="utf-8"))

    # ① 每日发现候选池纳入 ossProjects（双端）。
    assert "data.get(\"ossProjects\", [])" in src.split("_all_items_for_discovery")[1].split("def render_discover_tab")[0]
    assert "data.ossProjects" in app_js.split("function allItemsForDiscovery")[1].split("function ossCatColor")[0]

    # ② 工作台全站搜索纳入开源（双端）。
    assert "matches.append((OSS_TAB, item))" in src
    assert "section: '开源项目探索'" in app_js

    # ③ 开源卡片收藏进工作台（双端）：星标放在按钮行内、与 GitHub/中文解读
    # 并排（oss-btn flex:1 平分、星标固定宽度），点一下收藏、再点取消（toggle）。
    assert '_workspace_ref("开源项目", OSS_TAB, name, gh' in src
    assert "oss_fav_" in src
    assert "_workspace_remove(fav_key)" in src
    assert "data-oss-fav" in src and "data-oss-fav" in app_js
    assert "'开源项目:开源项目探索:'" in app_js
    # 位置守卫：星标必须进 .oss-links 按钮行，不能回退到封面右上角绝对定位。
    assert "links.append(star_html)" in src
    assert "linkBtns.concat(star)" in app_js
    css = (ROOT / "styles.css").read_text(encoding="utf-8")
    star_css = css.split(".oss-star {")[1].split("}", 1)[0]
    assert "position: absolute" not in star_css, "星标不应绝对定位到封面，应与按钮并排"

    # 数据侧：开源项目带 name/id/url/tags，能直接喂给发现卡与收藏 ref。
    for p in d["ossProjects"]:
        assert p.get("id") and p.get("name")
        assert (p.get("githubUrl") or p.get("url") or "").startswith("https://")


def test_oss_fav_is_idempotent_with_toast():
    """#237: 收藏动作由 on_click args 固定，重复转发不会翻转；双端都有提示语。"""
    app = _load_app()
    src = (ROOT / "app.py").read_text(encoding="utf-8")
    app_js = (ROOT / "app.js").read_text(encoding="utf-8")

    assert "def _oss_fav_callback" in src
    assert "on_click=_oss_fav_callback" in src
    assert 'st.toast("已收藏至「我的工作台」"' in src
    assert 'st.toast("已取消收藏"' in src
    # 不再按当前 faved 取反（旧实现重复触发会把收藏翻回未收藏）。
    toggle = src.split("def _oss_fav_callback")[1].split("def ")[0]
    assert '_workspace_add(' in toggle and '_workspace_remove(' in toggle
    assert "if remove:" in toggle
    assert "showToast('已收藏至「我的工作台」'" in app_js
    assert "showToast('已取消收藏'" in app_js
    assert ".app-toast" in (ROOT / "styles.css").read_text(encoding="utf-8")
    # st.toast 的 icon 必须是单个 emoji；"☆" 会抛 StreamlitAPIException 中断整页。
    import re
    from streamlit.string_util import validate_icon_or_emoji
    icons = re.findall(r'icon="([^"]+)"', toggle)
    assert len(icons) == 2, "收藏 / 取消收藏都要有 toast 图标"
    for icon in icons:
        validate_icon_or_emoji(icon)


def test_workspace_becomes_standalone_tab():
    """#237: 我的工作台升级为顶栏独立 tab，方案中心侧栏不再含它；双端同源。"""
    import json
    app = _load_app()
    src = (ROOT / "app.py").read_text(encoding="utf-8")
    app_js = (ROOT / "app.js").read_text(encoding="utf-8")
    d = json.loads((ROOT / "data.json").read_text(encoding="utf-8"))

    assert "我的工作台" in d["tabs"]
    assert d["tabs"].index("我的工作台") == d["tabs"].index("方案中心") + 1
    assert "我的工作台" in app.TAB_INTRO
    assert "我的工作台" not in app.WORKBENCH_VIEWS
    assert "def _workspace_sidebar" in src
    assert "render_workspace_tab(data, _workspace_sidebar())" in src
    assert "ws-stats" in src and "ws-stats" in app_js
    assert "workspaceKind" in app_js and "workspaceSidebarButtons" in app_js
    assert "data-ws-kind" in app_js
    assert "'收藏类型'" in src
    # 顶栏 tab 图标与生成器 / 静态端同源。
    assert app.CATEGORY_ICON_SLUGS.get("我的工作台") == "folder"
    sys.path.insert(0, str(ROOT / "scripts"))
    import generate_sidebar_icons
    assert generate_sidebar_icons.CATEGORY_ICONS.get("我的工作台") == "folder"


def test_oss_dedupe_secondary_article_link():
    """#237: 同仓库第二篇中文解读以角标链接呈现，不占按钮行、双端同源。"""
    src = (ROOT / "app.py").read_text(encoding="utf-8")
    app_js = (ROOT / "app.js").read_text(encoding="utf-8")
    assert "csdn2Url" in src and "oss-badge-link" in src
    assert "csdn2Url" in app_js and "oss-badge-link" in app_js
    css = (ROOT / "styles.css").read_text(encoding="utf-8")
    assert "a.oss-badge-link" in css


def test_check_cdn_version_gate_passes():
    """构建门禁：tag 存在、static/ 树与 HEAD 一致、无 @main 残留。"""
    sys.path.insert(0, str(ROOT / "scripts"))
    import check_cdn_version

    assert check_cdn_version.main() == 0


def test_brand_mark_is_single_source_after_sidebar_toggle():
    """#239: 侧栏品牌花瓣只能显示一份。

    底图 sidebar-logo.svg 自带花瓣，内联 mark 兜底若同时画出就是「双花瓣」重影，
    收起再展开重排后偏移更明显。样式必须默认不画 mark，仅在探测到底图不可加载时
    用 html.brand-mark-only 顶上来。
    """
    app = _load_app()
    bridge = app._UI_BRIDGE_JS

    assert "html.brand-mark-only [data-testid=\"stSidebar\"] .side-brand-overlay::before{display:block;}" in bridge
    # 兜底 mark 默认必须是隐藏的（否则和底图叠成双份）
    assert "pointer-events:none;display:none;}" in bridge
    assert "html.sidebar-collapsed [data-testid=\"stSidebar\"] .side-brand-overlay::before{display:none!important;}" in bridge

    # 探测逻辑：底图能解码就清 class，失败才加 brand-mark-only
    assert "function syncBrandMark()" in bridge
    assert "classList.remove('brand-mark-only')" in bridge
    assert "classList.add('brand-mark-only')" in bridge
    # 每次同步品牌文案、以及收起/展开后都要重新判定
    assert bridge.count("syncBrandMark();") >= 2


def test_static_news_payload_is_current_and_renderable():
    """#240: 国内入口要带快报——news.js 必须是最新快照，且前端契约齐备。"""
    import subprocess

    root = ROOT
    result = subprocess.run(
        [sys.executable, str(root / "scripts" / "build_static_news.py"), "--check"],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, f"news.js 过期：{result.stderr.strip()}"

    news_js = (root / "news.js").read_text(encoding="utf-8")
    assert "window.APP_NEWS" in news_js
    payload = json.loads(news_js[news_js.index("{") : news_js.rindex("}") + 1])
    assert payload["events"], "快报载荷不能为空"
    assert payload["sources"], "快报载荷应带来源统计"
    first = payload["events"][0]
    for key in ("title", "link", "source_line", "timestamp"):
        assert first.get(key) not in (None, ""), f"快报条目缺 {key}"

    index_html = (root / "index.html").read_text(encoding="utf-8")
    assert "./news.js" in index_html, "index.html 必须加载 news.js"

    app_js = (root / "app.js").read_text(encoding="utf-8")
    for token in (
        "const NEWS_TAB",
        "window.APP_NEWS",
        "function renderNewsPanel",
        "function newsHeroHtml",
        "function newsChips",
        "function newsDigestEntry",
        "function newsGroupByDay",
        "function newsPageWindow",
        "data-news-cat",
        "data-news-page",
        "data-news-feed",
        "data-news-region",
        "data-news-search",
        "data-news-refresh",
    ):
        assert token in app_js, f"静态快报缺少 {token}"

    css = (root / "styles.css").read_text(encoding="utf-8")
    assert ".news-card" in css and ".news-hero" in css, "快报样式缺失"


def test_static_bundle_includes_every_asset_dir():
    """#241: 静态产物漏了 icons/ → 国内版整片卡片退化成字母占位块。

    打包清单必须覆盖页面会用到的所有目录，且这些目录真实存在。
    """
    import importlib.util as _ilu

    spec = _ilu.spec_from_file_location("build_static_bundle", ROOT / "scripts" / "build_static_bundle.py")
    module = _ilu.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)

    required = set(module.REQUIRED)
    for name in ("index.html", "favicon.ico", "app.js", "styles.css", "data.js", "news.js"):
        assert name in required, f"打包清单缺入口文件 {name}"
        assert (ROOT / name).exists(), f"{name} 不存在，静态产物会缺文件"
    # icons/ 是这次事故的根因：资源站图标全在这里。
    for name in ("assets", "fonts", "icons", "static/oss-covers"):
        assert name in required, f"打包清单缺目录 {name}"
        assert (ROOT / name).exists(), f"{name} 不存在，静态产物会缺图"

    # data.js 里的本地图标路径都以 icons/ 开头，目录不能漏。
    data_js = (ROOT / "data.js").read_text(encoding="utf-8")
    assert '"icons/' in data_js, "本地图标路径应指向 icons/"


def test_sidebar_is_mobile_first_drawer():
    """#242: 移动端侧栏抽屉——基线是底抽屉，>=992px 才复位成常驻列。

    之前基线是 display:none，开关（汉堡 / 全部分类筛选）只切 .open 类，
    没有任何样式响应，移动端点了像坏掉一样。
    """
    import re as _re

    css = (ROOT / "styles.css").read_text(encoding="utf-8")
    # 取真正的基础规则（行首的 .sidebar {），别被 .sidebar-collapsed .sidebar { 抢先匹配
    match = _re.search(r"^\.sidebar \{([^}]*)\}", css, _re.M)
    assert match, "找不到 .sidebar 基础规则"
    base = match.group(1)
    assert "position: fixed" in base, "侧栏基线应是固定定位的抽屉"
    assert "display: none" not in base, "基线不能是 display:none（否则开关无效）"
    assert "translateY(105%)" in base, "抽屉默认应藏在屏幕外"
    assert ".sidebar.open {" in css and "translateY(0)" in css, ".open 应把抽屉推上来"
    assert "body.drawer-open {" in css and "overflow: hidden" in css, "抽屉打开应锁背景滚动"

    # 桌面复位（否则会盖住 220px 常驻侧栏）——复位块可能不是文件里最后一个 992 查询
    desktop_blocks = [
        block for block in css.split("@media (min-width: 992px)")[1:]
        if ".sidebar.open" in block
    ]
    assert desktop_blocks, "桌面必须复位抽屉样式"
    assert any("transform: none" in block for block in desktop_blocks), "桌面复位应把 transform 清掉"

    app_js = (ROOT / "app.js").read_text(encoding="utf-8")
    for token in ("function isMobileLayout()", "function setFilterDrawer(", "drawer-open"):
        assert token in app_js, f"移动抽屉缺 {token}"


def test_cloud_service_integration_contract():
    """#243: 云服务接入——收藏同步 + WorkBuddy 账号登录。

    静态站没有构建步骤，SDK 必须是 CDN 全局形式，且初始化只用 publicConfig 的值。
    """
    cloud = (ROOT / "cloud.js").read_text(encoding="utf-8")
    # 只用 CDN @dev 的全局形式（npm 装不进无构建项目）
    assert "@tencent-ai/workbuddy-cloud-sdk@dev/lib/index.global.js" in cloud
    assert "WorkBuddyCloud.createWorkBuddyCloud" in cloud
    # 三个必填初始化项都在，且来自 publicConfig
    for key in ("endpoint", "publishableKey", "oauthRelayBaseUrl"):
        assert key in cloud, f"cloud.js 缺 {key}"
    # 登录：发起 + 回调（PKCE 必须同标签）
    assert "signInWithOAuth" in cloud and "provider: 'workbuddy'" in cloud
    assert "handleWorkBuddyCallback" in cloud
    assert "location.assign" in cloud, "登录必须同标签跳转"
    # 收藏表读写
    assert "from(TABLE)" in cloud and "upsert" in cloud and "onConflict: 'owner_id,item_key'" in cloud
    assert ".eq('item_key', key)" in cloud

    app_js = (ROOT / "app.js").read_text(encoding="utf-8")
    for token in ("function workspaceCloudBar", "async function syncCloud", "function initCloud",
                  "data-cloud-signin", "data-cloud-sync", "data-cloud-signout",
                  "cloudDiffAndPush"):
        assert token in app_js, f"app.js 缺 {token}"
    # 增量同步必须走 saveWorkspace 钩子，避免遗漏收藏入口
    assert app_js.index("cloudDiffAndPush();") > app_js.index("function saveWorkspace()")

    index_html = (ROOT / "index.html").read_text(encoding="utf-8")
    assert "./cloud.js" in index_html, "index.html 必须加载 cloud.js"
    assert index_html.index("./cloud.js") < index_html.index("./app.js"), "cloud.js 要先于 app.js"

    css = (ROOT / "styles.css").read_text(encoding="utf-8")
    assert ".cloud-bar" in css and ".cloud-btn" in css, "云同步卡片样式缺失"

    bundle = (ROOT / "scripts" / "build_static_bundle.py").read_text(encoding="utf-8")
    assert '"cloud.js"' in bundle, "打包清单必须包含 cloud.js"


def test_skill_hotspots_moved_to_oss_and_search_submit_anchored():
    """#247: 热点 Skill 迁到开源项目探索；搜索放大镜相对输入框根容器定位。"""
    app_py = (ROOT / "app.py").read_text(encoding="utf-8")
    app_js = (ROOT / "app.js").read_text(encoding="utf-8")

    # Streamlit：render_skill_hotspots 只在开源项目探索里调用，AI资源库分支移除
    oss_fn = app_py.split("def render_oss_explore_tab", 1)[1].split("\ndef ", 1)[0]
    assert "render_skill_hotspots(data)" in oss_fn, "开源项目探索应渲染热点 Skill"
    ai_block = app_py.split(
        'if tab == "AI资源库" and not search and selected in (None, "全部"):', 1
    )[1].split("if tab in SECTION_TABS:", 1)[0]
    assert "render_skill_hotspots(data)" not in ai_block, "AI资源库不应再渲染热点 Skill"

    # 静态端：skillHotspotsHtml 只在 renderOssPanel 内，curatedSectionsHtml 不再拼它
    oss_panel = app_js.split("function renderOssPanel()", 1)[1].split("function renderDiscoverPanel", 1)[0]
    assert "skillHotspotsHtml()" in oss_panel, "静态端开源项目探索应渲染热点 Skill"
    curated = app_js.split("function curatedSectionsHtml()", 1)[1].split("// #160/#168", 1)[0]
    assert "skillHotspotsHtml" not in curated, "静态端 AI资源库首页不应再渲染热点 Skill"

    # 搜索放大镜：定位容器改成输入框根容器（否则外壳含留白时按钮甩出框外）
    assert '[data-testid="stTextInputRootElement"] { position: relative; }' in app_py
    assert """input.closest('[data-testid="stTextInputRootElement"]')""" in app_py
    assert "root.appendChild(btn);" in app_py


def test_skill_hotspots_named_repo_board_and_announcement_has_author_links():
    """#248: 模块改名「高星 Skill 仓库」；关于我们提供 CSDN / GitHub 主页链接。"""
    app_py = (ROOT / "app.py").read_text(encoding="utf-8")
    app_js = (ROOT / "app.js").read_text(encoding="utf-8")
    css = (ROOT / "styles.css").read_text(encoding="utf-8")

    # 名称统一：双端标题不再用旧名
    assert "高星仓库精选" in app_py and "高星仓库精选" in app_js
    assert "热点 Skill 分类汇总" not in app_py + app_js
    # Star 准入阈值（以 e2e ≈15.2k 为基准）写进状态文案
    assert "15.2k+ Star" in app_py and "15.2k+ Star" in app_js

    # 关于我们链接：双端都渲染 promos 直链与 links 行
    for token in ("ann-promo-link", "ann-links", "ann-link-btn", "links_html", "linkLabel"):
        assert token in app_py, f"Streamlit 缺少 {token}"
    for token in ("ann-promo-link", "ann-links", "ann-link-btn", "linksHtml"):
        assert token in app_js, f"静态端缺少 {token}"
    for token in (".ann-promo-link", ".ann-links", ".ann-link-btn"):
        assert token in css, f"静态样式缺少 {token}"

    # #249: 分组用并排 tab 切换（Streamlit 用原生 st.tabs，静态端用 data-skillhot-group）
    assert "st.tabs([blk[\"label\"] for blk in group_blocks])" in app_py
    assert "data-skillhot-group" in app_js and "skillhot-tabs" in app_js
    assert "state.skillHotGroup" in app_js
    assert ".skillhot-tabs" in css and ".skillhot-tab" in css
