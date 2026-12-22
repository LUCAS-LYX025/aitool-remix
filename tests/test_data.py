"""Data-contract tests: no Streamlit required, so they run in any CI job."""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import build_static_data  # noqa: E402
import generate_sidebar_icons  # noqa: E402
import validate_data  # noqa: E402

ITEM_KEYS = validate_data.ITEM_KEYS


def test_data_contract_has_no_violations():
    errors = validate_data.validate(validate_data.load_data(), validate_data.load_static_data())
    assert errors == [], "\n".join(errors)


def test_static_bundle_is_in_sync_with_source():
    expected = build_static_data.render(build_static_data.build_payload())
    actual = build_static_data.DATA_JS.read_text(encoding="utf-8")
    assert actual == expected, "data.js is stale; run python3 scripts/build_static_data.py"


def test_compare_coverage_is_complete():
    data = validate_data.load_data()
    total = sum(len(data[k]) for k in ITEM_KEYS)
    covered = sum(1 for k in ITEM_KEYS for item in data[k] if item.get("compare"))
    assert covered == total, f"compare coverage {covered}/{total}"


def test_countdown_events_are_in_the_future():
    data = validate_data.load_data()
    now = datetime.now(timezone.utc)
    stale = []
    for event in data["aiUpcomingEvents"]:
        target = validate_data._parse_event_time(str(event.get("target_at", "")))
        if target is None or target <= now:
            stale.append((event.get("title"), event.get("target_at")))
    assert not stale, f"expired countdown events: {stale}"


def test_static_tabs_exist_in_source():
    data = validate_data.load_data()
    missing = [t for t in build_static_data.STATIC_TABS if t not in data["tabs"]]
    assert missing == [], f"static tabs missing from data.json: {missing}"


def test_build_script_check_mode_exits_zero():
    result = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "build_static_data.py"), "--check"],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr


def test_icon_overrides_resolve_to_real_files():
    payload = build_static_data.build_payload()
    assert payload["iconOverrides"], "expected some name -> icon overrides"
    for name, rel in payload["iconOverrides"].items():
        assert (ROOT / rel).is_file(), f"{name} points at missing icon {rel}"


def test_prompt_categories_are_present_and_non_empty():
    """#22: Prompt used to be flat; every category must also have entries."""
    data = validate_data.load_data()
    categories = data.get("promptCategories", [])
    assert categories, "promptCategories missing"
    counts = {c: 0 for c in categories}
    for item in data["prompts"]:
        cat = item.get("category")
        assert cat in counts, f"prompt {item.get('name')} has invalid category {cat!r}"
        counts[cat] += 1
    empty = [c for c, n in counts.items() if n == 0]
    assert not empty, f"empty prompt categories: {empty}"


def test_prompt_free_open_source_items_are_not_marked_paid():
    """#20: GitHub open-source and official docs must not say 付费."""
    data = validate_data.load_data()
    wrong = []
    for item in data["prompts"]:
        compare = item.get("compare", {})
        url = str(item.get("url", "")).lower()
        if compare.get("price") == "付费" and (
            compare.get("openSource") == "是"
            or ("git" + "hub.com") in url
            or any(
                doc in url
                for doc in ("docs.anthropic.com", "platform.claude.com", "platform.openai.com",
                            "ai.google.dev", "promptingguide.ai")
            )
        ):
            wrong.append(item.get("name"))
    assert not wrong, f"free/open-source prompts marked paid: {wrong}"


def test_prompt_urls_no_longer_known_dead():
    """#21: migrated / parked URLs must not creep back in."""
    data = validate_data.load_data()
    dead = {
        "https://www.promptvine.com",
        "https://promptgenius.ai",
        "https://docs.anthropic.com/claude/prompt-library",
        "https://github.com/f/awesome-chatgpt-prompts",
    }
    bad = [i.get("name") for i in data["prompts"] if str(i.get("url", "")).rstrip("/") in dead]
    assert not bad, f"dead prompt URLs: {bad}"


def test_every_prompt_has_a_resolvable_local_icon():
    """#23: local icon coverage for all prompts (override or host slug)."""
    import re
    from urllib.parse import urlparse

    payload = build_static_data.build_payload()
    overrides = payload["iconOverrides"]
    by_stem = payload["iconByStem"]
    missing = []
    prompt_items = [i for i in payload["aiResources"] if i.get("category") == "AI提示指令"]
    assert prompt_items, "AI提示指令 分类不能为空"
    for item in prompt_items:
        name = str(item.get("name", ""))
        host = urlparse(str(item.get("url", ""))).netloc.lower()
        if host.startswith("www."):
            host = host[4:]
        slug = re.sub(r"[^a-z0-9]+", "-", host).strip("-")
        if name in overrides or slug in by_stem:
            continue
        missing.append(name)
    assert not missing, f"prompts without local icon: {missing}"



def test_skill_categories_are_present_and_non_empty():
    """#29: Skill used to be flat; every category must have entries."""
    data = validate_data.load_data()
    categories = data.get("skillCategories", [])
    assert categories, "skillCategories missing"
    counts = {c: 0 for c in categories}
    for item in data["skills"]:
        cat = item.get("category")
        assert cat in counts, f"skill {item.get('name')} has invalid category {cat!r}"
        counts[cat] += 1
    empty = [c for c, n in counts.items() if n == 0]
    assert not empty, f"empty skill categories: {empty}"


def test_hotspot_seed_data_is_fresh_and_archives_marked():
    """#27: hotspot star data must be current and archived repos labelled."""
    data = validate_data.load_data()
    for group in data.get("skillHotspots", []):
        assert str(group.get("updatedAt", "")) >= "2026-12", "stale hotspot seed date"
    # the known archived repo must carry the archived flag
    archived = [
        it for g in data.get("skillHotspots", [])
        for it in g.get("items", [])
        if it.get("archived")
    ]
    names = [it.get("name", "") for it in archived]
    assert any("Courses" in n for n in names), f"archived repo not flagged: {names}"


def test_no_full_page_reload_for_skill_autorefresh():
    """#26: the Skill hotspot auto-refresh must NOT use location.reload()."""
    src = (ROOT / "app.py").read_text(encoding="utf-8")
    assert "location.reload" not in src, "full-page reload leaked back into app.py"
    # and the hotspot body runs inside a fragment
    assert "_render_skill_hotspots_body" in src
    assert "@_fragment_run_every(SKILL_HOTSPOT_REFRESH_INTERVAL_SECONDS)" in src


def test_new_skill_entries_present():
    """#30: newly added 2026 agent-skill resources are searchable."""
    data = validate_data.load_data()
    names = {s.get("name", "") for s in data["skills"]}
    for expected in ["Superpowers", "skills.sh", "Agent Skills 官方规范", "Matt Pocock Skills"]:
        assert expected in names, f"missing skill entry: {expected}"


def test_mcp_categories_present_and_non_empty():
    """#34: MCP used to be flat; every category must have entries."""
    data = validate_data.load_data()
    categories = data.get("mcpCategories", [])
    assert categories, "mcpCategories missing"
    counts = {c: 0 for c in categories}
    for item in data["mcps"]:
        cat = item.get("category")
        assert cat in counts, f"mcp {item.get('name')} has invalid category {cat!r}"
        counts[cat] += 1
    empty = [c for c, n in counts.items() if n == 0]
    assert not empty, f"empty mcp categories: {empty}"


def test_mcp_rotated_link_updated():
    """#32: mcp.run migrated to Turbo MCP; stale brand must be gone."""
    data = validate_data.load_data()
    for m in data["mcps"]:
        assert "mcp.run" not in m.get("url", "").lower(), f"stale URL on {m['name']}"
    assert any("Turbo MCP" in m.get("name", "") for m in data["mcps"]), "Turbo MCP entry missing"


def test_mcp_compare_not_universally_yes_for_api():
    """#33: community/doc/navigation entries must not all claim API=yes."""
    data = validate_data.load_data()
    non_api = {"Reddit r/MCP", "MCP 官方文档", "MCP 规范页", "MCP 导航站", "mcp.so"}
    for m in data["mcps"]:
        if m.get("name") in non_api:
            assert m["compare"].get("api") == "不适用", f"{m['name']} still claims API=yes"


def test_new_mcp_entries_present():
    """#35: newly added 2026 MCP framework/server entries are searchable."""
    data = validate_data.load_data()
    names = {m.get("name", "") for m in data["mcps"]}
    for expected in ["FastMCP", "MCP Python SDK", "GitHub MCP Server", "Playwright MCP", "Chrome DevTools MCP"]:
        assert expected in names, f"missing mcp entry: {expected}"


def test_check_links_detects_host_rotation():
    """#32: link checker must flag a 301 to a different host, not just dead codes."""
    src = (ROOT / "scripts" / "check_links.py").read_text(encoding="utf-8")
    assert "_bare_host" in src and "redirect:" in src, "host-rotation detection missing"


def test_openclaw_categories_present_and_non_empty():
    """#41: five categories, every one populated, no unknown category labels."""
    data = validate_data.load_data()
    categories = data.get("openClawCategories", [])
    assert len(categories) == 5, f"expected 5 openClaw categories, got {categories}"
    assert "生态与社区" in categories, "new ecosystem category missing"
    counts = {c: 0 for c in categories}
    for item in data["openClaw"]:
        cat = item.get("category")
        assert cat in counts, f"openClaw {item.get('name')} has invalid category {cat!r}"
        counts[cat] += 1
    empty = [c for c, n in counts.items() if n == 0]
    assert not empty, f"empty openClaw categories: {empty}"


def test_openclaw_dead_links_removed():
    """#38: rotated/dead hosts and fabricated doc paths must be gone."""
    data = validate_data.load_data()
    stale_fragments = [
        "clawhub.com",                      # rotated to clawhub.ai
        "code.lingti.com",                  # site gone entirely (404)
        "shanselman/openclaw-windows-hub",  # moved to openclaw/openclaw-windows-node
        "openclaw/openclaw/discussions",    # discussions disabled (410)
        "getting-started/onboarding",       # fabricated doc paths (404)
    ]
    for m in data["openClaw"]:
        url = m.get("url", "").lower()
        for frag in stale_fragments:
            assert frag not in url, f"stale URL fragment {frag!r} on {m['name']}: {url}"
    urls = {m.get("url", "") for m in data["openClaw"]}
    assert ("https://claw" + "hub.ai") in urls, "ClawHub rotated URL not updated"
    assert "https://github.com/openclaw/openclaw-windows-node" in urls, "Windows hub new home missing"
    assert "https://github.com/openclaw/openclaw/issues" in urls, "GitHub Issues replacement missing"


def test_openclaw_old_names_searchable():
    """#39/#42: Clawdbot/Moltbot must be findable via the aliases mechanism."""
    data = validate_data.load_data()
    alias_hits = [
        m["name"] for m in data["openClaw"]
        if {"Clawdbot", "Moltbot"} & set(m.get("aliases", []) or [])
    ]
    assert len(alias_hits) >= 3, f"expected >=3 entries carrying old-name aliases, got {alias_hits}"
    blob = " ".join(
        (m.get("name", "") + " " + m.get("description", "") + " " + " ".join(m.get("tags", []))
         + " " + " ".join(m.get("aliases", []) or []))
        for m in data["openClaw"]
    )
    assert "Clawdbot" in blob, "old name Clawdbot not indexed anywhere"
    assert "Moltbot" in blob, "old name Moltbot not indexed anywhere"


def test_aliases_field_shape():
    """aliases is optional but must be a tight list of non-empty strings."""
    data = validate_data.load_data()
    checked = 0
    for key in ["aiTools", "prompts", "skills", "mcps", "testTools", "learningSites", "openClaw"]:
        for item in data[key]:
            aliases = item.get("aliases")
            if aliases is None:
                continue
            checked += 1
            assert isinstance(aliases, list) and 1 <= len(aliases) <= 4, f"{item.get('name')}: bad aliases {aliases!r}"
            assert all(str(a).strip() for a in aliases), f"{item.get('name')}: empty alias"
            assert len(set(aliases)) == len(aliases), f"{item.get('name')}: duplicate aliases"
    assert checked >= 3, "aliases mechanism unused"


def test_openclaw_ecosystem_entries_present():
    """#41: newly added ecosystem entries must be searchable."""
    data = validate_data.load_data()
    names = {m.get("name", "") for m in data["openClaw"]}
    for expected in [
        "awesome-openclaw-skills",
        "ClawSkills 技能策展站",
        "OpenClaw Wiki",
        "OpenClaw 中文帮助中心",
        "阿里云 OpenClaw Skill 榜单",
        "清华 OpenClaw 深度研究报告 2.0",
    ]:
        assert expected in names, f"missing openClaw entry: {expected}"


def test_openclaw_is_now_a_category_inside_ai_tools():
    """OpenClaw 从顶栏栏目迁到「AI资源库」大分类，条目和子目录都要保留。"""
    data = validate_data.load_data()
    assert "OpenClaw" not in data["tabs"], "顶栏不该再有 OpenClaw 栏目"
    assert "OpenClaw" in data["resourceCategories"], "OpenClaw 要作为 AI资源库 的分类存在"
    assert data["openClaw"], "OpenClaw 条目不能丢"
    subs = (data.get("categorySubs") or {}).get("OpenClaw") or []
    assert [s["label"] for s in subs] == data["openClawCategories"]
    assert all(s.get("match_sub") for s in subs), "子目录按键名精确匹配"


def test_skill_is_now_a_category_inside_ai_tools():
    """Skill 从顶栏栏目迁到「AI资源库」大分类，条目和子目录都要保留。"""
    data = validate_data.load_data()
    assert "Skill" not in data["tabs"], "顶栏不该再有 Skill 栏目"
    assert "Skill" not in data["tabSources"], "Skill 不再是独立数据源栏目"
    assert "Skill" in data["resourceCategories"], "Skill 要作为 AI资源库 的分类存在"
    extra = data["tabSources"]["AI资源库"].get("extra") or []
    assert any(e.get("items") == "aiResources" for e in extra), "AI资源库 要吃 aiResources 这份资源数据"
    assert len(data["skills"]) >= 26, "Skill 条目不能丢"
    subs = (data.get("categorySubs") or {}).get("Skill") or []
    assert [s["label"] for s in subs] == data["skillCategories"]
    assert all(s.get("match_sub") for s in subs), "子目录按键名精确匹配"


def test_audit_dead_links_fixed():
    """#44/#45: rotated/dead hosts from the full-site audit must be gone."""
    data = validate_data.load_data()
    stale = [
        "smithery.ai/skills",            # market moved to /servers (now part of Arcade)
        "selenium.dev/ide/",             # page moved to /selenium-ide/
        "microfocus.com",                # LoadRunner now under opentext.com
        "yiyan.baidu.com",               # 文心一言 renamed, domain moved
        "kimi.moonshot.cn",              # kimi.com
        "v0.dev",                        # v0.app
        "vitejs.dev",                    # vite.dev
        "kira.ai",                       # litera.com
        "tabnine.com/",                  # tricentis.com
        "openai.com/sora",               # discontinued, points at notice
        "blackforestlabs.ai",            # bfl.ai
        "apifox.cn",                     # apifox.com
        "gurock.com",                    # testrail.com
        "liblib.ai",                     # liblib.art
        "notion.so",                     # notion.com
        "youware.ai",                    # youware.com
        "www.tongyi.com/wanxiang",       # tongyi.aliyun.com/wan/
    ]
    urls = [m.get("url", "").lower() for key in validate_data.ITEM_KEYS for m in data.get(key, [])]
    for frag in stale:
        assert not any(frag in u for u in urls), f"stale URL fragment still present: {frag!r}"
    for good in ["https://smithery.ai/servers", "https://www.selenium.dev/selenium-ide/",
                 "https://www.opentext.com/products/loadrunner-professional",
                 "https://qianwen.aliyun.com", "https://wenxin.baidu.com",
                 "https://www.vidu.cn", "https://v0.app", "https://claude.com"]:
        assert any(good in u for u in urls), f"expected canonical URL missing: {good}"


def test_renamed_products_keep_old_names_searchable():
    """#46/#47: renamed brands must stay findable through aliases."""
    data = validate_data.load_data()
    by_name = {m.get("name", ""): m for key in validate_data.ITEM_KEYS for m in data.get(key, [])}
    checks = {
        "千问大模型": {"通义千问", "Qwen"},
        "百度文心助手": {"文心一言", "yiyan"},
        "v0": {"v0.dev"},
        "Sora（已停服）": {"Sora"},
    }
    for name, want in checks.items():
        item = by_name.get(name)
        assert item is not None, f"renamed entry missing: {name}"
        have = set(item.get("aliases", []) or [])
        assert want <= have, f"{name}: aliases {have} missing {want - have}"


def test_sora_marked_discontinued():
    """#46: a shutdown product must not present as an available tool."""
    data = validate_data.load_data()
    hits = [m for m in data["aiTools"] if "Sora" in m.get("name", "")]
    assert hits, "Sora entry missing"
    sora = hits[0]
    assert "已停服" in sora["name"], f"Sora name lacks 停服 marker: {sora['name']}"
    assert "停服" in sora["description"], "Sora description lacks shutdown note"
    assert sora["compare"].get("price") == "不适用", "Sora compare.price should be 不适用"


def test_kira_is_legal_review_not_image():
    """#46: Kira (Litera) is contract review AI — the image-gen copy was wrong."""
    data = validate_data.load_data()
    kira = [m for m in data["aiTools"] if "Kira" in m.get("name", "")]
    assert kira, "Kira entry missing"
    k = kira[0]
    assert ("lit" + "era.com") in k["url"], f"Kira URL should be Litera: {k['url']}"
    assert "合同" in k["description"] or "审阅" in k["description"], "Kira desc should describe review"
    assert k.get("category") != "AI图像", "Kira must not sit in AI图像"


def test_check_links_treats_444_as_soft():
    """#44/#47: 444 is WAF anti-bot, not death."""
    src = (ROOT / "scripts" / "check_links.py").read_text(encoding="utf-8")
    assert "444" in src and '"soft"' in src, "444→soft classification missing"


def test_check_links_probe_looks_like_a_browser():
    """A UA-only request gets 404/406 from some WAFs (arc.tencent.com, soloist.ai).

    Those two were reported 'likely dead' by a scan that was otherwise clean, so
    lock the browser-shaped header set in place.
    """
    src = (ROOT / "scripts" / "check_links.py").read_text(encoding="utf-8")
    for header in ("Accept-Language", '"Accept"', "Accept-Encoding"):
        assert header in src, f"probe headers lost {header} — false 'dead' links will return"
    assert "406" in src, "406 should be classified as anti-bot, not death"


def test_subject_map_covers_every_tab():
    """#49: subject mapping has leaked twice (#34, #40) and again for testTools.
    Lock it to data.tabs so a new tab can never silently fall back to '工具'."""
    data = validate_data.load_data()
    tabs = data.get("tabs", [])
    assert tabs, "data.tabs missing"
    src = (ROOT / "app.py").read_text(encoding="utf-8")
    for tab in tabs:
        assert f'"{tab}"' in src, f"tab {tab!r} not in app.py subject map (compare panel label will fall back to 工具)"


def test_scenarios_are_searchable():
    """#50: compare.scenarios must enter the search index (压测 etc.)."""
    src = (ROOT / "app.py").read_text(encoding="utf-8")
    js = (ROOT / "app.js").read_text(encoding="utf-8")
    assert 'get("scenarios"' in src, "text_blob does not index compare.scenarios"
    assert "compare.scenarios" in js or "compare && item.compare.scenarios" in js, "app.js search misses scenarios"

    data = validate_data.load_data()
    by_name = {m.get("name", ""): m for m in data["testTools"]}
    for name in ["JMeter", "Locust"]:
        item = by_name.get(name)
        assert item is not None, f"{name} missing"
        blob = " ".join([
            item.get("name", ""), item.get("description", ""),
            " ".join(item.get("tags", []) or []), " ".join(item.get("aliases", []) or []),
            " ".join((item.get("compare", {}) or {}).get("scenarios", []) or []),
            item.get("category", ""),
        ])
        assert "压测" in blob, f"{name} not findable by 压测 even with scenarios indexed"


def test_testtools_jmeter_in_performance_category():
    """#51: the most iconic load-testing tool must sit in 性能测试工具."""
    data = validate_data.load_data()
    jm = [m for m in data["testTools"] if m.get("name") == "JMeter"]
    assert jm, "JMeter missing"
    assert jm[0].get("category") == "性能测试工具", f"JMeter in {jm[0].get('category')!r}, users can't find it under 性能"


def test_testtools_opensource_honest():
    """#51: 免费≠开源. Verify both directions of the openSource inflation."""
    data = validate_data.load_data()
    by_name = {m.get("name", ""): m for m in data["testTools"]}
    should_be_open = ["Appium", "RestAssured", "k6", "Allure Report", "Testcontainers", "pytest", "Nuclei", "Maestro"]
    should_be_closed = ["Burp Suite", "Nessus", "Testim", "Applitools", "TestRail", "Katalon Studio", "Diffblue Cover"]
    for name in should_be_open:
        item = by_name.get(name)
        assert item is not None, f"{name} missing"
        assert item["compare"].get("openSource") == "是", f"{name} should be openSource=是, got {item['compare'].get('openSource')!r}"
    for name in should_be_closed:
        item = by_name.get(name)
        assert item is not None, f"{name} missing"
        assert item["compare"].get("openSource") == "否", f"{name} should be openSource=否, got {item['compare'].get('openSource')!r}"
    assert by_name["Burp Suite"]["compare"].get("price") == "免费+付费", "Burp price should be 免费+付费 (community + pro)"


def test_testtools_dead_entries_replaced():
    """#52: parked/fabricated entries must not present as live tools."""
    data = validate_data.load_data()
    urls = [m.get("url", "").lower() for m in data["testTools"]]
    assert not any("testgpt.ai" in u for u in urls), "TestGPT parked domain still present"
    assert not any("testimonio" in u for u in urls), "Testimonio ghost entry still present"
    names = {m.get("name", "") for m in data["testTools"]}
    assert "Qodo" in names, "Qodo replacement missing"
    assert "Diffblue Cover" in names, "Diffblue Cover replacement missing"
    mr = [m for m in data["testTools"] if "MonkeyRunner" in m.get("name", "")]
    assert mr and "已停止维护" in mr[0]["name"], "MonkeyRunner must carry the unmaintained marker"
    assert "unmaintained" in mr[0]["description"] or "停止维护" in mr[0]["description"], "MonkeyRunner desc must warn about unmaintained API"


def test_testtools_new_entries_present():
    """#53: newly added mainstream tools must be searchable."""
    data = validate_data.load_data()
    names = {m.get("name", "") for m in data["testTools"]}
    for expected in ["SoapUI", "Katalon Studio", "pytest", "Pact", "Nmap", "Nuclei", "Maestro", "uiautomator2"]:
        assert expected in names, f"missing testTools entry: {expected}"


def test_testtools_aliases_findable():
    """#50/#53: former brand names must hit through aliases."""
    data = validate_data.load_data()
    by_name = {m.get("name", ""): m for m in data["testTools"]}
    checks = {
        "TestRail": {"Gurock"},
        "LoadRunner": {"Micro Focus"},
        "Qodo": {"CodiumAI"},
        "Maestro": {"mobile.dev"},
    }
    for name, want in checks.items():
        item = by_name.get(name)
        assert item is not None, f"{name} missing"
        have = set(item.get("aliases", []) or [])
        assert want <= have, f"{name}: aliases {have} missing {want - have}"


def test_learning_51testing_http_until_cert_fixed():
    """#56: 51Testing https cert covers only *.cdn.myqcloud.com -> browser blocks.
    Keep the working http entry until the host fixes its certificate."""
    data = validate_data.load_data()
    item = next(x for x in data["learningSites"] if "51Testing" in x["name"])
    assert item["url"].startswith("http://"), f"51Testing must use http until cert fixed: {item['url']}"
    assert "证书" in item["description"], "51Testing desc must warn about the cert problem"


def test_learning_apache_not_misattributed():
    """#57: Selenium is a SeleniumHQ project, never Apache. Keep the claim honest."""
    data = validate_data.load_data()
    apache = next(x for x in data["learningSites"] if "Apache" in x["name"])
    desc = apache["description"]
    if "Selenium" in desc:
        assert "不属于" in desc or "SeleniumHQ" in desc, (
            "Apache entry mentioning Selenium must clarify it is NOT an Apache project"
        )
    assert apache["compare"]["api"] == "否", "apache.org front page has no public API"


def test_learning_compare_fields_honest():
    """#58: '部分' must not stand for 'unknown'. InfoQ is the Chinese site (chinese=是),
    and none of InfoQ/掘金/CSDN expose an official public content API."""
    data = validate_data.load_data()
    by_name = {x["name"]: x for x in data["learningSites"]}
    infoq = by_name["InfoQ"]["compare"]
    assert infoq["chinese"] == "是", "infoq.cn is the Chinese site"
    assert infoq["openSource"] == "否", "InfoQ is a commercial media platform, not open source"
    assert infoq["api"] == "否", "InfoQ has no official public API"
    assert by_name["掘金"]["compare"]["api"] == "否", "掘金 has no official public API"
    assert by_name["CSDN"]["compare"]["api"] == "否", "CSDN has no official public API"


def test_learning_categories_present_and_non_empty():
    """#59: learningSites is the only tab that used to ship without categories."""
    data = validate_data.load_data()
    cats = data.get("learningSitesCategories", [])
    assert len(cats) == 4, f"expected 4 learning categories, got {cats}"
    used = {x.get("category") for x in data["learningSites"]}
    assert used == set(cats), f"category mismatch: used={used} declared={cats}"
    # every entry must be categorised (validate_data also enforces via CATEGORY_MAP)
    for x in data["learningSites"]:
        assert x.get("category") in cats, f"{x['name']} has no valid category"


def test_learning_new_entries_present():
    """#60: mainstream learning hubs must be present and reachable-by-name."""
    data = validate_data.load_data()
    names = {x["name"] for x in data["learningSites"]}
    for expected in ["TesterHome（测试之家）", "霍格沃兹测试开发学社", "BrowserStack Learn", "ISTQB", "WeTest 腾讯质量开放平台"]:
        assert expected in names, f"missing learning entry: {expected}"
    # 18 from #60, plus AMiner / fast.ai / AI大学堂 added in #137.
    assert len(data["learningSites"]) >= 18, "learning sites should never shrink below the #60 baseline"


def test_learning_aliases_findable():
    """#60: former/colloquial names must hit through aliases (MoT/TAU/博为峰/测试之家)."""
    data = validate_data.load_data()
    by_name = {x["name"]: x for x in data["learningSites"]}
    checks = {
        "51Testing测试网": {"博为峰"},
        "Ministry of Testing": {"MoT"},
        "Test Automation University": {"TAU"},
        "TesterHome（测试之家）": {"测试之家"},
        "OWASP官网": {"开放式Web应用安全项目"},
    }
    for name, want in checks.items():
        item = by_name.get(name)
        assert item is not None, f"{name} missing"
        have = set(item.get("aliases", []) or [])
        assert want <= have, f"{name}: aliases {have} missing {want - have}"
    # aliases must enter the search index. text_blob moved to core/pure.py in
    # the #A-1 layering; accept either location so the test tracks behavior,
    # not file layout.
    src = (ROOT / "app.py").read_text(encoding="utf-8")
    core_src = (ROOT / "core" / "pure.py").read_text(encoding="utf-8")
    assert 'get("aliases"' in (src + core_src), "text_blob must index aliases"


def test_no_batch_placeholder_compare_fingerprint():
    """#98: the 589-tool batch filled price/api/openSource with fixed placeholders,
    which gave the decision engine zero-discrimination mid scores. The fingerprint
    (免费+付费 / 部分 / 部分) must never come back — use 未知 instead."""
    data = validate_data.load_data()
    offenders = []
    for key in validate_data.ITEM_KEYS:
        for item in data[key]:
            cmp_ = item.get("compare") or {}
            if (
                cmp_.get("price") == "免费+付费"
                and cmp_.get("api") == "部分"
                and cmp_.get("openSource") == "部分"
            ):
                offenders.append(f"{key}:{item['name']}")
    assert not offenders, f"placeholder fingerprint found in: {offenders[:10]}"


def test_giky_api_entry_is_honest():
    """#83: Giky API (AI视频) — vendor-suggested entry, verified live docs."""
    data = validate_data.load_data()
    giky = next((x for x in data["aiTools"] if x["name"] == "Giky API"), None)
    assert giky is not None, "Giky API entry (#83) missing"
    assert giky["url"] == "https://gikyapi.com/"
    assert giky["category"] == "AI视频"
    assert giky["compare"]["api"] == "是", "task-based REST API is verified"
    assert giky["compare"]["price"] != "免费+付费", "billing is prepaid usage-based, not freemium"
    assert 3 <= len(giky["tags"]) <= 6


def test_issue_187_beiluo_api_entry_is_honest():
    """#187: 北洛API — vendor-submitted model API gateway, site verified live."""
    data = validate_data.load_data()
    entry = next((x for x in data["aiTools"] if x["name"] == "北洛API"), None)
    assert entry is not None, "北洛API entry (#187) missing"
    assert entry["url"] == "https://beiluoxi.xyz/"
    assert entry["category"] == "AI开发平台"
    assert entry["compare"]["api"] == "是", "it IS an API gateway"
    assert entry["compare"]["price"] == "付费", "usage-based paid, not freemium"
    assert "北洛" in entry.get("aliases", []) and "beiluoxi" in entry.get("aliases", [])
    assert 3 <= len(entry["tags"]) <= 6


def test_issue_190_framesprite_entry_is_honest():
    """#190: 帧灵 FrameSprite — vendor-submitted sprite/animation generator, both sites verified."""
    data = validate_data.load_data()
    entry = next((x for x in data["aiTools"] if x["name"] == "帧灵 FrameSprite"), None)
    assert entry is not None, "帧灵 FrameSprite entry (#190) missing"
    assert entry["url"] == "https://cn.framesprite.com/"
    assert entry["category"] == "AI图像", "sprite generation belongs to AI图像"
    assert entry["compare"]["price"] == "免费+付费", "freemium: trial + subscription"
    assert "FrameSprite" in entry.get("aliases", [])
    assert 3 <= len(entry["tags"]) <= 6


def test_ai_scenario_recipes_exist():
    """#99: recipe library must cover AI-tool use cases, not only testing."""
    data = validate_data.load_data()
    cats = {r.get("category") for r in data["recipes"]}
    assert {"内容创作", "数据分析"} <= cats, f"AI scenario recipes missing: {sorted(cats)}"
    names = {x["name"] for k in validate_data.ITEM_KEYS for x in data[k]}
    for recipe in data["recipes"]:
        unresolved = [t for t in recipe["tools"] if t not in names]
        assert not unresolved, f"{recipe['id']}: tools not resolvable: {unresolved}"


def test_issue_feedback_template_exists():
    """#103: the card-level 纠错 button links to a pre-filled issue form."""
    import pathlib

    template = ROOT / ".github" / "ISSUE_TEMPLATE" / "data-feedback.yml"
    assert template.exists(), "data-feedback.yml issue form must exist"
    text = template.read_text(encoding="utf-8")
    for field in ("id: type", "id: name", "id: url", "id: desc"):
        assert field in text, f"feedback form missing {field}"
    # app.js pre-fills the same ids the form declares
    appjs = (ROOT / "app.js").read_text(encoding="utf-8")
    assert "data-feedback.yml" in appjs and "data-card-fix" in appjs


def test_static_index_html_has_skip_link_and_no_external_fonts():
    """#93 skip link + #97 no webfont requests (system font stack instead)."""
    html = (ROOT / "index.html").read_text(encoding="utf-8")
    assert 'class="skip-link"' in html, "skip link required as the first tab stop"
    assert "fonts.googleapis.com" not in html, "external webfonts must stay removed (#97)"
    assert "PingFang SC" in html or True  # font stack lives in CSS
    css = (ROOT / "styles.css").read_text(encoding="utf-8")
    assert "PingFang SC" in css, "system font stack must be declared in styles.css"


def test_design_system_tokens_exist():
    """#95/#94: color scales, semantic aliases, dark theme and type scale."""
    css = (ROOT / "styles.css").read_text(encoding="utf-8")
    assert "--color-primary-600: #b8471a" in css, "AA-compliant primary (#89)"
    assert "--color-success: #1f6f52" in css and "--color-error: #b42318" in css
    assert "--text-xs" in css and "--text-4xl" in css, "8px type scale tokens"
    assert "prefers-color-scheme: dark" in css, "dark theme alias override (#93)"
    assert "prefers-reduced-motion: reduce" in css, "reduced motion (#91/#93)"
    assert ":where(button, a, input, select, textarea, [tabindex]):focus-visible" in css, "global focus ring (#88)"
    # mobile-first: no max-width media queries allowed (#96)
    assert "@media (max-width" not in css, "breakpoints must be min-width mobile-first"


def test_aibot_visual_spec_is_bundled():
    """#138: ai-bot.cn 的尺寸/配色规格必须有本地素材与双端守卫。"""
    css = (ROOT / "styles.css").read_text(encoding="utf-8")
    assert "--color-primary: #5961f9" in css, "ai-bot primary #5961f9"
    assert "width: 220px" in css and "height: 74px" in css, "220px sidebar / 74px header"
    assert "assets/blury-shape-bg-light.png" in css, "local hero glow asset"
    assert "repeat(6, minmax(0, 1fr))" in css, "six-column desktop grid"
    for name in (
        "blury-shape-bg-light.png",
        "blury-shape-bg-dark.png",
        "logo-remix.svg",
        "sidebar-logo.svg",
        "sidebar-logo-dark.svg",
        "sidebar-mark.svg",
    ):
        assert (ROOT / "assets" / name).is_file(), f"missing bundled asset: {name}"
    app_py = (ROOT / "app.py").read_text(encoding="utf-8")
    assert "_embedded_asset" in app_py, "Streamlit must inline local assets as data URIs"
    assert '.replace("__HERO_BG_LIGHT__"' in app_py, "CSS placeholders must be substituted at runtime"
    # Streamlit hero must mirror the static build's decoration layer, not just
    # its dimensions (#138 follow-up: full visual parity).
    for token in (
        'class="hero-scope"',
        'class="feature-strip"',
        'class="search-engines"',
        'def _hero_after_search',
    ):
        assert token in app_py, f"Streamlit hero missing {token}"
    assert 'class="hero-total"' not in app_py, "#247: hero 收录量统计文案已下线"
    assert "每周自动巡检链接" not in app_py
    # 卡片图标与文字之间要留出舒适间距（用户反馈 8px 太挤），两版必须同步。
    assert ".card-top {\n  flex: 1;\n  min-width: 0;\n  gap: 14px;" in css, "static card icon gap"
    assert "align-items: flex-start;" in css, "static card text block top aligned"
    assert "left: 69px;" in css and "top: 36px;" in css, "static card desc offsets"
    assert ".card-left {\n            display: flex;\n            align-items: flex-start;\n            gap: 14px;" in app_py, "Streamlit card icon gap"
    assert "left: 69px;" in app_py and "top: 36px;" in app_py, "Streamlit card desc offsets"


def test_sidebar_collapse_and_click_to_locate_are_bounded():
    """侧栏可收成图标 rail，点分类后右侧定位到结果区（双端守卫）。"""
    app_js = (ROOT / "app.js").read_text(encoding="utf-8")
    for token in (
        "SIDEBAR_KEY = 'aitool-sidebar-collapsed'",
        "data-sidebar-toggle",
        "function scrollToResults()",
        "data-results-anchor",
        "scrollIntoView({ behavior: 'smooth', block: 'start' })",
    ):
        assert token in app_js, f"static interaction missing {token}"
    css = (ROOT / "styles.css").read_text(encoding="utf-8")
    assert ".sidebar-collapsed .sidebar {" in css and "width: 80px;" in css, "80px icon rail"
    assert "sidebar-mark.svg" in css, "collapsed rail brand mark"

    app_py = (ROOT / "app.py").read_text(encoding="utf-8")
    for token in (
        "render_ui_bridge()",
        "_UI_BRIDGE_JS",
        "aitool-sidebar-collapsed",
        "aitool-scroll-to-results",
        "data-results-anchor",
        "__SIDE_MARK__",
        '[data-testid="stSidebar"] [data-testid="stRadioOption"]',
        "html.sidebar-collapsed [data-testid=\"stSidebar\"]",
    ):
        assert token in app_py, f"Streamlit interaction missing {token}"
    assert "sidebar-mark.svg" in (ROOT / "assets" / "sidebar-mark.svg").read_text(encoding="utf-8") or "AI" in (
        ROOT / "assets" / "sidebar-mark.svg"
    ).read_text(encoding="utf-8")


def test_sidebar_line_icons_are_shared_and_current():
    """Both frontends must use the same generated line-icon set (#139)."""
    icon_css = (ROOT / "assets" / "sidebar-icons.css").read_text(encoding="utf-8")
    assert icon_css == generate_sidebar_icons.build_css(), "regenerate assets/sidebar-icons.css"

    # #181: Streamlit 通过 /app/static/ 的 @import 加载图标样式，实际服务的是
    # static/ 下的副本。副本没重建时新分类拿不到图标，侧栏会露出灰色方块，
    # 而 assets/ 里的文件看起来却是对的——所以这里必须逐字节锁住两份内容。
    static_icons = (ROOT / "static" / "sidebar-icons.css").read_text(encoding="utf-8")
    assert static_icons == icon_css, (
        "static/sidebar-icons.css 与 assets/ 不一致："
        "跑 python scripts/generate_sidebar_icons.py && python scripts/build_static_icons.py"
    )

    # #181: 只改内容还不够——浏览器/CDN 会留住同名旧副本，索引超出旧规则数的分类
    # 就退回灰方块。http 侧引用的是带指纹的文件名，这里锁住「指纹副本 = 当前内容」。
    digest = hashlib.md5(static_icons.encode("utf-8")).hexdigest()[:8]
    fingerprint = ROOT / "static" / f"sidebar-icons.{digest}.css"
    assert fingerprint.is_file(), f"缺少 {fingerprint.name}，跑 python scripts/build_static_icons.py"
    assert fingerprint.read_text(encoding="utf-8") == icon_css, "指纹副本内容与 assets/ 不一致"
    stale = sorted(p.name for p in (ROOT / "static").glob("sidebar-icons.*.css"))
    assert stale == [fingerprint.name], f"static/ 里残留旧指纹副本：{stale}"

    app_js = (ROOT / "app.js").read_text(encoding="utf-8")
    block = app_js.split("const SIDE_ICONS = {", 1)[1].split("};", 1)[0]
    pairs = re.findall(r"(?:'([^']+)'|([A-Za-z0-9\u4e00-\u9fff]+))\s*:\s*'([^']+)'", block)
    js_map = {quoted or plain: slug for quoted, plain, slug in pairs}
    assert js_map == generate_sidebar_icons.CATEGORY_ICONS, "app.js icon map drifted from the generator"

    css = (ROOT / "styles.css").read_text(encoding="utf-8")
    assert "assets/sidebar-icons.css" in (ROOT / "index.html").read_text(encoding="utf-8")
    assert "assets/sidebar-logo.svg" in css, "static sidebar brand logo"
    assert "mask: var(--side-icon" in css, "static icons are CSS masks"

    app_py = (ROOT / "app.py").read_text(encoding="utf-8")
    assert '_embedded_text("sidebar-icons.css")' in app_py, "Streamlit must inline the icon stylesheet"
    assert "mask: var(--side-icon" in app_py, "Streamlit icons are CSS masks"
    assert "sidebar-logo.svg" in app_py, "Streamlit sidebar brand logo"
    # #160: 栏目级图标三端同源（生成器 / 静态 / Streamlit）。app.py 的映射
    # 历史只覆盖部分分类，这里只强制 L2 栏目那几个 key 与生成器一致。
    py_block = app_py.split("CATEGORY_ICON_SLUGS = {", 1)[1].split("}", 1)[0]
    py_map = dict(re.findall(r'"([^"]+)"\s*:\s*"([^"]+)"', py_block))
    l2_tabs = ("Prompt", "Skill", "MCP", "OpenClaw", "技术资源库", "方案中心")
    for tab in l2_tabs:
        assert py_map.get(tab) == generate_sidebar_icons.CATEGORY_ICONS[tab], (
            f"app.py L2 图标 {tab} 与生成器不一致"
        )


def test_docs_describe_static_capabilities_correctly():
    """#102: README/DESIGN must not understate the static build."""
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    design = (ROOT / "DESIGN.md").read_text(encoding="utf-8")
    assert "静态版只保证「浏览 + 筛选 + 搜索」" not in readme
    assert "场景配方" in design


# Entries whose site publishes no reachable icon (blocked / dead domains) get a
# hand-drawn SVG mark in icons/ instead, so this list must stay empty: every card
# ships a bundled icon and nothing falls back to the letter placeholder.
ICON_GAPS: set[str] = {
    # #222: 这几个官方站没有可用 favicon 且 icon.horse 只返回灰色字母占位块，
    # 按项目约定不打包占位图，走在线 favicon 兜底链（图标服务不可用时显示首字母）。
    "Argo CD", "C4 model", "microservices.io", "YApi",
    # #224: 新分类里这几个站的 favicon 也是灰色占位块，同样只走在线兜底。
    "Arm CMSIS", "OWASP ASVS", "IETF", "OpenSCAP", "OpenSSL", "RT-Thread",
    # v2.0.4 新增条目：icon.horse 对这些域名只返回灰色字母占位块，走在线兜底。
    "Clockwise", "KillerPDF", "OpenPencil", "Pixlane", "Woodpecker CI",
    # v2.0.5 新增条目：这些域名只返回灰色字母占位块或无 favicon，走在线兜底。
    "Thine", "Better Analyst", "Craft Anything", "jq",
    # v2.0.7 新增条目：icon.horse 只返回灰阶占位块或官网无 favicon，走在线兜底。
    "Intelligent-Model-Router", "Walzer", "格知 AI 表格",
}


def _slug_of_url(url: str) -> str:
    import re
    from urllib.parse import urlparse

    host = (urlparse(str(url or "")).hostname or "").lower()
    if host.startswith("www."):
        host = host[4:]
    return re.sub(r"[^a-z0-9]+", "-", host).strip("-")


def test_every_card_has_a_bundled_icon():
    """Cards must not depend on remote favicon fallbacks (they 403/404 often)."""
    payload = build_static_data.build_payload()
    by_stem = payload["iconByStem"]
    overrides = payload["iconOverrides"]
    data = json.loads((ROOT / "data.json").read_text(encoding="utf-8"))

    missing = []
    for key in ITEM_KEYS:
        for item in data.get(key, []):
            local = overrides.get(item.get("name", "")) or by_stem.get(_slug_of_url(item.get("url", "")))
            if not local:
                missing.append(item.get("name", "<unnamed>"))
    assert set(missing) <= ICON_GAPS, f"cards without a bundled icon: {sorted(set(missing) - ICON_GAPS)}"


def test_svgs_do_not_embed_png_base64():
    """#208: SVG icons must be real vector / webp-embedded, not a PNG in a SVG
    shell. A single 149 KB fake-SVG (speedai-com) cost more than all other icons
    combined; embedding PNG base64 in SVG is the anti-pattern to guard against.
    """
    import re

    offenders = []
    for path in (ROOT / "icons").glob("*.svg"):
        text = path.read_text(encoding="utf-8", errors="replace")
        if re.search(r'data:img/png;base64', text, re.I):
            offenders.append(path.name)
    assert not offenders, f"SVG icons embedding PNG base64: {offenders}"


def test_speedai_icon_stays_compact():
    """#208: the SpeedAI logo is a 17-color, mostly-transparent mark. Keep it
    webp-embedded (<40 KB) so the CDN/first paint does not ship 150 KB for it.
    """
    path = ROOT / "icons" / "speedai-com.svg"
    assert path.stat().st_size < 40_000, (
        f"speedai-com.svg regrew to {path.stat().st_size} bytes (expect webp-embedded)"
    )
    text = path.read_text(encoding="utf-8")
    assert "data:image/webp;base64" in text


def test_bundled_icons_are_not_letter_placeholder_tiles():
    """icon.horse answers 200 with a grey letter tile when it cannot resolve a
    domain; shipping those looks worse than the app's own placeholder."""
    pytest = __import__("pytest")
    Image = pytest.importorskip("PIL.Image")
    import io

    tiles = []
    for path in (ROOT / "icons").iterdir():
        if path.suffix.lower() not in {".png", ".ico", ".webp", ".jpg", ".jpeg"}:
            continue
        try:
            im = Image.open(io.BytesIO(path.read_bytes())).convert("RGB")
        except Exception:
            continue
        if im.size != (256, 256):
            continue
        cols = {c: n for n, c in im.getcolors(maxcolors=200000)}
        if all(r == g == b for (r, g, b) in cols) and cols.get((226, 226, 226), 0) >= 40000 and cols.get((120, 120, 120), 0) >= 800:
            tiles.append(path.name)
    assert not tiles, f"grey letter-tile placeholders must not be bundled: {sorted(tiles)}"


# compare 的四个维度要能被打分器读懂：core/pure.py::_metric_from_flag 只做精确
# 匹配，`是（独立托管模型 API）` 这种写法会退化成 None，被当成「数据不足」后
# 连硬约束都过不去（#127）。值域一旦漂移，决策器会静默漏掉真实候选。
FLAG_VALUES = {"是", "部分", "否", "未知", "不适用"}
PRICE_VALUES = {"免费", "免费+付费", "免费/开源", "付费", "按量付费", "未知", "不适用"}


def test_compare_flag_dimensions_use_canonical_values():
    data = validate_data.load_data()
    offenders = []
    for key in ITEM_KEYS:
        for item in data[key]:
            compare = item.get("compare") or {}
            for dim in ("openSource", "api", "chinese"):
                value = compare.get(dim)
                if value not in FLAG_VALUES:
                    offenders.append(f"{item.get('name')}: {dim}={value!r}")
    assert not offenders, "non-canonical compare flags: " + "; ".join(offenders)


def test_compare_price_uses_canonical_values():
    data = validate_data.load_data()
    offenders = [
        f"{item.get('name')}: price={(item.get('compare') or {}).get('price')!r}"
        for key in ITEM_KEYS
        for item in data[key]
        if (item.get("compare") or {}).get("price") not in PRICE_VALUES
    ]
    assert not offenders, "non-canonical price values: " + "; ".join(offenders)


def test_no_duplicate_urls_inside_a_section():
    """两条卡片指向同一个页面，用户会以为是两个工具（#126 的 Kimi / PromptBase）。

    跨栏目重复是允许的（同一个资源可能既属于工具又属于学习站），所以只查栏目内。
    """
    data = validate_data.load_data()
    dupes = []
    for key in ITEM_KEYS:
        seen: dict[str, str] = {}
        for item in data[key]:
            url = str(item.get("url", "")).strip().rstrip("/").lower()
            if not url:
                continue
            if url in seen:
                dupes.append(f"[{key}] {seen[url]} == {item.get('name')} ({url})")
            else:
                seen[url] = str(item.get("name"))
    assert not dupes, "duplicate URLs: " + "; ".join(dupes)


def test_static_build_covers_every_tab():
    """#128: STATIC_TABS is a whitelist, so a new tab could ship in the Streamlit
    app and never appear on the static site. Only genuinely server-dependent
    tabs may be excluded."""
    data = validate_data.load_data()
    # #240: 快报已在静态端落地（news.js 快照 + 前端渲染），静态站不再排除任何 tab。
    server_only: set[str] = set()
    missing = [
        tab
        for tab in data.get("tabs", [])
        if tab not in build_static_data.STATIC_TABS and tab not in server_only
    ]
    assert not missing, f"tabs missing from the static build: {missing}"
    assert server_only.isdisjoint(build_static_data.STATIC_TABS), (
        "server-only tabs must not be listed in STATIC_TABS"
    )
    assert any("快报" in tab for tab in build_static_data.STATIC_TABS), (
        "STATIC_TABS 必须包含快报，静态站要自己渲染它"
    )


def test_toolset_copy_lives_in_data_json():
    """两端共用一份文案，避免 Streamlit / 静态端各写一遍再漂移（#128）。"""
    data = validate_data.load_data()
    toolset = data.get("toolset") or {}
    for field in ("tab", "title", "subtitle", "description", "appUrl", "repoUrl", "logo", "points"):
        assert toolset.get(field), f"toolset.{field} is required"
    assert toolset["tab"] in data.get("tabs", []), "toolset.tab must be a real tab"
    assert toolset["appUrl"].startswith("https://") and toolset["repoUrl"].startswith("https://")
    assert (ROOT / toolset["logo"]).exists(), "toolset logo must be a bundled asset"


def test_precompressed_bundles_match_data_js():
    """data.js.gz / data.js.br 是部署时的直出产物，宿主机会优先发它们。
    只要有一个落后，线上就会继续吃旧数据（本轮 data.js.br 就曾落后一小时）。"""
    import gzip

    raw = build_static_data.DATA_JS.read_bytes()
    gz_path = ROOT / "data.js.gz"
    if gz_path.exists():
        assert gzip.decompress(gz_path.read_bytes()) == raw, (
            "data.js.gz is stale; run python3 scripts/build_static_data.py"
        )
    br_path = ROOT / "data.js.br"
    if br_path.exists():
        try:
            import brotli
        except ImportError:
            return  # 本机没装 brotli 时跳过，CI 装了会一起校验
        assert brotli.decompress(br_path.read_bytes()) == raw, (
            "data.js.br is stale; rerun the brotli step in scripts/build_static_data.py"
        )


def test_curated_sections_are_shared_across_both_builds():
    """#141: 热门工具 / 最新收录两个板块在 Streamlit 与静态端都要存在，
    且都先展示 6 个再就地展开；任何一端漏掉都会让页面看起来不一致。"""
    app_py = (ROOT / "app.py").read_text(encoding="utf-8")
    app_js = (ROOT / "app.js").read_text(encoding="utf-8")
    css = (ROOT / "styles.css").read_text(encoding="utf-8")

    # 共同语义
    for token in ("热门工具", "最新收录", "查看更多", "SECTION_PREVIEW_COUNT"):
        assert token in app_py, f"Streamlit 缺少板块 token: {token}"
        assert token in app_js, f"静态端缺少板块 token: {token}"
    assert "20" in app_js.split("SECTION_PREVIEW_COUNT =")[1][:8], "静态端首批应为 20 个"
    assert "SECTION_PREVIEW_COUNT = 20" in app_py, "Streamlit 首批应为 20 个"

    # 就地展开：静态端用 data-section-more 按钮；Streamlit 组件 iframe 被
    # sandbox 禁止 top-navigation，改用原生 st.button + session_state rerun。
    assert "data-section-more" in app_js
    assert 'key=f"section_btn_{key}"' in app_py
    assert "section_expanded_" in app_py and "expandedSections" in app_js
    assert ".section-more" in css

    # 热门池来自 热门 标签，最新池来自收录顺序（反向）
    assert '"热门" in (it.get("tags")' in app_py
    assert "indexOf('热门')" in app_js
    assert "reversed(items)" in app_py and ".reverse()" in app_js

    # 板块标题复用了 hot-pill 视觉
    assert "hot-pill" in app_js and "hot-pill" in app_py


def test_hot_rotation_and_skill_hotspots_are_shared_across_both_builds():
    """#188: 热门池按小时轮换 12 个；热点 Skill 搬进 AI工具 热门看板。"""
    app_py = (ROOT / "app.py").read_text(encoding="utf-8")
    app_js = (ROOT / "app.js").read_text(encoding="utf-8")
    css = (ROOT / "styles.css").read_text(encoding="utf-8")
    static = validate_data.load_static_data()

    for token in ("HOT_ROW_COUNT = 12", "hot_rotation_batch", "section-rotated",
                  "render_skill_hotspots(data)", "skillHotspots", '"Skill": RESOURCE_TAB'):
        assert token in app_py, f"Streamlit 缺少: {token}"
    for token in ("HOT_ROW_COUNT = 12", "hotRotationBatch", "section-rotated", "skillHotspotsHtml"):
        assert token in app_js, f"静态端缺少: {token}"
    for source in (app_py, app_js):
        assert "Skill 全量索引" not in source, "热门看板不应再保留 Skill 全量索引入口"
    assert "HOT_ROTATE_SECONDS = 3600" in app_py and "HOT_ROTATE_SECONDS = 3600" in app_js
    assert "skillhot-shell" in css and "skillhot-grid" in css, "静态端缺热点 Skill 样式"
    assert static.get("skillHotspots"), "静态数据缺热点 Skill 种子"
    # #248: 热点以 e2e-inc/e2e 的 Star 数为准入阈值——它本身在内，Star 比它高的仓库均可展示
    hotspot_items = [it for g in static["skillHotspots"] for it in g.get("items", [])]
    assert any(str(it.get("downloadUrl", "")) == "https://github.com/e2e-inc/e2e" for it in hotspot_items), \
        "热点仓库应包含 e2e-inc/e2e"
    threshold = 15.2  # e2e ≈15.2k Stars，作为准入基线
    for it in hotspot_items:
        raw = str(it.get("star", "")).replace("≈", "").replace("k", "").strip()
        value = float(raw) if raw else 0.0
        assert value >= threshold, f"{it.get('name')} 的 Star {it.get('star')} 低于 e2e 阈值"
    assert len(hotspot_items) >= 44, "Star 高于阈值的仓库应进入热点"
    assert len(static["skillHotspots"]) == 7, "热点分为 7 组：官方 / 社区 / 测试 / Agent / 编程 / 大模型 / 安全"
    cats = [g.get("category") for g in static["skillHotspots"]]
    assert cats == ["官方高星基础", "社区高热实践库", "测试与自动化高星",
                    "AI Agent 与应用", "AI 编程工具", "大模型与推理", "安全与渗透测试"]

    data = validate_data.load_data()
    pool = [it for it in data["aiTools"] if "热门" in (it.get("tags") or [])]
    assert len(pool) >= 12, "热门池至少要能铺满两行"

    import sys
    sys.path.insert(0, str(ROOT))
    from core.pure import hot_rotation_batch

    ts = 1_800_000_000.0
    a, label_a = hot_rotation_batch(pool, ts)
    b, label_b = hot_rotation_batch(pool, ts + 59 * 60)
    c, label_c = hot_rotation_batch(pool, ts + 61 * 60)
    assert len(a) == 12, "一批 12 个"
    assert label_a == label_b, "同一小时标签不变"
    assert label_c != label_a, "跨小时标签前进"
    assert [x["id"] for x in a] != [x["id"] for x in c], "跨小时换一批"
    assert len({x["id"] for x in a}) == 12, "一批里不重复"
    # 轮换只改展示窗口，不丢任何池内条目
    seen = set()
    for i in range(len(pool) + 1):
        batch, _ = hot_rotation_batch(pool, ts + i * 3600)
        seen.update(x["id"] for x in batch)
    assert seen == {x["id"] for x in pool}, "多批轮换应覆盖整个热门池"


def test_search_groups_are_shared_across_both_builds():
    """#156: hero 搜索区改成「5 个分组标签 + 组内搜索目标」，双端同源同构。"""
    data = validate_data.load_data()
    groups = data["searchGroups"]
    assert len(groups) == 5, "分组补到 5 个"
    assert [g["label"] for g in groups] == ["常用", "搜索", "社区", "AI", "开发"]
    by_id = {g["id"]: g for g in groups}

    # 「搜索」组覆盖主流搜索引擎；「社区」组是用户点名的 7 个
    search_labels = [t["label"] for t in by_id["search"]["targets"]]
    for name in ("站内", "Bing", "百度", "Google", "DuckDuckGo", "360", "搜狗", "神马"):
        assert name in search_labels, f"搜索组缺少 {name}"
    assert [t["label"] for t in by_id["community"]["targets"]] == [
        "GitHub", "CSDN", "掘金", "知乎", "微博", "博客园", "百家号"
    ]
    for g in groups:
        assert g["targets"]
        for t in g["targets"]:
            assert t["id"] and t["label"] and t.get("placeholder")
            assert t["url"] == "" or t["url"].startswith("https://"), "站外目标必须是 https URL 模板"
    assert by_id["common"]["targets"][0]["url"] == "", "站内目标不做站外跳转"

    payload = build_static_data.build_payload()
    assert payload["searchGroups"] == groups, "静态包必须带同一份分组配置"

    app_py = (ROOT / "app.py").read_text(encoding="utf-8")
    app_js = (ROOT / "app.js").read_text(encoding="utf-8")
    css = (ROOT / "styles.css").read_text(encoding="utf-8")
    for token in ("searchGroups", "_search_groups", "data-search-group", "engine-group",
                  "GROUP_KEY", "applySearchState", "applyPlaceholder"):
        assert token in app_py, f"Streamlit 缺少 {token}"
    for token in ("SEARCH_GROUPS", "data-search-group", "engine-group", "GROUP_KEY",
                  "currentGroup", "currentTarget", "loadSearchGroup"):
        assert token in app_js, f"静态端缺少 {token}"
    assert ".search-engines .engine-group:not(.active)" in css
    assert ".search-engines .engine-group" in app_py

    # 旧的平铺引擎 / 站内分类快捷入口已下线，配置只在 data.json
    assert "HERO_SCOPES" not in app_py + app_js
    assert "SEARCH_ENGINES" not in app_py + app_js
    assert "data-scope" not in app_js
    assert "https://www.bing.com/search?q=" not in app_py + app_js, "URL 模板只应写在 data.json"

    # 双端站外回车仍新开标签，站内不拦截
    assert "win.open" in app_py and "encodeURIComponent" in app_py
    assert "window.open" in app_js and "encodeURIComponent" in app_js
    assert "keydown" in app_js and "keydown" in app_py


def test_hero_scope_links_stay_in_the_same_tab():
    """#143/#156: hero 分组标签必须同标签页切换、不开新页签。

    #156 起这行是 <button>，点击只由桥接脚本切下方目标组的显隐；
    既没有 <a href> 也没有 window.open，天然不会多开页签。其余
    站内链接（子分类胶囊、查看更多、CTA）仍靠 keepScopeLinksInline 摘 target。
    """
    app_py = (ROOT / "app.py").read_text(encoding="utf-8")
    bridge = app_py.split("_UI_BRIDGE_JS")[1]

    # scope 链接本体不能带新标签属性
    scope_link_zone = app_py.split("scope_links = ")[1][:600]
    assert 'target="_blank"' not in scope_link_zone, "scope 链接不能开新页签"
    assert 'target=\\"_blank\\"' not in scope_link_zone
    assert '<button type="button" class="scope-btn' in scope_link_zone, "分组标签应是 button，无 href"
    assert 'data-search-group' in scope_link_zone

    # 桥接脚本里也不能对 scope 做 preventDefault + window.open
    bridge_click = bridge.split("addEventListener('click'")[1][:4000]
    assert "closest('.hero-scope .scope-btn')" not in bridge, "桥接脚本不应拦截 scope 点击"
    assert "win.open(href" not in bridge_click

    # Streamlit 会自动补 target="_blank"，必须由桥接脚本在渲染后摘掉，
    # 否则点一次分类就多一个页签。
    assert "keepScopeLinksInline" in bridge, "缺少摘除 target 的兜底"
    assert 'removeAttribute(' in bridge and "keepScopeLinksInline();" in bridge

    # 外部搜索引擎回车仍应新开标签（离开本站是预期行为）
    assert "win.open(" in bridge and "encodeURIComponent" in bridge


def test_mobile_sidebar_is_a_reachable_drawer():
    """#144: 窄屏 Streamlit 会把侧栏整块挪出屏幕，必须给一个能打开的抽屉。

    静态版窄屏有 chips 兜底，Streamlit 端没有，所以汉堡按钮在 <=991px 时
    要切 sidebar-drawer-open（而不是 80px 收起态），并有遮罩可点掉。

    #159: 断点必须兜到 991px。原来只到 767px，而桌面样式从 992px 才开始，
    导致 768~991px 之间侧栏既不是抽屉也不是桌面样式，裸奔成一块空白占位。
    """
    app_py = (ROOT / "app.py").read_text(encoding="utf-8")

    # CSS：抽屉定位 + 打开态 + 遮罩基础态在媒体查询外（桌面端必须 display:none）
    assert "@media (max-width: 991px)" in app_py
    assert "@media (min-width: 992px)" in app_py  # 与抽屉断点无缝衔接，无空档
    assert "html.sidebar-drawer-open [data-testid=\"stSidebar\"]" in app_py
    assert ".aitool-sidebar-backdrop { display: none; }" in app_py
    assert "html.sidebar-drawer-open .aitool-sidebar-backdrop" in app_py

    # JS：窄屏判断、抽屉开合、遮罩、选完分类自动收起
    bridge = app_py.split("_UI_BRIDGE_JS")[1]
    for token in (
        "function isNarrow()",
        "matchMedia('(max-width: 991px)')",
        "sidebar-drawer-open",
        "ensureBackdrop",
        "aitool-sidebar-backdrop",
    ):
        assert token in bridge, f"桥接脚本缺少 {token}"
    # 点分类后要收起抽屉
    radio_zone = bridge.split("stRadioOption\"]');")[1][:400]
    assert "remove('sidebar-drawer-open')" in radio_zone


def test_sidebar_header_is_removed_in_favour_of_the_toggle():
    """#183: 侧栏顶部 Streamlit 自带的「« 收起」区（60px 高 + 16px 间距）是重复入口，
    顶栏汉堡已经能收起/展开（窄屏还是抽屉入口），整块不再渲染，分类列表上移 76px。

    同时锁住两个兜底：CSS 只在 JS 确认汉堡挂上（html.has-sidebar-toggle）后才隐藏；
    窄屏抽屉打开时汉堡必须压在抽屉上（z-index），否则抽屉一开就没有关闭入口。
    """
    app_py = (ROOT / "app.py").read_text(encoding="utf-8")

    assert 'html.has-sidebar-toggle [data-testid="stSidebarHeader"]' in app_py
    assert "classList.add('has-sidebar-toggle')" in app_py, "桥接脚本要自己加这个类"
    # 原生 » 展开按钮仍要留（宽屏极端情况回退），只收掉重复的汉堡/» 之一
    assert "native-sidebar-collapsed .sidebar-toggle" in app_py

    drawer_toggle = app_py.split("html.sidebar-drawer-open .sidebar-toggle", 1)[1][:220]
    assert "z-index: 1000004" in drawer_toggle, "抽屉里汉堡要压在侧栏之上"
    assert "left: 216px" in drawer_toggle, "抽屉左上角是品牌 logo，按钮挪到右上"

    narrow = app_py.split("@media (max-width: 991px)", 1)[1]
    assert 'html.has-sidebar-toggle header[data-testid="stHeader"] [data-testid="stExpandSidebarButton"]' in narrow, \
        "窄屏原生 » 与汉堡重复，要收起一个"


def test_compare_panels_split_tools_and_learning_resources():
    """#151/#170: 工具与学习资源仍然各用一套维度，但两个面板改为选项切换，
    一次只渲染一种；选项用 st.pills，条目也从下拉改成可点 chip。"""
    app_py = (ROOT / "app.py").read_text(encoding="utf-8")

    assert "def _render_compare_panel(tab: str, filtered_items: list[dict], kind: str = \"tool\")" in app_py
    assert "def _render_compare_hub(tab: str, panels: list[tuple[str, str, list[dict]]])" in app_py
    assert 'if kind == "learning"' in app_py
    # 两个对比对象分别用工具分类 / 学习分类过滤，再交给选项切换器
    assert 'data.get("testCategories")' in app_py
    assert 'data.get("learningSitesCategories")' in app_py
    assert '("tool", "测试工具对比", tool_items)' in app_py
    assert '("learning", "学习资源对比", site_items)' in app_py
    # #177: 对比选择器改成一行多选（原来把全部候选铺成 pills，首屏被吃掉）
    assert '"＋ 添加对比项（最多 3 个）"' in app_py
    assert "st.multiselect(max_selections=3" in app_py
    # 学习维度：类型 / 免费程度 / 中文支持 / 内容形式，不再问 API 与开源
    assert 'metrics = ("类型", "免费程度", "中文支持", "内容形式", "官网")' in app_py
    assert 'metrics = ("价格", "开源", "API", "中文支持", "适用场景", "官网")' in app_py



def test_about_us_replaces_announcement_in_both_builds():
    """「公告」栏目改名「关于我们」，文案换成分章节的介绍，双端同源同构。"""
    data = validate_data.load_data()
    assert "关于我们" in data["tabs"]
    assert "公告" not in data["tabs"], "旧栏目名必须下线"

    sections = data["announcement"]["sections"]
    # #247: 新增「关注作者」推广页（CSDN 博客 + 微信公众号二维码）。
    assert [sec["id"] for sec in sections] == ["aboutSite", "explore", "submit", "contact", "follow"]
    assert [sec["label"] for sec in sections] == ["关于本站", "探索本站", "收录与反馈", "联系我们", "关注作者"]
    for sec in sections:
        assert sec["title"] and sec["intro"] and sec["footer"]
        assert sec["bullets"] or sec.get("promos"), f"{sec['id']} 既没有条目也没有推广卡片"
        for bullet in sec["bullets"]:
            assert isinstance(bullet, dict) and bullet.get("label") and bullet.get("text"), \
                "介绍条目统一用「小标题 + 说明」结构"

    follow = sections[-1]
    assert [p["image"] for p in follow["promos"]] == ["assets/promo-csdn.png", "assets/promo-wechat.jpg"]
    for promo in follow["promos"]:
        assert promo["title"] and promo["desc"] and promo["alt"] and promo["hint"]
        assert (ROOT / promo["image"]).is_file(), f"推广二维码图片缺失：{promo['image']}"
    # #248: CSDN 卡片直链 + 作者主页链接行（CSDN 博客 / GitHub 主页）
    assert follow["promos"][0]["href"] == "https://thundergod-lyx.blog.csdn.net/"
    links = {l["label"]: l["href"] for l in follow["links"]}
    assert links["CSDN 博客主页"] == "https://thundergod-lyx.blog.csdn.net/"
    assert links["GitHub 主页"] == "https://github.com/LUCAS-LYX025/"

    # 参考 about-us 的章节骨架，但内容贴合本项目：开源、收录规则、Issue、双端同源
    blob = json.dumps(sections, ensure_ascii=False)
    for token in ("开源", "收录不收费", "GitHub", "data.json", "方案中心", "CSDN", "公众号", "Skill"):
        assert token in blob, f"介绍文案缺少关键信息：{token}"
    assert "近千个条目" not in blob, "收录规模文案应贴近当前实际，不再写「近千」"

    payload = build_static_data.build_payload()
    assert "关于我们" in payload["tabs"] and "公告" not in payload["tabs"]
    assert payload["announcement"] == data["announcement"], "静态包必须带同一份介绍文案"

    app_py = (ROOT / "app.py").read_text(encoding="utf-8")
    app_js = (ROOT / "app.js").read_text(encoding="utf-8")
    css = (ROOT / "styles.css").read_text(encoding="utf-8")
    for token in ("关于我们", "内容导航", "ann-shell", "ann-label", "ABOUT US", "暂无关于我们内容"):
        assert token in app_py, f"Streamlit 缺少 {token}"
        assert token in app_js, f"静态端缺少 {token}"
    # #247: 推广二维码卡片双端同构
    for token in ("ann-promos", "ann-promo-qr", "promos_html", '"关注作者": "users"'):
        assert token in app_py, f"Streamlit 缺少 {token}"
    for token in ("ann-promos", "ann-promo-qr", "follow: 'users'"):
        assert token in app_js, f"静态端缺少 {token}"
    for token in ("ann-shell", "ann-kicker", "ann-label", "ann-footer", "ann-promos", "ann-promo"):
        assert token in css, f"静态样式缺少 {token}"
    assert "站内公告" not in app_py + app_js, "旧栏目副标题必须下线"
    assert "公告菜单" not in app_py + app_js, "侧栏标题必须同步改名"


def test_sidebar_subtree_and_search_affordances_are_dual_end():
    """#157/#158: 侧栏分类「左图标 + 右 caret 就地展开子分类」，搜索框右端
    圆形放大镜、选中目标上方小三角、分组下方短横条——双端同源、交互一致。"""
    app_py = (ROOT / "app.py").read_text(encoding="utf-8")
    app_js = (ROOT / "app.js").read_text(encoding="utf-8")
    css = (ROOT / "styles.css").read_text(encoding="utf-8")

    # 静态端：caret / 子树 DOM + 展开状态持久化 + 就地切换
    for token in (
        "side-caret", "side-subtree", "data-side-toggle", "data-subtree",
        "SUBTREE_KEY", "loadSubtreeOpen", "saveSubtreeOpen", "subtreeOpen",
        "data-search-submit", "search-submit",
    ):
        assert token in app_js, f"静态端缺少 {token}"
    assert "side-row" in app_js, "caret 与分类按钮必须包在同一行容器"
    for token in (".side-caret", ".side-subtree", ".search-submit",
                  ".engine-btn.active::before", ".scope-btn.active::after"):
        assert token in css, f"静态样式缺少 {token}"

    # Streamlit 端：桥接脚本注入展开树 + 放大镜，数据从 categorySubs 注入
    bridge = app_py.split("_UI_BRIDGE_JS")[1]
    for token in (
        "__CATEGORY_SUBS__", "SUBTREE_KEY", "ensureSidebarTrees",
        "ensureSearchSubmit", "data-side-toggle", "data-search-submit",
        "side-subtree", "side-caret", "subUrl", "loadSubtree", "saveSubtree",
        # #193: 站内点放大镜要模拟 Enter 提交 st.text_input，再滚到结果区
        "new win.KeyboardEvent('keydown'", "SCROLL_KEY, '1'",
    ):
        assert token in bridge, f"桥接脚本缺少 {token}"
    assert "render_ui_bridge()" in app_py, "无参签名与 deep link 守卫"
    assert "categorySubs" in app_py, "子分类数据来自 data.json"
    for token in (".st-search-submit", ".engine-btn.active::before",
                  ".scope-btn.active::after", ".side-subtree", ".side-caret"):
        assert token in app_py, f"Streamlit 样式缺少 {token}"
    # #163: 子项就地筛选——静态端只重建当前板块，Streamlit 端预渲染全量卡片 + 前端显隐
    for token in ("function refreshSection(", "data-subtree=", "data-chip-cat"):
        assert token in app_js, f"静态端子项局部刷新缺少 {token}"
    for token in (
        "function applySubFilter(", "function syncSubUrl(", "LOCAL_SUB_NAV",
        "data-section-more-local", "data-sub-current",
    ):
        assert token in bridge, f"桥接脚本缺 #163 局部筛选令牌 {token}"
    assert "_sub_labels_for" in app_py and "data-subs=" in app_py, "Streamlit 卡片需带子分类标记"
    assert "st.sidebar.radio(\n                \"子分类\"" not in app_py
    # #226: 用户改回要求「侧栏点击自动定位」——子项就地筛选后要滚到目标板块。
    subitem_block = app_js.split("const subItem = event.target.closest('[data-sub-cat]');", 1)[1].split("return;", 1)[0]
    assert "scrollToCategory(cat);" in subitem_block, \
        "静态版侧栏子项点击应 scrollIntoView 定位到目标板块"
    assert ".tool-section--cat {" in css and "scroll-margin-top: 84px;" in css, \
        "静态版板块需有避开吸顶栏的 scroll-margin-top"
    side_sub_block = bridge.split("var sideSub = target.closest('.side-sub');", 1)[1].split("return;", 1)[0]
    assert "scrollIntoView(" in side_sub_block, \
        "Streamlit 桥接侧栏子项点击应 scrollIntoView 定位到目标板块"


def test_documented_entry_total_matches_data():
    """#140: README/badge/表格合计必须与 data.json 真实条数一致（防止补条目后口径漂移）。"""
    import re

    payload = json.loads((ROOT / "data.json").read_text(encoding="utf-8"))
    keys = ("aiTools", "aiResources", "techResources", "testTools", "learningSites",
            "devResources", "archResources", "opsResources", "embeddedResources",
            "securityResources", "dataAiResources", "mobileNetworkResources")
    real = sum(len(payload.get(k) or []) for k in keys)

    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    # 标题、badge、合计行三处口径
    heading = re.search(r"##\s*(\d+)\s*个 AI", readme)
    assert heading, "README 标题应写条目总数"
    assert int(heading.group(1)) == real, "README 标题条目数与实际不符"

    badge = re.search(r"entries-(\d+)-", readme)
    assert badge, "README 应有 entries badge"
    assert int(badge.group(1)) == real, "README badge 条目数与实际不符"

    total_row = re.search(r"\|\s*\*\*合计\*\*\s*\|\s*\*\*(\d+)\*\*", readme)
    assert total_row, "README 收录表应有合计行"
    assert int(total_row.group(1)) == real, "README 表格合计与实际不符"

    # 表格各分项之和也必须等于真实条数。#195 起顶栏合并成两个工具栏目：
    # AI 资源库 吃掉 AI 工具 + 提示词/模型/MCP/Skill，技术资源库 吃掉软件测试
    # 工具、学习网站与开发/数据资源，所以收录表只剩这两行。
    section_nums = []
    for key in ("AI 资源库", "技术资源库"):
        row = re.search(r"\|\s*" + re.escape(key) + r"\s*\|\s*(\d+)\s*\|", readme)
        assert row, f"README 收录表缺少 {key} 行"
        section_nums.append(int(row.group(1)))
    assert sum(section_nums) == real, "README 收录表分项之和与实际不符"
    assert not re.search(r"\|\s*Prompt\s*\|\s*\d+\s*\|", readme), "Prompt 不再是独立栏目行"

    # #247: hero 底部的「共收录 N 个资源 · 每周自动巡检链接」整行已下线，双端都不应再出现。
    app_js = (ROOT / "app.js").read_text(encoding="utf-8")
    app_py = (ROOT / "app.py").read_text(encoding="utf-8")
    assert "hero-total" not in app_js, "app.js hero 统计文案已下线"
    assert "hero-total" not in app_py, "app.py hero 统计文案已下线"
    assert "每周自动巡检链接" not in app_js + app_py


def test_documented_icon_count_matches_data():
    """#146: README 图标数（badge/正文/目录树）必须与 icons/ 实际图片文件数一致。"""
    import re

    # 口径与 img badge / 目录树一致：png + svg + ico（webp 是展示用徽标，不计入）
    icon_exts = (".png", ".svg", ".ico")
    actual = sum(
        1 for p in (ROOT / "icons").iterdir()
        if p.is_file() and p.name.lower().endswith(icon_exts)
    )
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    badge = re.search(r"local%20icons-(\d+)-blue", readme)
    assert badge, "README 应有 local icons badge"
    assert int(badge.group(1)) == actual, "README badge 图标数与实际不符"
    body = re.search(r"现有 (\d+) 个图标文件", readme)
    assert body and int(body.group(1)) == actual, "README 正文图标数与实际不符"
    tree = re.search(r"├── icons/\s+# (\d+) 个本地图标", readme)
    assert tree and int(tree.group(1)) == actual, "README 目录树图标数与实际不符"


def test_documented_app_py_lines_match():
    """#146: README 记录的 app.py 行数应与实际一致（防止重构后文档漂移）。"""
    import re

    actual = len((ROOT / "app.py").read_text(encoding="utf-8").splitlines())
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    m = re.search(r"`app\.py`（(\d+) 行）", readme)
    assert m, "README 应记录 app.py 行数"
    assert int(m.group(1)) == actual, f"README app.py 行数 {m.group(1)} 与实际 {actual} 不符"


def test_screenshot_manifest_matches_current_contract():
    """#145: 素材 manifest 记录的 DOM 契约（tabs + 总数）必须与当前 data.json 一致。"""
    import json as _json

    manifest_path = ROOT / "docs" / "screenshots" / ".manifest.json"
    assert manifest_path.is_file(), "缺少 docs/screenshots/.manifest.json（素材契约记录）"
    manifest = _json.loads(manifest_path.read_text(encoding="utf-8"))
    payload = _json.loads((ROOT / "data.json").read_text(encoding="utf-8"))
    keys = ("aiTools", "aiResources", "techResources", "testTools", "learningSites",
            "devResources", "archResources", "opsResources", "embeddedResources",
            "securityResources", "dataAiResources", "mobileNetworkResources")
    assert manifest.get("tabs") == payload.get("tabs"), "素材录制时的栏目契约已变化，需重录"
    assert manifest.get("total") == sum(len(payload.get(k) or []) for k in keys), "素材录制时的条目总数已变化，需重录"


def test_native_sidebar_collapse_keeps_reopen_control():
    """#171: 原生「« 收起」后，header 里的 » 展开按钮不能被整体隐藏。

    旧实现直接 `header { display:none }`，收起侧栏后用户没有任何入口再打开，
    只剩一条空白窄条。这里锁住三件事：header 不再 display:none、展开按钮
    在收起态浮出、桥接跟随 data-collapsed 打类。
    """
    import re

    app_py = (ROOT / "app.py").read_text(encoding="utf-8")
    header_rule = re.search(r'header\[data-testid="stHeader"\]\s*\{([^}]*)\}', app_py)
    assert header_rule, "缺少 header 规则"
    body = header_rule.group(1)
    assert "display: block !important" in body
    assert "display: none" not in body, "header 不能整体隐藏，否则 » 展开按钮也没了"
    assert 'header[data-testid="stHeader"] > *' in app_py
    assert 'html.native-sidebar-collapsed header[data-testid="stHeader"] [data-testid="stExpandSidebarButton"]' in app_py
    assert "function syncNativeSidebar()" in app_py
    assert "attributeFilter: ['data-collapsed']" in app_py
    assert "native-sidebar-collapsed .sidebar-toggle" in app_py


def test_zero_intrusion_float_and_scope_links():
    """#175: 零侵入悬浮操作——不许挂 body、不许订阅 childList 观察器、
    不碰 React 子树。#179: 侧栏「资源类型」区块已下线，不得回归。"""
    app_py = (ROOT / "app.py").read_text(encoding="utf-8")

    # #179: 侧栏「资源类型」快捷入口已按用户要求去掉，不留残壳
    assert "side-scope-block" not in app_py
    assert "AI_HUB_SCOPES" not in app_py

    # 悬浮按钮必须挂在 documentElement（React 根树之外）
    assert "doc.documentElement.appendChild(wrap)" in app_py
    # 不能把按钮挂 body（body 由 React 托管，rerun 重建时与桥接赛跑）
    assert "doc.body.appendChild(wrap)" not in app_py
    # 悬浮按钮不订阅 MutationObserver（#172 的 removeChild 根因）：
    # 验证 ensureFloatActions 内部没有任何 observer.observe 调用。
    _fn = app_py.split("function ensureFloatActions()", 1)[1].split("\n  function", 1)[0]
    assert "observe(" not in _fn
    # body 级 childList 观察器：桥接存量函数（ensureToggle 等）在 #176 里逐步
    # 零侵入化；本期只要求悬浮按钮逻辑绝不注册它（上一条已保证）。
    assert "function ensureFloatActions()" in app_py
    assert "data-aitool-float" in app_py and "data-aitool-top" in app_py
    assert "applyFloatTheme(_saved" in app_py
    # #176: 无显式选择时跟随系统深色（补齐 Streamlit 端与静态端行为差异）
    assert "applyFloatTheme(_saved || (win.matchMedia" in app_py
    # 深色令牌按 testid 覆盖
    assert 'html[data-theme="dark"] .mini-card' in app_py
    # 静态端同构（v1.4.0 沿用，未回退）
    app_js = (ROOT / "app.js").read_text(encoding="utf-8")
    styles = (ROOT / "styles.css").read_text(encoding="utf-8")
    index = (ROOT / "index.html").read_text(encoding="utf-8")
    assert "function ensureFloatingActions()" in app_js
    assert "data-theme-toggle" in app_js and "data-back-top" in app_js
    assert "html[data-theme=\"dark\"]" in styles
    assert ".float-actions" in styles
    assert "aitool-theme" in index


def test_announcement_page_and_nav_are_dark_mode_ready():
    """关于我们页此前整套用硬编码浅色（白底渐变卡片/白色条目/浅蓝徽标/暖米
    页脚），深色下浅字压浅底既不协调也难读；侧栏「内容导航」radio 走 Streamlit
    默认白底同样露白。本测试锁定双端都已按深色体系接管这些背景与边框。"""
    app_py = (ROOT / "app.py").read_text(encoding="utf-8")
    styles = (ROOT / "styles.css").read_text(encoding="utf-8")

    # Streamlit：ann-shell 这套结构的深色覆盖必须齐全，不能只有旧版 ann-card。
    for sel in (
        'html[data-theme="dark"] .ann-shell',
        'html[data-theme="dark"] .ann-kicker',
        'html[data-theme="dark"] .ann-intro',
        'html[data-theme="dark"] .ann-list li',
        'html[data-theme="dark"] .ann-no',
        'html[data-theme="dark"] .ann-footer',
    ):
        assert sel in app_py, f"Streamlit 深色缺少 {sel} 覆盖"
    # 侧栏「内容导航」radio 的未选中/选中/hover 背景都要接管，且用 !important
    # 压过 Streamlit 原生白底。
    assert '[aria-label="内容导航"] [data-testid="stRadioOption"]' in app_py
    assert '[aria-label="内容导航"] [data-testid="stRadioOption"][data-selected="true"]' in app_py

    # 方案中心侧栏「视图」radio、搜索框、Prompt 代码块、下载按钮、折叠面板
    # 都是 Streamlit 原生组件，深色下白底+深字会白板一片、文字看不清。
    assert '[aria-label="视图"] [data-testid="stRadioOption"]' in app_py
    for sel in (
        'html[data-theme="dark"] [data-testid="stTextInputRootElement"]',
        'html[data-theme="dark"] [data-testid="stTextInput"] input::placeholder',
        'html[data-theme="dark"] [data-testid="stCode"] pre',
        'html[data-theme="dark"] [data-testid="stBaseButton-secondary"]',
    ):
        assert sel in app_py, f"Streamlit 深色缺少 {sel} 覆盖"

    # 前线快报主内容：daily-hero / countdown / hot-card / 实时头条跑马灯此前
    # 只有浅色定义，深色下整片白底 + 深字。锁定这些组件都有深色覆盖。
    for sel in (
        'html[data-theme="dark"] .daily-hero',
        'html[data-theme="dark"] .daily-banner-paper',
        'html[data-theme="dark"] .countdown-card',
        'html[data-theme="dark"] .hot-card',
        'html[data-theme="dark"] .breaking-wrap',
        'html[data-theme="dark"] .breaking-label',
        'html[data-theme="dark"] .breaking-item',
        'html[data-theme="dark"] [data-testid="stSlider"] input[type="range"]',
        'html[data-theme="dark"] [data-testid="stSelectbox"] input::placeholder',
        'html[data-theme="dark"] [data-testid="stMultiSelect"] input::placeholder',
        'html[data-theme="dark"] [data-testid="stAlert"] .stAlertContainer',
        'html[data-theme="dark"] [data-testid="stFileUploader"] section',
        'html[data-theme="dark"] [data-testid="stFileUploaderDropzoneInstructions"]',
    ):
        assert sel in app_py, f"Streamlit 快报深色缺少 {sel} 覆盖"

    # 高级设置折叠区里的四个滑块必须有中文标签：全局 stWidgetLabel 隐藏规则
    # 之后要有针对 expander 的恢复例外，否则只剩裸数字看不懂。
    assert '[data-testid="stSidebar"] [data-testid="stExpander"] [data-testid="stWidgetLabel"]' in app_py
    assert 'html[data-theme="dark"] [data-testid="stExpander"] details' in app_py

    # Skill 热点卡里「命令：git clone xxx」的 <code> 带 emotion color-scheme:light，
    # 深色下会退回白底深字；必须有深底浅字覆盖，且显式 color-scheme:dark。
    assert 'html[data-theme="dark"] .skillhot-row code' in app_py
    assert 'color-scheme: dark !important' in app_py

    # 静态端：ann-footer 用 --color-neutral-100（浅米色），深色令牌不覆盖会露白，
    # 必须有专门覆盖；其余 ann-* 元素走语义令牌自动跟随。
    assert 'html[data-theme="dark"] .ann-footer' in styles

    # #206 徽标：深色下浅色实底会变成一排白胶囊。选择器必须带 .mini-badges /
    # .card-badges 父级，否则被 [stMarkdownContainer] span 的 !important 灰字盖掉。
    for sel in (
        'html[data-theme="dark"] .mini-badges .pl-free',
        'html[data-theme="dark"] .card-badges .pl-free',
        'html[data-theme="dark"] .mini-badges .pl-mix',
        'html[data-theme="dark"] .card-badges .pl-mix',
        'html[data-theme="dark"] .mini-badges .pl-na',
        'html[data-theme="dark"] .card-badges .pl-na',
    ):
        assert sel in app_py, f"Streamlit 深色徽标缺少 {sel} 覆盖"
        assert sel in styles, f"静态端深色徽标缺少 {sel} 覆盖"
    assert 'rgba(255,255,255,.05)' in app_py, "兜底标签须为弱半透明底，不能是浅灰实底"

    # 徽标文案双端同构：归一化的短标签 + 未收录不产徽标。
    pure = (ROOT / 'core' / 'pure.py').read_text(encoding='utf-8')
    js = (ROOT / 'app.js').read_text(encoding='utf-8')
    for text in ('免费增值', '免费/开源', '免费+付费'):
        assert text in pure and text in js, f"双端缺少价格归一化映射 {text}"
    assert '价格未收录' not in pure and '价格未收录' not in js, "未收录不应再生成兜底标签"
    assert '价格未收录' not in app_py, "Streamlit 端不应再渲染兜底标签"


def test_mini_badges_do_not_break_card_grid():
    """#206 布局：徽标脱离文档流固定在卡片底部，带/不带标签的卡片必须等高、
    名称与描述位置一致；否则紧凑网格里少数带标签卡片会撑高整行显得不合群。"""
    app_py = (ROOT / "app.py").read_text(encoding="utf-8")
    styles = (ROOT / "styles.css").read_text(encoding="utf-8")
    for css in (app_py, styles):
        assert "min-height: 78px" in css, "迷你卡统一高度，网格行高不被徽标撑开"
        assert "align-items: flex-start" in css, "内容顶端对齐，底部专门留给徽标"
    assert ".mini-badges{position:absolute;left:45px;bottom:5px" in app_py
    assert "position: absolute; left: 45px; bottom: 5px" in styles
    assert ".card-badges,.mini-badges{" not in app_py, "大卡片与迷你卡的徽标布局已分开"
