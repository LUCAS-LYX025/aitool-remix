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
    """#39/#42: Clawdbot/Moltbot must be findable via search text."""
    data = validate_data.load_data()
    blob = " ".join(
        (m.get("name", "") + " " + m.get("description", "") + " " + " ".join(m.get("tags", [])))
        for m in data["openClaw"]
    )
    assert "Clawdbot" in blob, "old name Clawdbot not indexed anywhere"
    assert "Moltbot" in blob, "old name Moltbot not indexed anywhere"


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
