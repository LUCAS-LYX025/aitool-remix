"""Data-contract tests: no Streamlit required, so they run in any CI job."""

from __future__ import annotations

import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import build_static_data  # noqa: E402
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
            or "github.com" in url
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
    for item in payload["prompts"]:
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
    assert "https://clawhub.ai" in urls, "ClawHub rotated URL not updated"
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


def test_openclaw_compare_subject_parametrized():
    """#40: compare panel must say 'OpenClaw 资源', not the generic '工具'."""
    src = (ROOT / "app.py").read_text(encoding="utf-8")
    assert '"OpenClaw": "OpenClaw 资源"' in src, "OpenClaw subject mapping missing in app.py"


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
    urls = [m.get("url", "").lower() for m in
            data["aiTools"] + data["testTools"] + data["skills"] + data["prompts"]]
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
    by_name = {m.get("name", ""): m for m in data["aiTools"]}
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
    assert "litera.com" in k["url"], f"Kira URL should be Litera: {k['url']}"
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


def test_docs_describe_static_capabilities_correctly():
    """#102: README/DESIGN must not understate the static build."""
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    design = (ROOT / "DESIGN.md").read_text(encoding="utf-8")
    assert "静态版只保证「浏览 + 筛选 + 搜索」" not in readme
    assert "场景配方" in design and "选型决策器" in design


# Entries whose site publishes no reachable icon (blocked / dead domains) get a
# hand-drawn SVG mark in icons/ instead, so this list must stay empty: every card
# ships a bundled icon and nothing falls back to the letter placeholder.
ICON_GAPS: set[str] = set()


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
    server_only = {"🚀 前线快报"}  # 需要实时抓取新闻，静态端没有服务端
    missing = [
        tab
        for tab in data.get("tabs", [])
        if tab not in build_static_data.STATIC_TABS and tab not in server_only
    ]
    assert not missing, f"tabs missing from the static build: {missing}"
    assert server_only.isdisjoint(build_static_data.STATIC_TABS), (
        "server-only tabs must not be listed in STATIC_TABS"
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
