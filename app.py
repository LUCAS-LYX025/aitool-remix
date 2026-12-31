from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from html import escape, unescape
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import quote, urlencode, urljoin, urlparse, urlsplit
from urllib.request import Request, urlopen

import streamlit as st
from streamlit.components.v1 import html as st_component_html

# Architecture #A-1: pure helpers live in core/pure.py. Re-exported here to
# keep app.py's public surface and all existing callers unchanged.
from core.pure import (
    _alternative_blob,
    _compare_scenarios,
    _md_cell,
    _countdown_text,
    _emotion_tag,
    _event_blob,
    _first_query_value,
    _format_compact_count,
    _format_news_time,
    _is_safe_http_url,
    _jaccard,
    _metric_from_flag,
    _parse_countdown_time,
    _parse_github_repo,
    _parse_news_time,
    _relative_news_time,
    _safe_href,
    _skill_star_score,
    _strip_html,
    _tier_rank,
    _truncate,
    _verdict,
    alternative_categories,
    comparison_markdown,
    contains_term,
    daily_picks,
    decision_replay_table,
    dedupe_news_items,
    filter_alternatives,
    get_domain,
    get_hostname,
    filter_recipes,
    hot_rotation_batch,
    normalize_news_url,
    normalized_alternatives,
    normalized_learning_paths,
    news_category,
    news_page_window,
    news_quota_select,
    price_license_badges,
    qa_news_hub_items,
    recipe_progress,
    recipe_roles,
    reverse_alternatives,
    section_payload,
    snapshot_date_text,
    text_blob,
)

BASE_DIR = Path(__file__).resolve().parent
DATA_PATH = BASE_DIR / "data.json"
ICON_DIR = BASE_DIR / "icons"
# Streamlit serves files under static/ at /app/static/ (#perf-cloud).
# Browser-cacheable URLs replace base64 data URIs in every rerun's HTML.
STATIC_DIR = BASE_DIR / "static"
STATIC_BASE = "/app/static/"
# #164: Streamlit Community Cloud occasionally fails to serve /app/static/
# (config not reloaded / static dir not shipped). Mirror the same files on
# jsDelivr so a failed static URL can degrade to a cached CDN copy at runtime,
# with zero extra bytes in each rerun's HTML.
#
# #207: Pin the CDN mirror to an immutable git tag instead of the moving
# ``@main`` branch. jsDelivr caches branches with s-maxage=43200 (12h) but
# tags with ``max-age=31536000, immutable`` (1 year), so every image/CSS/font
# served from the CDN stops re-validating and re-fetching after deploys.
# IMPORTANT: CDN_VERSION must point to a tag whose ``static/`` tree matches
# this checkout, otherwise newly added icons would 404 on the CDN. The
# ``check_cdn_version.py`` build gate enforces this on every PR/CI run.
CDN_VERSION = "v2.0.16"
CDN_REPO = "LUCAS-LYX025/aitool-remix"
CDN_BASE = f"https://cdn.jsdelivr.net/gh/{CDN_REPO}@{CDN_VERSION}/static/"
ICON_NAME_MAP_PATH = ICON_DIR / "name_overrides.json"
TEST_TOOLSET_TAB = "技术资源库"
TEST_TOOLSET_URL = "https://lucas-testtool-online.streamlit.app/"
# #OSS: 开源项目探索——独立于工具库的内容型 tab，按 CSDN 分类组织，
# 图文卡片展示，按 GitHub 仓库创建时间排序（非 CSDN 发文时间）。
OSS_TAB = "开源项目探索"
AI_NEWS_TAB = "🚀 前线快报"
# #169: 站点门面是 AI资源库，不是 tab 列表里排第一的实时快报；快报仍然保留，
# 但首次进入（无 ?tab= 深链、无历史 session）必须落在 AI资源库。
DEFAULT_TAB = "AI资源库"
# #195: 顶栏合并成「AI资源库 / 技术资源库」两栏后，AI资源库 既是门面也是
# MCP / Prompt / OpenClaw / Skill 的容器；两者指向同一个 tab。
RESOURCE_TAB = DEFAULT_TAB
# #195: 顶栏两个工具栏目合并重命名后，老深链也要能落地：
# ?tab=AI工具 → AI资源库（整个栏目），?tab=软件测试 → 技术资源库；
# MCP / Prompt / OpenClaw / Skill 仍是「AI资源库 + 同名分类」。
LEGACY_TAB_ALIASES = {
    "MCP": RESOURCE_TAB, "Prompt": RESOURCE_TAB, "OpenClaw": RESOURCE_TAB, "Skill": RESOURCE_TAB,
    "AI工具": DEFAULT_TAB, "软件测试": TEST_TOOLSET_TAB,
}
# Prompt 分类统一改名为 ai-bot.cn 的「AI提示指令」，老深链仍指向旧分类名。
LEGACY_CATEGORY_ALIASES = {"Prompt": "AI提示指令"}
RECIPE_TAB = "场景配方"
DECISION_TAB = "选型决策器"
WORKSPACE_TAB = "我的工作台"
ALTERNATIVES_TAB = "平替雷达"
DISCOVER_TAB = "每日发现"
PATHS_TAB = "学习路径"
# #237: 我的工作台升级为顶栏独立 tab，不再做方案中心的第六个视图；
# 方案中心侧栏只剩五个方案类视图。
WORKBENCH_TAB = "方案中心"
WORKBENCH_VIEWS = ("场景配方", ALTERNATIVES_TAB, "选型决策器", DISCOVER_TAB, PATHS_TAB)
# 工作台侧栏按收藏类型筛选；固定选项避免收藏清空时 radio options 抖动报错。
WORKSPACE_KINDS = ("工具", "开源项目", "配方", "配方链", "决策记录", "每日发现", "学习路径", "平替组", "其他")
LINK_STATUS_PATH = BASE_DIR / "link-status.json"
AI_NEWS_FEEDS = [
    {
        "name": "Google 新闻（中文）",
        "url": "https://news.google.com/rss/search?q=%E4%BA%BA%E5%B7%A5%E6%99%BA%E8%83%BD&hl=zh-CN&gl=CN&ceid=CN:zh-Hans",
        "tier": "A",
        "weight": 470,
        "region": "CN",
    },
    {
        "name": "Google News (EN)",
        "url": "https://news.google.com/rss/search?q=artificial+intelligence&hl=en-US&gl=US&ceid=US:en",
        "tier": "A",
        "weight": 460,
        "region": "INTL",
    },
    {"name": "OpenAI News", "url": "https://openai.com/news/rss.xml", "tier": "S", "weight": 760, "region": "OFFICIAL"},
    {"name": "DeepMind Blog", "url": "https://deepmind.google/blog/rss.xml", "tier": "S", "weight": 720, "region": "OFFICIAL"},
    {"name": "arXiv cs.AI", "url": "https://rss.arxiv.org/rss/cs.AI", "tier": "S", "weight": 700, "region": "OFFICIAL"},
    {"name": "TechCrunch AI", "url": "https://techcrunch.com/category/artificial-intelligence/feed/", "tier": "A", "weight": 560, "region": "INTL"},
    {"name": "VentureBeat AI", "url": "https://venturebeat.com/category/ai/feed/", "tier": "A", "weight": 540, "region": "INTL"},
    {"name": "MIT News AI", "url": "https://news.mit.edu/rss/topic/artificial-intelligence2", "tier": "A", "weight": 620, "region": "INTL"},
    {"name": "机器之心", "url": "https://www.jiqizhixin.com/rss", "tier": "A", "weight": 520, "region": "CN"},
    {"name": "Reddit r/artificial", "url": "https://www.reddit.com/r/artificial/.rss", "tier": "B", "weight": 280, "region": "COMMUNITY"},
    {"name": "Reddit r/MachineLearning", "url": "https://www.reddit.com/r/MachineLearning/.rss", "tier": "B", "weight": 320, "region": "COMMUNITY"},
    {"name": "Hugging Face Blog", "url": "https://huggingface.co/blog/feed.xml", "tier": "S", "weight": 660, "region": "OFFICIAL"},
]
CLAUDE_NEWS_KEYWORDS = (
    "claude",
    "claude ai",
    "claude code",
    "anthropic",
    "anthropic ai",
    "克劳德",
)
CODEX_NEWS_KEYWORDS = (
    "codex",
    "openai codex",
    "chatgpt codex",
)
FEATURE_SIGNAL_KEYWORDS = (
    "release",
    "released",
    "launch",
    "launched",
    "announce",
    "announced",
    "rollout",
    "rolling out",
    "ship",
    "shipping",
    "new feature",
    "feature",
    "capability",
    "update",
    "updated",
    "upgrade",
    "improve",
    "improvement",
    "changelog",
    "version",
    "preview",
    "beta",
    "availability",
    "上线",
    "发布",
    "更新",
    "升级",
    "新增",
    "功能",
    "能力",
    "改进",
    "版本",
    "预览",
)
AI_UPCOMING_EVENTS: list[dict[str, str]] = []
TIER_WEIGHT = {"S": 700, "A": 500, "B": 280}
NEWS_FETCH_TIMEOUT = 4.2
NEWS_FETCH_MAX_WORKERS = 12
NEWS_SNAPSHOT_TTL_SECONDS = 900
NEWS_STALE_SNAPSHOT_MAX_AGE_SECONDS = 7 * 24 * 3600
NEWS_SNAPSHOT_PATH = BASE_DIR / ".cache" / "ai_news_snapshot.json"
NEWS_AUTO_REFRESH_MINUTES = 30
NEWS_AUTO_REFRESH_INTERVAL_SECONDS = NEWS_AUTO_REFRESH_MINUTES * 60
NEWS_AUTO_REFRESH_INTERVAL_MS = NEWS_AUTO_REFRESH_INTERVAL_SECONDS * 1000
# #212: 快报数量固定为推荐档，移除侧栏设置区；订阅源数据作为 RSS 之外的补充。
NEWS_PER_FEED = 8
NEWS_HOT_COUNT = 12
NEWS_AGENT_FOCUS_COUNT = 10
NEWS_DIGEST_PAGE_SIZE = 20
NEWS_HOT_PAGE_SIZE = 12
NEWS_AGENT_PAGE_SIZE = 12
QA_NEWS_HUB_SEED_PATH = BASE_DIR / "qa_news_hub_seed.json"
QA_NEWS_HUB_API_ENV = "QA_NEWS_HUB_API_URL"
QA_NEWS_HUB_MAX_ITEMS = 3000
QA_NEWS_HUB_TIMEOUT = 6.0
SKILL_HOTSPOT_FETCH_TIMEOUT = 4.2
SKILL_HOTSPOT_MAX_WORKERS = 6
SKILL_HOTSPOT_REFRESH_MINUTES = 60
SKILL_HOTSPOT_REFRESH_INTERVAL_SECONDS = SKILL_HOTSPOT_REFRESH_MINUTES * 60
SKILL_HOTSPOT_REFRESH_INTERVAL_MS = SKILL_HOTSPOT_REFRESH_INTERVAL_SECONDS * 1000
SKILL_HOTSPOT_SNAPSHOT_TTL_SECONDS = SKILL_HOTSPOT_REFRESH_INTERVAL_SECONDS
SKILL_HOTSPOT_STALE_SNAPSHOT_MAX_AGE_SECONDS = 30 * 24 * 3600
SKILL_HOTSPOT_SNAPSHOT_PATH = BASE_DIR / ".cache" / "skill_hotspots_snapshot.json"
STALE_NEWS_SNAPSHOT_MARK = "__stale_news_snapshot__"
STALE_SKILLHOT_SNAPSHOT_MARK = "__stale_skillhot_snapshot__"


def _fragment_run_every(seconds: int):
    """Wrap a function with st.fragment(run_every=...) when the runtime has it.

    Defined early so both the news body and the Skill hotspot body can use it.
    Falls back to a plain function on runtimes without fragment support.
    """

    def _wrap(fn):
        frag = getattr(st, "fragment", None) or getattr(st, "experimental_fragment", None)
        if frag is None:
            return fn
        try:
            return frag(run_every=int(seconds))(fn)
        except Exception:
            return fn

    return _wrap


@st.cache_data(show_spinner=False)
def load_data() -> dict:
    with DATA_PATH.open("r", encoding="utf-8") as f:
        return json.load(f)


_ICON_EXTS = {".png", ".ico", ".svg", ".jpg", ".jpeg", ".gif", ".webp"}


def _icon_mime(path: Path) -> str:
    ext = path.suffix.lower()
    return {
        ".ico": "image/x-icon",
        ".svg": "image/svg+xml",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".gif": "image/gif",
        ".webp": "image/webp",
    }.get(ext, "image/png")


@st.cache_resource(show_spinner=False)
def load_local_icon_paths() -> dict[str, Path]:
    """#114: lightweight stem -> path index for the source icon files.

    Kept for back-compat and icon-generation tooling. Rendering uses
    ``load_static_icon_paths`` instead so the browser can cache thumbnails.
    """
    mapping: dict[str, Path] = {}
    if not ICON_DIR.exists():
        return mapping
    for path in ICON_DIR.iterdir():
        if path.is_file() and path.suffix.lower() in _ICON_EXTS:
            mapping.setdefault(path.stem.lower(), path)
    return mapping


@st.cache_resource(show_spinner=False)
def load_static_icon_paths() -> dict[str, str]:
    """stem -> URL path for generated, browser-cacheable icon thumbnails."""
    root = STATIC_DIR / "icons"
    mapping: dict[str, str] = {}
    if not root.is_dir():
        return mapping
    for path in sorted(root.iterdir(), key=lambda p: p.name.lower()):
        if path.is_file() and path.suffix.lower() in {".svg", ".webp"}:
            mapping.setdefault(path.stem.lower(), STATIC_BASE + "icons/" + path.name)
    return mapping


def to_cdn_url(url: str) -> str:
    """#164: map a /app/static/ URL to its jsDelivr mirror; pass through else."""
    if url and url.startswith(STATIC_BASE):
        return CDN_BASE + url[len(STATIC_BASE):]
    return ""


@st.cache_data(show_spinner=False)
def icon_data_uri(stem: str) -> str:
    """Return the cacheable static URL for an icon (name kept for callers).

    Previously this returned a base64 data URI, which inflated every
    Streamlit rerun by several MB on the AI-tools tab. Static URLs are cached
    by the browser and make Cloud interactions much lighter.
    """
    return load_static_icon_paths().get(str(stem).lower(), "")


def load_local_icon_data_uri() -> dict[str, str]:
    """Back-compat helper: stem -> static URL map."""
    return {stem: icon_data_uri(stem) for stem in load_static_icon_paths()}


@st.cache_resource(show_spinner=False)
def load_toolset_logo_data_uri() -> str:
    """QA Toolkit 徽标：静态目录的可缓存 URL，避免每次 rerun 重复内联。"""
    path = STATIC_DIR / "icons" / "qa_toolkit_logo.webp"
    if path.is_file():
        return STATIC_BASE + "icons/" + path.name
    source = ICON_DIR / "qa_toolkit_logo.webp"
    if not source.exists():
        return ""
    return "data:image/webp;base64," + base64.b64encode(source.read_bytes()).decode("ascii")


@st.cache_resource(show_spinner=False)
def load_icon_name_overrides() -> dict[str, str]:
    if not ICON_NAME_MAP_PATH.exists():
        return {}
    try:
        raw = json.loads(ICON_NAME_MAP_PATH.read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            return {str(k): str(v).lower() for k, v in raw.items() if str(k).strip() and str(v).strip()}
    except Exception:
        return {}
    return {}










def favicon_primary(url: str) -> str:
    # First choice: website's own favicon (actual site icon).
    host = get_hostname(url)
    return f"https://{host}/favicon.ico" if host else ""


def favicon_fallback_1(url: str) -> str:
    # Fallback provider 1
    host = get_hostname(url)
    return f"https://icon.horse/icon/{quote(host, safe='')}" if host else ""


def favicon_fallback_2(url: str) -> str:
    # Fallback provider 2
    host = get_hostname(url)
    return f"https://icons.duckduckgo.com/ip3/{quote(host, safe='')}.ico" if host else ""


def specific_icon_override(
    item: dict,
    local: dict[str, str] | None = None,
    name_overrides: dict[str, str] | None = None,
) -> str:
    """Pin reliable icons for known problematic domains/cards."""
    host = get_hostname(str(item.get("url", ""))).lower()
    name_raw = str(item.get("name", "")).strip()
    name = name_raw.lower()
    local = local if local is not None else load_local_icon_paths()
    name_overrides = name_overrides if name_overrides is not None else load_icon_name_overrides()

    # 0) Name override mapping generated from icons/name_overrides.json.
    mapped_stem = name_overrides.get(name_raw, "")
    if mapped_stem and mapped_stem in local:
        return icon_data_uri(mapped_stem)
    explicit_by_name = {
        "postman": "postman",
        "playwright": "playwright",
        "jmeter": "jmeter",
        "selenium": "selenium",
        "httprunner": "httprunner",
        "locust": "locust",
        "gatling": "gatling",
        "owasp zap": "owasp-zap",
        "burp suite": "burp-suite",
        "nessus": "nessus",
        "testlink": "testlink",
        "appium": "appium",
        "charles": "charles",
        "monkeyrunner": "monkeyrunner",
        "atx（airtest）": "atx-airtest",
        "testgpt": "testgpt",
        "selenium ide ai插件": "selenium-ide-ai",
        "testimonio": "testimonio",
        "51testing测试网": "51testing",
        "owasp官网": "owasp",
        "infoq": "infoq",
    }
    explicit_by_host = {
        "www.postman.com": "postman",
        "playwright.dev": "playwright",
        "jmeter.apache.org": "jmeter",
        "www.selenium.dev": "selenium",
        "httprunner.com": "httprunner",
        "locust.io": "locust",
        "gatling.io": "gatling",
        "www.zaproxy.org": "owasp-zap",
        "portswigger.net": "burp-suite",
        "www.tenable.com": "nessus",
        "testlink.org": "testlink",
        "appium.io": "appium",
        "www.charlesproxy.com": "charles",
        "developer.android.com": "monkeyrunner",
        "airtest.netease.com": "atx-airtest",
        "testgpt.ai": "testgpt",
        "www.testgpt.ai": "testgpt",
        "testimonio.ai": "testimonio",
        "www.testimonio.ai": "testimonio",
        "www.51testing.com": "51testing",
        "owasp.org": "owasp",
        "www.owasp.org": "owasp",
        "www.infoq.cn": "infoq",
        "infoq.cn": "infoq",
    }

    # Exact name mapping first.
    key = explicit_by_name.get(name, "")
    if key and key in local:
        return icon_data_uri(key)

    # Host mapping second.
    key = explicit_by_host.get(host, "")
    if key and key in local:
        return icon_data_uri(key)

    # Generic host->slug mapping for bulk-downloaded icons.
    host_base = host[4:] if host.startswith("www.") else host
    host_slug = re.sub(r"[^a-z0-9]+", "-", host_base).strip("-")
    if host_slug and host_slug in local:
        return icon_data_uri(host_slug)

    # Substring fuzzy mapping.
    for kname, kicon in explicit_by_name.items():
        if kname in name and kicon in local:
            return icon_data_uri(kicon)
    return ""






def filter_items(items: list[dict], keyword: str, category: str | None) -> list[dict]:
    key = keyword.strip().lower()
    out: list[dict] = []
    for item in items:
        if category and category != "全部" and item.get("category") != category:
            continue
        if key and key not in text_blob(item):
            continue
        out.append(item)
    return out






def _get_query_params() -> dict[str, str]:
    # st.query_params is available on every supported version. The old
    # experimental API was removed in newer Streamlit releases, so it is only
    # a fallback now (previously it was tried first and raised on every run).
    try:
        qp = st.query_params
        out: dict[str, str] = {}
        for key in list(qp.keys()):
            try:
                out[str(key)] = _first_query_value(qp.get(key))
            except Exception:
                out[str(key)] = _first_query_value(qp[key])
        return {k: v for k, v in out.items() if k.strip()}
    except Exception:
        pass

    try:
        raw = st.experimental_get_query_params()
        if isinstance(raw, dict):
            return {str(k): _first_query_value(v) for k, v in raw.items() if str(k).strip()}
    except Exception:
        pass
    return {}


def is_standalone_news() -> bool:
    """方案B：快报专页模式（?standalone=1）。

    静态站作主门面后，Streamlit 只保留实时快报/热点。带此参数时：
    栏目栏收窄为单选、隐藏其它栏目、显示「返回静态主站」入口。
    """
    try:
        return _get_query_params().get("standalone", "").strip() == "1"
    except Exception:
        return False


def _static_site_url(data: dict) -> str:
    """静态主站地址（单一真相源 data.json.siteMeta.staticSiteUrl，带兜底）。"""
    try:
        url = str((data.get("siteMeta") or {}).get("staticSiteUrl", "") or "").strip()
        if url.startswith(("https://", "http://")):
            return url
    except Exception:
        pass
    return "https://lucas-lyx025.github.io/aitool-remix/"


def _hydrate_state_from_query(data: dict) -> None:
    params = _get_query_params()
    if not params:
        return

    tabs = [str(x) for x in (data.get("tabs") or [])]
    requested_tab = params.get("tab", "").strip()
    # MCP / Prompt / OpenClaw / Skill 已迁到「AI资源库」；老深链按「AI资源库 + 同名分类」落地。
    legacy_tab = requested_tab if requested_tab in LEGACY_TAB_ALIASES else ""
    if legacy_tab:
        target_tab = LEGACY_TAB_ALIASES[legacy_tab]
        if target_tab in tabs:
            params = dict(params)
            params["tab"] = target_tab
            params.setdefault("category", LEGACY_CATEGORY_ALIASES.get(legacy_tab, legacy_tab))
            requested_tab = target_tab
    active_tab = requested_tab if requested_tab in tabs else str(st.session_state.get("active_tab", "")).strip()
    if requested_tab in tabs:
        st.session_state["active_tab"] = requested_tab

    keyword = params.get("q", "").strip()
    if keyword:
        if active_tab == AI_NEWS_TAB:
            st.session_state["news_keyword"] = keyword
        else:
            st.session_state["search"] = keyword

    category = params.get("category", "").strip()
    if category and active_tab:
        _, categories = section_payload(data, active_tab)
        valid_categories = {"全部", *[str(x) for x in categories]}
        # #222: 兼容大分类改造前的旧深链——原子分类（如「性能测试工具」）现在
        # 下沉成了 subcategory，把它解析回所属大分类（如「测试工具」），老链接不失效。
        if category not in valid_categories:
            for group, rules in (data.get("categorySubs") or {}).items():
                if group not in valid_categories:
                    continue
                labels = {str(r.get("match_sub") or r.get("label") or "") for r in rules or []}
                if category in labels:
                    category = group
                    break
        if category in valid_categories:
            st.session_state.setdefault("category_by_tab", {})
            st.session_state["category_by_tab"][active_tab] = category
            st.session_state[f"category_{active_tab}"] = category

    ann_section = params.get("ann", "").strip()
    if ann_section:
        sections = data.get("announcement", {}).get("sections", []) or []
        for section in sections:
            sid = str(section.get("id", "")).strip()
            if sid != ann_section:
                continue
            st.session_state["ann_section"] = sid
            label = str(section.get("label", "")).strip()
            if label:
                st.session_state["ann_label"] = label
            break


def _compare_price(item: dict) -> str:
    compare = item.get("compare", {})
    if isinstance(compare, dict):
        value = compare.get("price")
        if isinstance(value, (str, int, float)):
            text = str(value).strip()
            if text:
                return text

    tags = [str(x).strip().lower() for x in (item.get("tags", []) or []) if str(x).strip()]
    tag_blob = " ".join(tags)
    for key in ("priceModel", "pricing", "price", "billing"):
        value = str(item.get(key, "")).strip()
        if value:
            return value
    if any(contains_term(tag_blob, x) for x in ("免费", "free", "trial", "试用")):
        if "试用" in tag_blob or contains_term(tag_blob, "trial"):
            return "免费试用"
        return "免费"
    if any(contains_term(tag_blob, x) for x in ("开源", "open source", "opensource")):
        return "免费/开源"
    if any(contains_term(tag_blob, x) for x in ("付费", "收费", "订阅", "pro")):
        return "付费"
    blob = text_blob(item)
    if any(contains_term(blob, x) for x in ("免费试用", "trial", "free trial")):
        return "免费试用"
    if any(contains_term(blob, x) for x in ("开源", "免费", "free", "opensource", "open source")):
        return "免费/开源"
    if any(contains_term(blob, x) for x in ("付费", "收费", "订阅", "pro", "subscription")):
        return "付费"
    return "待补充"


def _compare_flag(
    item: dict,
    keys: tuple[str, ...],
    positive: tuple[str, ...],
    negative: tuple[str, ...],
    compare_key: str = "",
) -> str:
    compare = item.get("compare", {})
    if compare_key and isinstance(compare, dict) and compare_key in compare:
        raw = compare.get(compare_key)
        if isinstance(raw, bool):
            return "是" if raw else "否"
        text = str(raw or "").strip()
        if text:
            return text

    tags = [str(x).strip().lower() for x in (item.get("tags", []) or []) if str(x).strip()]
    tag_blob = " ".join(tags)
    for key in keys:
        if key not in item:
            continue
        raw = item.get(key)
        if isinstance(raw, bool):
            return "是" if raw else "否"
        value = str(raw or "").strip().lower()
        if not value:
            continue
        if value in {"yes", "true", "1", "y", "是", "支持"}:
            return "是"
        if value in {"no", "false", "0", "n", "否", "不支持"}:
            return "否"
        if value in {"partial", "partly", "limited", "部分"}:
            return "部分"
        return str(raw).strip()

    if any(contains_term(tag_blob, k) for k in positive):
        return "是"
    if any(contains_term(tag_blob, k) for k in negative):
        return "否"

    blob = text_blob(item)
    if any(contains_term(blob, k) for k in positive):
        return "是"
    if any(contains_term(blob, k) for k in negative):
        return "否"
    return "待补充"




def _render_compare_panel(tab: str, filtered_items: list[dict], kind: str = "tool") -> None:
    # The Prompt section holds communities, docs and evaluation platforms, not
    # "tools"; a neutral subject keeps the copy honest in every section (#22).
    # #151: 学习类资源（社区 / 文档 / 课程 / 资讯）关注的是「怎么学」而不是
    # 「能不能接 API」，所以另走一套维度，和测试工具分开对比。
    if kind == "learning":
        subject = "学习资源"
    else:
        subject = {
            "AI资源库": "工具",
            "Skill": "Skill 资源",
            "技术资源库": "测试工具",
        }.get(tab, "工具")
    label_to_item: dict[str, dict] = {}
    option_labels: list[str] = []
    for idx, item in enumerate(filtered_items, start=1):
        name = str(item.get("name", "未命名")).strip() or "未命名"
        domain = get_domain(str(item.get("url", ""))) or "未知域名"
        base = f"{name} · {domain}"
        label = base
        if label in label_to_item:
            label = f"{base} ({idx})"
        label_to_item[label] = item
        option_labels.append(label)

    compare_key = f"compare_selection_{tab}_{kind}"
    existing = st.session_state.get(compare_key, [])
    if not isinstance(existing, list):
        existing = []
    st.session_state[compare_key] = [x for x in existing if x in option_labels][:3]

    def _cap_compare_selection() -> None:
        values = st.session_state.get(compare_key) or []
        if len(values) > 3:
            st.session_state[compare_key] = list(values)[:3]

    # #177: 之前把当前栏目的全部候选（首屏 778 个）铺成 pills，光对比区就
    # 占了整整一屏。改成一行多选：已选项自带 chip 摘要，点开下拉再挑；
    # 结果表格折叠在下面，只有选满 2 个才出现。
    multiselect_kwargs = {
        "label": f"选择待对比{subject}",
        "options": option_labels,
        "key": compare_key,
        "placeholder": "＋ 添加对比项（最多 3 个）",
        "label_visibility": "collapsed",
        "on_change": _cap_compare_selection,
    }
    try:
        selected_labels = st.multiselect(max_selections=3, **multiselect_kwargs)
    except TypeError:
        selected_labels = st.multiselect(**multiselect_kwargs)[:3]
    selected_labels = list(selected_labels or [])

    chosen = [(label, label_to_item[label]) for label in selected_labels if label in label_to_item]
    if len(chosen) < 2:
        st.caption(f"选 2-3 个{subject}开始横向对比（已选 {len(chosen)}/3）")
        return

    with st.expander(f"{subject}对比结果（{len(chosen)} 项）", expanded=True):

        metric_rows: list[tuple[str, dict[str, str]]] = []
        hidden_metrics: list[str] = []
        if kind == "learning":
            strict_metrics = {"免费程度", "中文支持"}
            metrics = ("类型", "免费程度", "中文支持", "内容形式", "官网")
        else:
            strict_metrics = {"价格", "开源", "API", "中文支持"}
            metrics = ("价格", "开源", "API", "中文支持", "适用场景", "官网")

        def _is_unknown(value: str) -> bool:
            text = str(value or "").strip()
            return text in {"", "待补充", "未知", "N/A", "-"}

        for metric in metrics:
            row: dict[str, str] = {}
            for label, item in chosen:
                if metric == "类型":
                    row[label] = str(item.get("category") or "待补充")
                elif metric == "免费程度":
                    row[label] = _compare_price(item)
                elif metric == "内容形式":
                    blob = " ".join([str(item.get("description", ""))] + [str(t) for t in item.get("tags", [])]).lower()
                    if any(k in blob for k in ("视频", "课程", "教程", "讲座")):
                        row[label] = "视频 / 课程"
                    elif any(k in blob for k in ("文档", "手册", "规范", "文档库")):
                        row[label] = "文档"
                    elif any(k in blob for k in ("社区", "论坛", "问答", "讨论")):
                        row[label] = "社区 / 问答"
                    else:
                        row[label] = "图文"
                elif metric == "价格":
                    row[label] = _compare_price(item)
                elif metric == "开源":
                    row[label] = _compare_flag(
                        item,
                        keys=("openSource", "isOpenSource"),
                        positive=("开源", "open source", "opensource", "github", "apache", "mit"),
                        negative=("闭源", "closed source", "proprietary", "商业版"),
                        compare_key="openSource",
                    )
                elif metric == "API":
                    row[label] = _compare_flag(
                        item,
                        keys=("apiSupport", "hasApi"),
                        positive=("api", "sdk", "开发者", "developer", "接口", "rest"),
                        negative=("无api", "no api"),
                        compare_key="api",
                    )
                elif metric == "中文支持":
                    row[label] = _compare_flag(
                        item,
                        keys=("chineseSupport", "zhSupport"),
                        positive=("中文", "国产", "国内", "china", "zh"),
                        negative=("english only", "仅英文", "英文", "english"),
                        compare_key="chinese",
                    )
                elif metric == "适用场景":
                    row[label] = _compare_scenarios(item)
                else:
                    row[label] = get_domain(str(item.get("url", ""))) or "待补充"

            values = [row[label] for label, _ in chosen]
            if metric in strict_metrics and all(_is_unknown(v) for v in values):
                hidden_metrics.append(metric)
                continue
            metric_rows.append((metric, row))

        rows: list[dict[str, str]] = []
        for metric, value_map in metric_rows:
            row: dict[str, str] = {"对比维度": metric}
            for label, _ in chosen:
                row[label] = value_map.get(label, "待补充")
            rows.append(row)

        st.table(rows)
        st.caption(f"当前对比：{len(chosen)} 个{subject}")
        if hidden_metrics:
            st.caption(f"已隐藏缺少有效数据的维度：{', '.join(hidden_metrics)}")

        # 导出对比表：把上面的表格原样转成 Markdown，方便发给同事或留档。
        export_headers = [label.split(" · ")[0] for label, _ in chosen]
        export_rows = [
            [r.get("对比维度", "")] + [r.get(label, "待补充") for label, _ in chosen]
            for r in rows
        ]
        export_note = (
            f"对比对象：{'、'.join(export_headers)}。共 {len(chosen)} 个{subject}。"
            + (f"已隐藏缺少有效数据的维度：{'、'.join(hidden_metrics)}。" if hidden_metrics else "")
        )
        st.download_button(
            f"导出{subject}对比表（Markdown）",
            data=comparison_markdown(export_headers, export_rows, title=f"{subject}横向对比", note=export_note),
            file_name="aitool-remix-comparison.md",
            mime="text/markdown",
            key=f"compare_export_{tab}_{kind}",
        )














def _render_compare_hub(tab: str, panels: list[tuple[str, str, list[dict]]]) -> None:
    """#170: 一个栏目有多种对比对象时，用选项切换，一次只渲染一种。

    旧实现把「测试工具对比」和「学习资源对比」两个折叠面板上下叠放，用户要
    展开两次、在两个下拉里各选一遍才知道差异。这里改成一行选项（st.pills），
    选中哪种就只渲染哪种；每个对比对象自己的选中项仍按 kind 存在 session_state
    里，切回来不会丢。
    """
    available = [(kind, label, items) for kind, label, items in panels if items]
    if not available:
        return
    if len(available) == 1:
        kind, _label, items = available[0]
        _render_compare_panel(tab=tab, filtered_items=items, kind=kind)
        return

    key = f"compare_kind_{tab}"
    labels = [label for _kind, label, _items in available]
    if key not in st.session_state or st.session_state[key] not in labels:
        st.session_state[key] = labels[0]
    if hasattr(st, "pills"):
        kwargs = {
            "label": "对比对象",
            "options": labels,
            "selection_mode": "single",
            "key": key,
            "label_visibility": "collapsed",
        }
        try:
            picked = st.pills(width="stretch", **kwargs)
        except TypeError:
            picked = st.pills(**kwargs)
    else:
        picked = st.radio("对比对象", labels, key=key, horizontal=True, label_visibility="collapsed")
    if picked not in labels:
        picked = labels[0]

    for kind, label, items in available:
        if label == picked:
            _render_compare_panel(tab=tab, filtered_items=items, kind=kind)
            return


def _build_upcoming_events(data: dict | None = None) -> list[dict]:
    source_items: list[dict] = []
    if isinstance(data, dict):
        raw = data.get("aiUpcomingEvents", [])
        if isinstance(raw, list):
            source_items.extend(x for x in raw if isinstance(x, dict))
    if not source_items:
        source_items.extend(x for x in AI_UPCOMING_EVENTS if isinstance(x, dict))

    now_utc = datetime.now(timezone.utc)
    result: list[dict] = []
    for idx, item in enumerate(source_items, start=1):
        title = str(item.get("title") or item.get("name") or "").strip()
        target_raw = str(item.get("target_at") or item.get("start_at") or item.get("time") or "").strip()
        if not title or not target_raw:
            continue
        target_dt = _parse_countdown_time(target_raw)
        if not target_dt:
            continue
        remaining = int((target_dt - now_utc).total_seconds())
        if remaining < -3600:
            continue

        start_raw = str(item.get("start_from") or "").strip()
        start_dt = _parse_countdown_time(start_raw) if start_raw else None
        try:
            window_hours = max(1.0, float(item.get("window_hours", 72)))
        except Exception:
            window_hours = 72.0
        total_seconds = max(1.0, window_hours * 3600.0)
        if start_dt and start_dt < target_dt:
            total_seconds = max(1.0, (target_dt - start_dt).total_seconds())
            elapsed = (now_utc - start_dt).total_seconds()
        else:
            elapsed = total_seconds - max(0.0, min(float(remaining), total_seconds))
        progress_pct = int(max(0.0, min(1.0, elapsed / total_seconds)) * 100.0)

        result.append(
            {
                "id": f"upcoming_{idx}",
                "title": title,
                "tag": str(item.get("tag", "发布预告")).strip() or "发布预告",
                "url": str(item.get("url", "")).strip(),
                "target_text": _format_news_time(target_dt),
                "remaining_seconds": remaining,
                "remaining_text": _countdown_text(remaining),
                "remaining_minutes": max(0, remaining // 60),
                "progress_pct": progress_pct,
                "is_soon": 0 < remaining <= 2 * 3600,
                "target_ts": target_dt.timestamp(),
            }
        )
    result.sort(key=lambda x: float(x.get("target_ts", 0)))
    # Do not silently truncate: expired entries are filtered above and kept out
    # of data.json by scripts/validate_data.py, so every valid event is shown.
    return result




def _extract_skill_repo_key(item: dict) -> str:
    for key in ("downloadUrl", "url"):
        repo = _parse_github_repo(str(item.get(key, "")).strip())
        if repo:
            return f"{repo[0]}/{repo[1]}"
    return ""






def _fetch_github_repo_meta(repo_key: str, timeout: float = SKILL_HOTSPOT_FETCH_TIMEOUT) -> dict | None:
    api_url = f"https://api.github.com/repos/{quote(repo_key, safe='/')}"
    req = Request(
        api_url,
        headers={
            "User-Agent": "Mozilla/5.0",
            "Accept": "application/vnd.github+json",
        },
    )
    with urlopen(req, timeout=timeout) as resp:
        payload = json.loads(resp.read().decode("utf-8", errors="ignore"))
    if isinstance(payload, dict) and str(payload.get("full_name", "")).strip():
        return payload
    return None


def _collect_skill_hotspots_live(seed_groups: list[dict]) -> tuple[list[dict], list[str]]:
    repo_keys: list[str] = []
    for group in seed_groups:
        if not isinstance(group, dict):
            continue
        items = group.get("items", []) or []
        for item in items:
            if not isinstance(item, dict):
                continue
            repo_key = _extract_skill_repo_key(item)
            if repo_key and repo_key not in repo_keys:
                repo_keys.append(repo_key)

    repo_meta: dict[str, dict] = {}
    errors: list[str] = []
    if repo_keys:
        max_workers = min(SKILL_HOTSPOT_MAX_WORKERS, max(1, len(repo_keys)))
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            future_map = {executor.submit(_fetch_github_repo_meta, repo_key): repo_key for repo_key in repo_keys}
            for future in as_completed(future_map):
                repo_key = future_map[future]
                try:
                    meta = future.result()
                    if isinstance(meta, dict):
                        repo_meta[repo_key] = meta
                except Exception as exc:
                    errors.append(f"{repo_key} 拉取失败：{exc}")

    china_tz = timezone(timedelta(hours=8))
    now_label = datetime.now(china_tz).strftime("%Y-%m-%d %H:%M")
    refreshed: list[dict] = []
    for group in seed_groups:
        if not isinstance(group, dict):
            continue
        group_out = dict(group)
        items = group.get("items", []) or []
        items_out: list[dict] = []
        group_updated = False
        for item in items:
            if not isinstance(item, dict):
                continue
            item_out = dict(item)
            repo_key = _extract_skill_repo_key(item_out)
            meta = repo_meta.get(repo_key) if repo_key else None
            if isinstance(meta, dict):
                group_updated = True
                stars = meta.get("stargazers_count")
                if isinstance(stars, int) and stars >= 0:
                    item_out["star"] = f"≈{_format_compact_count(stars)}"
                item_out["archived"] = bool(meta.get("archived", False))
                pushed_at = str(meta.get("pushed_at", "")).strip()
                pushed_dt = _parse_news_time(pushed_at)
                if pushed_dt is not None:
                    item_out["freshAt"] = _format_news_time(pushed_dt)
            items_out.append(item_out)
        items_out.sort(key=lambda x: _skill_star_score(x.get("star")), reverse=True)
        group_out["items"] = items_out
        if group_updated:
            group_out["updatedAt"] = f"{now_label}（自动）"
        refreshed.append(group_out)
    return refreshed, errors


def _read_skill_hotspots_snapshot(max_age_seconds: int = SKILL_HOTSPOT_SNAPSHOT_TTL_SECONDS) -> list[dict] | None:
    try:
        if not SKILL_HOTSPOT_SNAPSHOT_PATH.exists():
            return None
        raw = json.loads(SKILL_HOTSPOT_SNAPSHOT_PATH.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            return None
        updated_ts = int(raw.get("updated_ts", 0) or 0)
        groups = raw.get("groups", [])
        if not isinstance(groups, list):
            return None
        if max_age_seconds > 0:
            now_ts = int(datetime.now(timezone.utc).timestamp())
            if updated_ts <= 0 or now_ts - updated_ts > max_age_seconds:
                return None
        return [x for x in groups if isinstance(x, dict)]
    except Exception:
        return None


def _write_skill_hotspots_snapshot(groups: list[dict]) -> None:
    try:
        SKILL_HOTSPOT_SNAPSHOT_PATH.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "updated_ts": int(datetime.now(timezone.utc).timestamp()),
            "groups": groups,
        }
        tmp_path = SKILL_HOTSPOT_SNAPSHOT_PATH.with_suffix(".tmp")
        tmp_path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        tmp_path.replace(SKILL_HOTSPOT_SNAPSHOT_PATH)
        cache_fn = globals().get("fetch_skill_hotspots")
        if cache_fn is not None and hasattr(cache_fn, "clear"):
            cache_fn.clear()
    except Exception:
        return


def _bump_skillhot_nonce_if_new_window(window_seconds: int = SKILL_HOTSPOT_REFRESH_INTERVAL_SECONDS) -> None:
    bucket = int(datetime.now(timezone.utc).timestamp() // max(1, int(window_seconds)))
    prev_bucket = st.session_state.get("skillhot_auto_pull_bucket")
    st.session_state["skillhot_auto_pull_bucket"] = bucket
    if prev_bucket is not None and int(prev_bucket) != bucket:
        st.session_state["skillhot_nonce"] = int(st.session_state.get("skillhot_nonce", 0)) + 1


@st.cache_data(show_spinner=False, ttl=SKILL_HOTSPOT_SNAPSHOT_TTL_SECONDS)
def fetch_skill_hotspots(seed_groups: list[dict], nonce: int = 0) -> tuple[list[dict], list[str]]:
    _ = nonce  # cache-buster by manual/auto refresh
    groups_seed = [x for x in seed_groups if isinstance(x, dict)]

    if nonce == 0:
        snapshot = _read_skill_hotspots_snapshot(max_age_seconds=SKILL_HOTSPOT_SNAPSHOT_TTL_SECONDS)
        if snapshot:
            return snapshot, []
        stale_snapshot = _read_skill_hotspots_snapshot(max_age_seconds=SKILL_HOTSPOT_STALE_SNAPSHOT_MAX_AGE_SECONDS)
        if stale_snapshot:
            return stale_snapshot, [STALE_SKILLHOT_SNAPSHOT_MARK]

    refreshed, errors = _collect_skill_hotspots_live(groups_seed)
    if refreshed:
        _write_skill_hotspots_snapshot(refreshed)
        return refreshed, errors

    fallback = _read_skill_hotspots_snapshot(max_age_seconds=SKILL_HOTSPOT_STALE_SNAPSHOT_MAX_AGE_SECONDS)
    if fallback:
        return fallback, errors
    return groups_seed, errors










def _classify_claude_codex_topic(ev: dict) -> str | None:
    blob = _event_blob(ev)
    has_claude = any(k in blob for k in CLAUDE_NEWS_KEYWORDS)
    has_codex = any(k in blob for k in CODEX_NEWS_KEYWORDS)
    if not (has_claude or has_codex):
        return None

    has_feature_signal = any(k in blob for k in FEATURE_SIGNAL_KEYWORDS)
    source_blob = " ".join([str(ev.get("source", "")), str(ev.get("source_line", ""))]).lower()
    is_official_source = any(k in source_blob for k in ["anthropic", "openai"])
    if not has_feature_signal and not is_official_source:
        return None

    if has_claude and has_codex:
        return "Claude + Codex"
    return "Claude" if has_claude else "Codex"


def _collect_claude_codex_feature_events(events: list[dict], limit: int) -> list[dict]:
    max_items = max(1, int(limit))
    ranked = sorted(
        events,
        key=lambda x: (float(x.get("timestamp", 0)), float(x.get("heat_score", 0))),
        reverse=True,
    )
    picked: list[dict] = []
    for ev in ranked:
        topic = _classify_claude_codex_topic(ev)
        if not topic:
            continue
        row = dict(ev)
        row["agent_topic"] = topic
        picked.append(row)
        if len(picked) >= max_items:
            break
    return picked


def _normalize_title(text: str) -> str:
    t = _strip_html(text).lower()
    t = re.sub(r"https?://\S+", " ", t)
    t = re.sub(r"[\[\](){}【】<>“”\"'`~!@#$%^&*_+=|\\/:;,.?·，。！？、；：-]+", " ", t)
    t = re.sub(r"\s+", " ", t).strip()
    return t


def _title_tokens(text: str) -> set[str]:
    stop = {
        "ai",
        "the",
        "for",
        "and",
        "with",
        "from",
        "news",
        "artificial",
        "intelligence",
        "machine",
        "learning",
        "about",
        "this",
        "that",
        "发布",
        "宣布",
        "人工智能",
        "模型",
        "公司",
        "官方",
    }
    t = _normalize_title(text)
    tokens = re.findall(r"[a-z0-9]{2,}|[\u4e00-\u9fff]{2,}", t)
    out = {x for x in tokens if x not in stop}
    if out:
        return out
    return {t[:28]} if t else set()




def _build_news_events(items: list[dict]) -> list[dict]:
    now_ts = datetime.now(timezone.utc).timestamp()
    clusters: list[dict] = []

    for raw in sorted(items, key=lambda x: float(x.get("timestamp", 0)), reverse=True):
        title = str(raw.get("title", "")).strip()
        if not title:
            continue
        tokens = _title_tokens(title)
        assigned = None
        best_sim = 0.0
        for c in clusters:
            sim = _jaccard(tokens, c["tokens"])
            if sim > best_sim:
                best_sim = sim
                assigned = c
        if assigned is not None and best_sim >= 0.45:
            assigned["items"].append(raw)
            assigned["tokens"] |= tokens
        else:
            clusters.append({"items": [raw], "tokens": set(tokens)})

    events: list[dict] = []
    for idx, c in enumerate(clusters, start=1):
        c_items = c["items"]
        raw_latest_ts = max(float(x.get("timestamp", 0)) for x in c_items)
        # Future timestamps (timezone parsing bugs upstream) must not earn the
        # maximum recency bonus; clamp them to "now" for scoring only.
        latest_ts = min(raw_latest_ts, now_ts)
        # primary: higher source weight first, then recency
        primary = sorted(
            c_items,
            key=lambda x: (int(x.get("source_weight", 0)), float(x.get("timestamp", 0))),
            reverse=True,
        )[0]
        source_names = []
        for x in c_items:
            s = str(x.get("source", "未知来源"))
            if s not in source_names:
                source_names.append(s)
        regions = {str(x.get("region", "INTL")) for x in c_items}
        tier = sorted((str(x.get("tier", "B")).upper() for x in c_items), key=_tier_rank, reverse=True)[0]

        age_hours = max(0.0, (now_ts - latest_ts) / 3600.0)
        recency_part = max(0.0, 420.0 - age_hours * 26.0)
        base_weight = max(int(x.get("source_weight", TIER_WEIGHT.get(tier, 280))) for x in c_items)
        mention_part = len(source_names) * 170 + len(c_items) * 70
        region_part = max(0, (len(regions) - 1) * 80)
        heat_score = int(base_weight + recency_part + mention_part + region_part)

        summary = str(primary.get("summary", "")).strip()
        summary = summary if summary else _truncate(str(primary.get("title", "")), 120)
        summary = "核心看点：" + summary
        image = str(primary.get("image", "") or "").strip()
        if not image:
            image = next((str(x.get("image", "")).strip() for x in c_items if str(x.get("image", "")).strip()), "")
        source_line = " | ".join(source_names[:3]) + (" | ..." if len(source_names) > 3 else "")
        related_count = max(0, len(source_names) - 1)
        is_breaking = age_hours <= 2.0 and _tier_rank(tier) >= _tier_rank("A")
        is_just = age_hours < 1.0
        emoji_hot = "🔥" if heat_score >= 1000 else ""

        events.append(
            {
                "id": f"ev_{idx}",
                "title": str(primary.get("title", "无标题")),
                "link": str(primary.get("link", "")),
                "summary": summary,
                "image": image,
                "source": str(primary.get("source", "未知来源")),
                "sources": source_names,
                "source_line": source_line,
                "regions": sorted(regions),
                "tier": tier,
                "heat_score": heat_score,
                "published_at": str(primary.get("published_at", "时间未知")),
                "relative_time": _relative_news_time(raw_latest_ts),
                "timestamp": raw_latest_ts,
                "mentions": len(c_items),
                "source_mentions": len(source_names),
                "related_count": related_count,
                "is_breaking": is_breaking,
                "is_just": is_just,
                "hot_emoji": emoji_hot,
                "emotion_tag": _emotion_tag(f"{primary.get('title', '')} {summary}"),
            }
        )

    return events


def _fetch_text(url: str, timeout: float = 6.0) -> str:
    req = Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="ignore")


_NEWS_IMG_SRC_RE = re.compile(r"<img\b[^>]*?\bsrc\s*=\s*['\"]([^'\"]+)['\"]", re.I)
# 站点 logo / 图标 / 头像这类图当封面会很糊，宁可不显示
_NEWS_IMG_SKIP_RE = re.compile(r"(sprite|icon|emoji|avatar|logo|badge)[-_.0-9a-z]*(\.(png|jpe?g|gif|webp|svg))?$", re.I)
_MRSS = "{http://search.yahoo.com/mrss/}"


def _pick_news_image(node: ET.Element, desc_raw: str, base_url: str = "") -> str:
    """挑一张条目封面图；没有就返回空串（列表按「有图才显示」处理）。

    优先 media:content / media:thumbnail，其次 image 类型 enclosure，
    最后从正文 HTML 里取第一张 <img>——很多博客只在 content 里放图。
    """
    candidates: list[str] = []
    for el in node.findall(_MRSS + "content"):
        if (el.attrib.get("medium") or el.attrib.get("type") or "").lower() in {"", "image"} or str(
            el.attrib.get("type", "")
        ).lower().startswith("image/"):
            candidates.append(el.attrib.get("url", ""))
    for el in node.findall(_MRSS + "thumbnail"):
        candidates.append(el.attrib.get("url", ""))
    for el in node.findall(_MRSS + "group"):
        for sub in el.findall(_MRSS + "content"):
            candidates.append(sub.attrib.get("url", ""))
    for el in node.findall("enclosure") + node.findall("{*}enclosure"):
        if (el.attrib.get("type") or "").lower().startswith("image/"):
            candidates.append(el.attrib.get("url") or el.attrib.get("href") or "")
    if not desc_raw:
        desc_raw = (
            node.findtext("description")
            or node.findtext("{*}description")
            or node.findtext("{*}summary")
            or node.findtext("{*}content")
            or ""
        )
    if desc_raw:
        candidates.extend(_NEWS_IMG_SRC_RE.findall(desc_raw))
    for raw_url in candidates:
        url = str(raw_url or "").strip()
        if not url or url.startswith("data:"):
            continue
        if _NEWS_IMG_SKIP_RE.search(urlsplit(url).path or url):
            continue
        return urljoin(base_url, url)
    return ""


# 封面图统一走 wsrv.nl 缩图代理（200px、webp，单张 3~8KB）：既绕开国内直连
# 不出去的图床，也能在服务端用 HEAD 先验活，避免把死链渲染到页面上。
_IMG_PROXY = "https://wsrv.nl/?w=200&h=200&fit=cover&output=webp&url="


def _proxied_image_url(url: str) -> str:
    return _IMG_PROXY + quote(str(url or "").strip(), safe="")


@st.cache_data(ttl=24 * 3600, show_spinner=False)
def _image_alive(proxied_url: str) -> bool:
    """探测代理图能不能真的取回来：优先 GET 取首字节，失败再退回 HEAD。

    只用 HEAD 会被部分上游/CDN 判为不支持而误杀，所以先 Range GET；
    两种情况都失败才算死链。
    """
    common = {"User-Agent": "Mozilla/5.0", "Range": "bytes=0-1"}
    for method, headers, timeout in (("GET", common, 6.0), ("HEAD", {"User-Agent": "Mozilla/5.0"}, 6.0)):
        try:
            req = Request(proxied_url, method=method, headers=headers)
            with urlopen(req, timeout=timeout) as resp:
                status = int(getattr(resp, "status", 200))
                ctype = str(resp.headers.get("Content-Type", ""))
                if status in (200, 206) and ctype.startswith("image/"):
                    return True
        except Exception:
            continue
    return False


def _attach_verified_images(events: list[dict]) -> list[dict]:
    """复制一份事件再挂封面地址，绝不改原对象——否则清空结果会被写进快照，
    下次刷新就永久没有图了（v1.8.1 踩过这个坑）。"""
    targets = [ev for ev in events if str(ev.get("image", "") or "").strip()]
    if not targets:
        return events
    safe: dict[int, str] = {}
    with ThreadPoolExecutor(max_workers=8) as pool:
        futures = [(id(ev), pool.submit(_image_alive, _proxied_image_url(ev["image"]))) for ev in targets]
        for key, fut in futures:
            try:
                ok = bool(fut.result(timeout=10))
            except Exception:
                ok = False
            safe[key] = ok
    out = []
    for ev in events:
        if id(ev) not in safe:
            out.append(ev)
            continue
        clone = dict(ev)
        clone["image"] = _proxied_image_url(ev["image"]) if safe[id(ev)] else ""
        out.append(clone)
    return out


def _news_thumb_html(image: str, cls: str = "news-thumb") -> str:
    """只渲染已验活的图；没有图返回空串，调用方自然不留占位。

    注意：src 里不能做 HTML 实体转义——整段 HTML 还要过一遍 Streamlit 的
    markdown，`&amp;` 会被二次转义成 `&amp;amp;`，代理参数就废了、图全裂。
    这里只把引号转成 %27/%22，`&` 交给浏览器正常解析。
    """
    href = _safe_href(str(image or "").strip())
    if href == "#":
        return ""
    src = href.replace("'", "%27").replace('"', "%22")
    return f"<span class='{cls}'><img src='{src}' alt='' loading='lazy' referrerpolicy='no-referrer'></span>"


# 每日快讯的栏目分类：规则在 core.pure 里，导出脚本与 App 共用同一份。
from core.pure import NEWS_CATEGORIES  # noqa: E402 — re-export for existing callers


def _news_category(ev: dict) -> str:
    """给一条快讯打栏目分类；匹配不上归「行业动态」，保证 5 个分类都有人。"""
    return news_category(ev)


def _parse_feed_items(feed: dict, max_items: int, timeout: float = NEWS_FETCH_TIMEOUT) -> list[dict]:
    source_name = str(feed.get("name", "未知来源"))
    source_url = str(feed.get("url", ""))
    tier = str(feed.get("tier", "B")).upper()
    source_weight = int(feed.get("weight", TIER_WEIGHT.get(tier, 280)))
    region = str(feed.get("region", "INTL")).upper()

    xml_text = _fetch_text(source_url, timeout=timeout)
    root = ET.fromstring(xml_text)
    items: list[dict] = []
    seen_links: set[str] = set()

    # RSS
    channel = root.find("channel") or root.find("{*}channel")
    if channel is not None:
        # NB: "{*}item" also matches namespace-free <item>, so this single query
        # covers both plain RSS and namespaced feeds. Combining findall("item")
        # with findall("{*}item") visits plain-RSS entries TWICE, which used to
        # double every item and inflate heat scores (see issue #9).
        for node in channel.findall("{*}item"):
            title = _strip_html((node.findtext("title") or node.findtext("{*}title") or "").strip())
            link = (node.findtext("link") or node.findtext("{*}link") or "").strip()
            raw_time = (
                node.findtext("pubDate")
                or node.findtext("{*}pubDate")
                or node.findtext("updated")
                or node.findtext("{*}updated")
                or ""
            )
            desc_raw = (
                node.findtext("description")
                or node.findtext("{*}description")
                or node.findtext("summary")
                or node.findtext("{*}summary")
                or node.findtext("content")
                or node.findtext("{*}content")
                or ""
            )
            dt = _parse_news_time(raw_time)
            summary = _truncate(_strip_html(desc_raw), 300)
            image = _pick_news_image(node, desc_raw, source_url)
            if title and link and link not in seen_links:
                seen_links.add(link)
                items.append(
                    {
                        "title": title,
                        "link": link,
                        "image": image,
                        "source": source_name,
                        "tier": tier,
                        "source_weight": source_weight,
                        "region": region,
                        "published_at": _format_news_time(dt),
                        "summary": summary,
                        "timestamp": dt.timestamp() if dt else 0.0,
                    }
                )
            if len(items) >= max_items:
                break
        return items

    # Atom
    for entry in root.findall("{*}entry"):
        title = _strip_html((entry.findtext("{*}title") or "").strip())
        link = ""
        for link_node in entry.findall("{*}link"):
            href = (link_node.attrib.get("href") or "").strip()
            rel = (link_node.attrib.get("rel") or "alternate").strip()
            if href and rel in {"alternate", ""}:
                link = href
                break
        if not link:
            first_link = entry.find("{*}link")
            if first_link is not None:
                link = (first_link.attrib.get("href") or "").strip()
        raw_time = (entry.findtext("{*}published") or entry.findtext("{*}updated") or "").strip()
        desc_raw = (entry.findtext("{*}summary") or entry.findtext("{*}content") or "").strip()
        dt = _parse_news_time(raw_time)
        summary = _truncate(_strip_html(desc_raw), 300)
        image = _pick_news_image(entry, desc_raw, source_url)
        if title and link and link not in seen_links:
            seen_links.add(link)
            items.append(
                {
                    "title": title,
                    "link": urljoin(source_url, link),
                    "image": image,
                    "source": source_name,
                    "tier": tier,
                    "source_weight": source_weight,
                    "region": region,
                    "published_at": _format_news_time(dt),
                    "summary": summary,
                    "timestamp": dt.timestamp() if dt else 0.0,
                }
            )
        if len(items) >= max_items:
            break
    return items


def _active_news_feeds(include_community: bool) -> list[dict]:
    if include_community:
        return AI_NEWS_FEEDS
    return [x for x in AI_NEWS_FEEDS if str(x.get("tier", "B")).upper() != "B"]


def _snapshot_bucket(include_community: bool) -> str:
    return "full" if include_community else "quick"


def _seed_news_snapshot_from_static() -> None:
    """Cloud cold start: seed the runtime cache from a committed snapshot.

    Streamlit Cloud has no persistent writable disk. Without a seed, the
    default news tab blocks the first paint on ~11 RSS fetches (up to ~8s).
    The seed is only a fallback: once a live fetch succeeds the normal
    snapshot writer takes over, and stale seeds expire via the existing TTL.
    """
    if NEWS_SNAPSHOT_PATH.exists():
        return
    # #209: the committed seed lives outside static/ so daily refreshes don't
    # change the CDN-pinned static tree (check_cdn_version.py compares it with
    # the immutable tag). Keep the old path as a one-release fallback.
    seed = BASE_DIR / "news_seed.json"
    if not seed.is_file():
        seed = STATIC_DIR / "news_snapshot_seed.json"
    if not seed.is_file():
        return
    try:
        NEWS_SNAPSHOT_PATH.parent.mkdir(parents=True, exist_ok=True)
        tmp = NEWS_SNAPSHOT_PATH.with_suffix(".seed.tmp")
        tmp.write_bytes(seed.read_bytes())
        tmp.replace(NEWS_SNAPSHOT_PATH)
    except Exception:
        return


def _read_news_snapshot(
    include_community: bool,
    max_age_seconds: int = NEWS_SNAPSHOT_TTL_SECONDS,
    max_per_feed: int | None = None,
) -> list[dict] | None:
    try:
        _seed_news_snapshot_from_static()
        if not NEWS_SNAPSHOT_PATH.exists():
            return None
        raw = json.loads(NEWS_SNAPSHOT_PATH.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            return None
        bucket = _snapshot_bucket(include_community)
        payload = raw.get(bucket, {})
        if not isinstance(payload, dict):
            return None
        # A snapshot produced with different fetch settings (e.g. another
        # "每个来源抓取条数" value) must not be served as-is, otherwise the
        # sidebar sliders silently do nothing until the TTL expires.
        meta = payload.get("meta") or {}
        if (
            max_per_feed is not None
            and meta.get("max_per_feed") is not None
            and int(meta["max_per_feed"]) != int(max_per_feed)
        ):
            return None
        updated_ts = int(payload.get("updated_ts", 0) or 0)
        events = payload.get("events", [])
        if not isinstance(events, list):
            return None
        if max_age_seconds > 0:
            now_ts = int(datetime.now(timezone.utc).timestamp())
            if updated_ts <= 0 or now_ts - updated_ts > max_age_seconds:
                return None
        return [x for x in events if isinstance(x, dict)]
    except Exception:
        return None


def _write_news_snapshot(include_community: bool, events: list[dict], max_per_feed: int | None = None) -> None:
    try:
        NEWS_SNAPSHOT_PATH.parent.mkdir(parents=True, exist_ok=True)
        root: dict = {}
        if NEWS_SNAPSHOT_PATH.exists():
            try:
                old = json.loads(NEWS_SNAPSHOT_PATH.read_text(encoding="utf-8"))
                if isinstance(old, dict):
                    root = old
            except Exception:
                root = {}
        bucket = _snapshot_bucket(include_community)
        payload = {
            "updated_ts": int(datetime.now(timezone.utc).timestamp()),
            "events": events,
        }
        if max_per_feed is not None:
            payload["meta"] = {"max_per_feed": int(max_per_feed)}
        root[bucket] = payload
        tmp_path = NEWS_SNAPSHOT_PATH.with_suffix(".tmp")
        tmp_path.write_text(json.dumps(root, ensure_ascii=False), encoding="utf-8")
        tmp_path.replace(NEWS_SNAPSHOT_PATH)
        cache_fn = globals().get("fetch_ai_news")
        if cache_fn is not None and hasattr(cache_fn, "clear"):
            cache_fn.clear()
    except Exception:
        return


def _install_news_auto_refresh(active_tab: str, interval_ms: int = NEWS_AUTO_REFRESH_INTERVAL_MS) -> None:
    # Deprecated: news auto-refresh now runs server-side via
    # st.fragment(run_every=...) in _render_news_body. A full-page reload here
    # used to wipe every filter (keyword, sources, time window, sliders) every
    # 30 minutes, because reload = brand-new Streamlit session (issue #10).
    return None


def _bump_news_nonce_if_new_window(window_seconds: int = NEWS_AUTO_REFRESH_INTERVAL_SECONDS) -> None:
    # Force one pull when entering a new 30-minute window.
    bucket = int(datetime.now(timezone.utc).timestamp() // max(1, int(window_seconds)))
    prev_bucket = st.session_state.get("news_auto_pull_bucket")
    st.session_state["news_auto_pull_bucket"] = bucket
    if prev_bucket is not None and int(prev_bucket) != bucket:
        st.session_state["news_nonce"] = int(st.session_state.get("news_nonce", 0)) + 1


@st.cache_data(show_spinner=False, ttl=900)
def _read_qa_news_hub_seed() -> list[dict]:
    """Read the committed compact export of qa-news-hub subscription articles."""
    try:
        raw = json.loads(QA_NEWS_HUB_SEED_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    articles = raw.get("articles") if isinstance(raw, dict) else raw
    return [x for x in articles if isinstance(x, dict)] if isinstance(articles, list) else []


def _fetch_qa_news_hub_articles() -> list[dict]:
    """Prefer a live qa-news-hub API when configured, otherwise use the seed.

    Streamlit Cloud has no access to the developer's localhost, so the seed is
    the reliable default. Setting QA_NEWS_HUB_API_URL enables fresh pulls.
    """
    seed = _read_qa_news_hub_seed()
    base = os.environ.get(QA_NEWS_HUB_API_ENV, "").strip().rstrip("/")
    if not base:
        return seed
    collected: list[dict] = []
    try:
        page = 1
        while len(collected) < QA_NEWS_HUB_MAX_ITEMS and page <= 10:
            url = f"{base}/articles?" + urlencode({"page": page, "page_size": 50, "sort": "latest"})
            payload = json.loads(_fetch_text(url, timeout=QA_NEWS_HUB_TIMEOUT))
            entity = payload.get("entity") if isinstance(payload, dict) else None
            items = entity.get("items") if isinstance(entity, dict) else None
            if not isinstance(items, list) or not items:
                break
            collected.extend(
                x for x in items
                if isinstance(x, dict) and str(x.get("via_subscription") or "").strip()
            )
            if len(items) < 50:
                break
            page += 1
    except Exception:
        return seed
    return collected[:QA_NEWS_HUB_MAX_ITEMS] if collected else seed


def load_qa_news_hub_items() -> list[dict]:
    """qa-news-hub subscription articles in the same shape as RSS raw items."""
    return qa_news_hub_items(
        _fetch_qa_news_hub_articles(),
        limit=QA_NEWS_HUB_MAX_ITEMS,
    )


def _merge_subscription_events(events: list[dict], hub_items: list[dict]) -> list[dict]:
    """Add subscription-only events to a snapshot without duplicating stories."""
    if not hub_items:
        return events
    seen_urls = {normalize_news_url(str(ev.get("link") or "")) for ev in events}
    seen_titles = {_normalize_title(str(ev.get("title") or "")) for ev in events}
    fresh: list[dict] = []
    for item in hub_items:
        url_key = normalize_news_url(str(item.get("link") or ""))
        title_key = _normalize_title(str(item.get("title") or ""))
        if (url_key and url_key in seen_urls) or (title_key and title_key in seen_titles):
            continue
        if url_key:
            seen_urls.add(url_key)
        if title_key:
            seen_titles.add(title_key)
        fresh.append(item)
    if not fresh:
        return events
    combined = list(events) + _build_news_events(fresh)
    for idx, ev in enumerate(combined, start=1):
        if str(ev.get("id", "")) != f"ev_{idx}":
            clone = dict(ev)
            clone["id"] = f"ev_{idx}"
            combined[idx - 1] = clone
    return combined


@st.cache_data(show_spinner=False, ttl=900)
def fetch_ai_news(max_per_feed: int, include_community: bool = False, nonce: int = 0) -> tuple[list[dict], list[str]]:
    _ = nonce  # cache-buster by refresh button
    all_items: list[dict] = []
    errors: list[str] = []
    hub_items = load_qa_news_hub_items()

    # Fast path: reuse fresh local snapshot when user did not force refresh.
    if nonce == 0:
        snapshot_events = _read_news_snapshot(
            include_community=include_community,
            max_age_seconds=NEWS_SNAPSHOT_TTL_SECONDS,
            max_per_feed=max_per_feed,
        )
        if snapshot_events:
            return _merge_subscription_events(snapshot_events, hub_items), []
        stale_snapshot_events = _read_news_snapshot(
            include_community=include_community,
            max_age_seconds=NEWS_STALE_SNAPSHOT_MAX_AGE_SECONDS,
        )
        if stale_snapshot_events:
            return (
                _merge_subscription_events(stale_snapshot_events, hub_items),
                [STALE_NEWS_SNAPSHOT_MARK],
            )

    feeds = _active_news_feeds(include_community=include_community)
    if not feeds:
        return _build_news_events(hub_items), []

    max_workers = min(NEWS_FETCH_MAX_WORKERS, max(1, len(feeds)))
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        future_map = {executor.submit(_parse_feed_items, feed, max_per_feed): feed for feed in feeds}
        for future in as_completed(future_map):
            feed = future_map[future]
            name = str(feed.get("name", "未知来源"))
            try:
                all_items.extend(future.result())
            except Exception as exc:
                errors.append(f"{name} 抓取失败：{exc}")
    merged_items = dedupe_news_items(
        sorted(
            all_items + hub_items,
            key=lambda x: float(x.get("timestamp", 0) or 0),
            reverse=True,
        )
    )
    events = _build_news_events(merged_items)
    if events:
        _write_news_snapshot(include_community=include_community, events=events, max_per_feed=max_per_feed)
        return events, errors

    # Fallback: if all sources fail, return latest snapshot (even stale).
    fallback_events = _read_news_snapshot(
        include_community=include_community,
        max_age_seconds=NEWS_STALE_SNAPSHOT_MAX_AGE_SECONDS,
    )
    if fallback_events:
        return _merge_subscription_events(fallback_events, hub_items), errors
    return events, errors


def _default_tab(data: dict) -> str:
    """#169: 门面栏目优先；配错数据时才退回列表首项。"""
    tabs = [str(x) for x in (data.get("tabs") or [])]
    if DEFAULT_TAB in tabs:
        return DEFAULT_TAB
    return tabs[0] if tabs else AI_NEWS_TAB


def ensure_state(data: dict) -> None:
    st.session_state.setdefault("active_tab", _default_tab(data))
    st.session_state.setdefault("search", "")
    st.session_state.setdefault("category_by_tab", {})
    st.session_state.setdefault("news_nonce", 0)
    st.session_state.setdefault("news_nonce_applied", 0)
    st.session_state.setdefault("skillhot_nonce", 0)
    st.session_state.setdefault("skillhot_nonce_applied", 0)
    st.session_state.setdefault("url_state_initialized", False)

    tabs = data.get("tabs", [])
    if st.session_state["active_tab"] not in tabs and tabs:
        st.session_state["active_tab"] = _default_tab(data)

    ann_sections = data.get("announcement", {}).get("sections", [])
    default_ann = ann_sections[0]["id"] if ann_sections else ""
    st.session_state.setdefault("ann_section", default_ann)
    if not bool(st.session_state.get("url_state_initialized")):
        _hydrate_state_from_query(data)
        st.session_state["url_state_initialized"] = True



# Streamlit page CSS is a static style block. Extracted from render_header
# so the render function stays readable (architecture issue #116).
_HEADER_CSS = r"""
        <style>
        /* #290: 设计系统 token 单一真相源——与静态站 styles.css 同源。
           快报等组件统一用 var(--token) 取值；深色由 data-theme 变量覆盖驱动，
           逐条 !important 覆盖仅保留语义例外。fallback 保留以兼容外置 CSS 未更新时。 */
        :root {
            --color-bg: #f9f9f9;
            --color-surface: #ffffff;
            --color-surface-raised: #ffffff;
            --color-text: #282a2d;
            --color-text-muted: #646c75;
            --color-text-faint: #8a9199;
            --color-border: rgba(0, 0, 0, 0.125);
            --color-primary: #5961f9;
            --color-primary-strong: #4b52e0;
            --color-primary-soft: #eef0ff;
            --color-primary-soft-text: #4b52e0;
            --color-accent: #ee9ae5;
            --color-accent-soft: #fdf0fb;
            --color-error: #b42318;
            --color-focus: #5961f9;
            --text-xs: 0.75rem;
            --text-sm: 0.875rem;
            --text-base: 1rem;
            --text-lg: 1.25rem;
            --text-xl: 1.5rem;
            --text-2xl: 2rem;
            --text-3xl: 2.5rem;
            --news-radius-card: 12px;
            --news-radius-shell: 16px;
            --news-shadow-card: 0 0 20px -5px rgba(21, 48, 79, 0.18);
        }
        html[data-theme="dark"], :root[data-theme="dark"] {
            --color-bg: #2c2e2f;
            --color-surface: #2c2e2f;
            --color-surface-raised: #343739;
            --color-text: #e9eaec;
            --color-text-muted: #aeb4ba;
            --color-text-faint: #8b9096;
            --color-border: rgba(255, 255, 255, 0.12);
            --color-primary: #9aa2ff;
            --color-primary-strong: #b6bbff;
            --color-primary-soft: rgba(154, 162, 255, 0.16);
            --color-primary-soft-text: #c3c8ff;
            --color-accent: #f0aee7;
            --color-accent-soft: rgba(240, 174, 231, 0.14);
            --color-error: #f2887c;
            --color-focus: #9aa2ff;
        }
        /* #290 无障碍：键盘焦点环全局可见（仅键盘触发，不干扰鼠标点击） */
        :where(a, button, input, select, textarea, [role="button"], [tabindex]):focus-visible {
            outline: 2px solid var(--color-focus, #5961f9) !important;
            outline-offset: 2px !important;
        }
        /* #290 无障碍：系统开启「减少动态效果」时停掉跑马灯与卡片位移动效 */
        @media (prefers-reduced-motion: reduce) {
            .breaking-track { animation: none !important; }
            .breaking-ticker { overflow-x: auto; scrollbar-width: thin; }
            .hot-card, .countdown-card, .agent-hot-card { transition: none !important; transform: none !important; }
        }
        /* #111: no external webfont @import — it is render-blocking and timed
           out at ~30s on CN networks. System fonts render with zero network
           cost, matching the static build's font stack. */
        /* #137: 顶部渐变光斑，纯 CSS 两层 radial-gradient，深色模式自动收敛。 */
        .stApp > header + div::before,
        [data-testid="stAppViewContainer"]::before {
            content: "";
            position: fixed;
            top: 0;
            left: 0;
            right: 0;
            height: 420px;
            z-index: 0;
            pointer-events: none;
            background:
                radial-gradient(34% 62% at 12% -6%, rgba(255, 138, 76, 0.30), transparent 72%),
                radial-gradient(30% 54% at 88% -8%, rgba(25, 169, 191, 0.24), transparent 70%);
        }

        @media (prefers-color-scheme: dark) {
            [data-testid="stAppViewContainer"]::before {
                background:
                    radial-gradient(34% 62% at 12% -6%, rgba(255, 138, 76, 0.16), transparent 72%),
                    radial-gradient(30% 54% at 88% -8%, rgba(25, 169, 191, 0.14), transparent 70%);
            }
        }

        .stApp, .stApp * {
            font-family: -apple-system, BlinkMacSystemFont, "PingFang SC", "Microsoft YaHei", "Noto Sans SC", sans-serif;
        }

        /* Keep Streamlit/Material icon glyph fonts untouched, avoid showing icon names as text. */
        .material-symbols-rounded,
        .material-symbols-outlined,
        .material-icons,
        .material-icons-round,
        .material-icons-outlined,
        [data-testid="stIconMaterial"],
        [data-testid="stIconMaterial"] *,
        [data-testid="stSidebarCollapseButton"] *,
        [data-testid="collapsedControl"] * {
            font-family: "Material Symbols Rounded", "Material Symbols Outlined", "Material Icons", "Noto Sans Symbols" !important;
            font-style: normal !important;
            font-weight: 400 !important;
            line-height: 1 !important;
            letter-spacing: normal !important;
            text-transform: none !important;
            white-space: nowrap !important;
            direction: ltr !important;
            -webkit-font-smoothing: antialiased;
            font-feature-settings: "liga" 1;
            font-variation-settings: "FILL" 0, "wght" 400, "GRAD" 0, "opsz" 24;
        }

        .main-title {
            font-size: clamp(1.8rem, 3.2vw, 2.5rem);
            line-height: 1.1;
            font-weight: 800;
            letter-spacing: 0.01em;
            margin-bottom: 0.35rem;
            color: #1a2433;
        }

        .subtitle {
            color: #556070;
            margin-bottom: 1.1rem;
            font-size: 0.98rem;
        }

        .hero-shell {
            border-radius: 20px;
            border: 1px solid #d8e3ef;
            background: linear-gradient(120deg, rgba(255, 255, 255, 0.92), rgba(245, 252, 255, 0.92) 44%, rgba(255, 246, 236, 0.92));
            box-shadow: 0 16px 34px rgba(26, 36, 51, 0.08);
            padding: 22px 20px;
            margin-bottom: 0.8rem;
            position: relative;
            overflow: hidden;
        }

        .hero-shell:before {
            content: "";
            position: absolute;
            inset: 0;
            background:
                radial-gradient(circle at 86% 10%, rgba(255, 155, 95, 0.2), transparent 40%),
                radial-gradient(circle at 10% 0%, rgba(82, 184, 205, 0.17), transparent 36%);
            pointer-events: none;
        }

        .hero-shell > * {
            position: relative;
            z-index: 1;
        }

        .hero-kicker {
            display: inline-block;
            border: 1px solid #bfd8ec;
            border-radius: 999px;
            padding: 3px 10px;
            font-size: 0.74rem;
            color: #2f5f87;
            background: #f3faff;
            margin-bottom: 10px;
        }

        .stApp {
            background:
                radial-gradient(circle at 0% 0%, #ffe6cf 0, transparent 32%),
                radial-gradient(circle at 100% 12%, #daf3f8 0, transparent 30%),
                #f4f7fb;
        }

        [data-testid="stSidebar"] {
            background: linear-gradient(180deg, #f9fcff, #f4f9ff);
            border-right: 1px solid #d6e3f1;
        }

        [data-testid="stSidebar"] .stRadio > label p {
            font-weight: 600;
            color: #223447;
        }

        .stRadio [role="radiogroup"] label {
            background: #ffffff;
            border: 1px solid #d7e5f2;
            border-radius: 11px;
            padding: 8px 10px;
            margin-bottom: 8px;
            transition: 0.18s ease;
        }

        .stRadio [role="radiogroup"] label:hover {
            border-color: #7db2df;
            box-shadow: 0 4px 14px rgba(28, 111, 173, 0.12);
        }

        .subtag-wrap {
            border: 1px solid #d6e5f2;
            border-radius: 13px;
            background: linear-gradient(165deg, #ffffff, #f5faff);
            padding: 10px 12px 8px;
            margin-bottom: 10px;
        }

        .subtag-kicker {
            font-size: 0.74rem;
            color: #55748f;
            font-weight: 700;
            margin-bottom: 6px;
        }

        .subtag-path {
            font-size: 0.8rem;
            color: #6a839a;
            margin-top: 4px;
        }

        [data-testid="stPills"] [role="radiogroup"] {
            gap: 6px;
            row-gap: 7px;
        }

        [data-testid="stPills"] [role="radiogroup"] label {
            border: 1px solid #cfe1f0;
            border-radius: 999px;
            padding: 5px 11px;
            background: #f3f9ff;
            color: #36536b;
            font-size: 0.8rem;
            font-weight: 700;
            transition: 0.16s ease;
        }

        [data-testid="stPills"] [role="radiogroup"] label:hover {
            border-color: #88b4d9;
            background: #eaf5ff;
        }

        .card-link {
            text-decoration: none !important;
            color: inherit !important;
            display: block;
        }

        /* #137: 卡片网格交给 CSS，列数随容器宽度自适应，不再写死 3 列。 */
        .card-grid {
            display: grid;
            gap: 12px;
            grid-template-columns: repeat(auto-fill, minmax(230px, 1fr));
            align-items: start;
        }

        .card-cell {
            position: relative;
        }

        .card-wrap {
            position: relative;
            background: #ffffff;
            border: 1px solid #d8e4ef;
            border-radius: 14px;
            padding: 12px;
            margin-bottom: 0;
            box-shadow: 0 2px 6px rgba(20, 48, 80, 0.06);
            transition: transform 0.16s ease, box-shadow 0.16s ease, border-color 0.16s ease;
            overflow: visible;
        }

        .card-cell:hover {
            z-index: 20;
        }

        .card-link:hover .card-wrap {
            transform: translateY(-2px);
            border-color: #95bad9;
            box-shadow: 0 12px 22px rgba(20, 48, 80, 0.12);
        }

        .card-top {
            display: flex;
            align-items: center;
            gap: 10px;
            margin-bottom: 6px;
        }

        .card-left {
            display: flex;
            align-items: center;
            gap: 10px;
            min-width: 0;
            flex: 1;
        }

        .card-title-wrap {
            min-width: 0;
        }

        .card-icon {
            width: 36px;
            height: 40px;
            border-radius: 50%;
            border: 0;
            background: rgba(23, 39, 57, 0.07);
            object-fit: contain;
            padding: 4px;
            flex: 0 0 40px;
        }

        .card-icon-fallback {
            width: 36px;
            height: 40px;
            border-radius: 50%;
            border: 0;
            background: rgba(23, 39, 57, 0.07);
            color: #35566f;
            font-weight: 700;
            display: grid;
            place-items: center;
            flex: 0 0 40px;
            font-size: 0.9rem;
        }

        .lucas-badge {
            position: relative;
            width: 52px;
            height: 36px;
            border-radius: 11px;
            border: 1px solid #ffb681;
            background: linear-gradient(135deg, #ff7a2f 0%, #ff9f4a 38%, #19a9bf 72%, #0d8aa6 100%);
            box-shadow: 0 8px 16px rgba(182, 92, 36, 0.32), inset 0 1px 0 rgba(255, 255, 255, 0.36);
            display: flex;
            align-items: center;
            justify-content: center;
            overflow: hidden;
            flex: 0 0 52px;
        }

        .lucas-badge::before {
            content: "";
            position: absolute;
            inset: 0;
            background: linear-gradient(120deg, rgba(255, 255, 255, 0.28), rgba(255, 255, 255, 0) 44%);
            pointer-events: none;
        }

        .lucas-word {
            position: relative;
            z-index: 1;
            font-size: 0.62rem;
            font-weight: 800;
            letter-spacing: 0.11em;
            color: #fffaf4;
            text-shadow: 0 1px 2px rgba(0, 0, 0, 0.3);
            line-height: 1;
        }

        .card-title {
            font-weight: 700;
            font-size: 1.02rem;
            color: #172739;
            line-height: 1.28;
            margin-bottom: 3px;
            white-space: nowrap;
            overflow: hidden;
            text-overflow: ellipsis;
        }

        .card-meta {
            color: #687a8d;
            font-size: 0.8rem;
            white-space: nowrap;
            overflow: hidden;
            text-overflow: ellipsis;
        }

        /* #206 价格/许可徽标（仅供参考） */
        .card-badges{display:flex;flex-wrap:wrap;gap:4px;margin:6px 0}
        /* 迷你卡里徽标脱离文档流固定底部：带/不带标签的卡片等高、文字位置一致 */
        .mini-badges{position:absolute;left:45px;bottom:5px;display:flex;gap:4px;margin:0;max-width:calc(100% - 52px);overflow:hidden;flex-wrap:nowrap}
        .pl-badge{display:inline-block;padding:0 6px;border-radius:6px;font-size:.68rem;line-height:1.45;font-weight:600;border:1px solid transparent}
        .pl-free{background:#e8f6ec;color:#1e7a3c;border-color:#bfe3ca}
        .pl-mix{background:#eef0ff;color:#4c53c9;border-color:#c9ceff}
        .pl-paid{background:#fff2e3;color:#a35b00;border-color:#f4d6a8}
        .pl-open{background:#e9f4ff;color:#175f96;border-color:#bcdcf5}
        .pl-closed,.pl-na{background:#f2f3f5;color:#6b7280;border-color:#dfe2e6}

        .card-category {
            font-size: 0.72rem;
            font-weight: 700;
            color: #205f86;
            background: #edf7ff;
            border: 1px solid #c9e1f4;
            border-radius: 999px;
            padding: 3px 8px;
            white-space: nowrap;
        }

        .card-desc {
            color: #5b6b7c;
            font-size: 0.82rem;
            line-height: 1.45;
            margin-top: 6px;
            display: -webkit-box;
            -webkit-line-clamp: 1;
            line-clamp: 1;
            -webkit-box-orient: vertical;
            overflow: hidden;
        }

        .card-foot {
            display: flex;
            justify-content: space-between;
            align-items: center;
            margin-top: 8px;
            gap: 8px;
        }

        /* Issue #103: card-level feedback entry, sibling of the card anchor. */
        .card-fix-row {
            text-align: right;
            margin-top: 2px;
        }

        .card-fix-row .card-fix,
        .card-fix {
            font-size: 11px;
            color: #5f7083;
            text-decoration: none;
            border: 1px solid #d4e3f3;
            border-radius: 8px;
            padding: 3px 10px;
            background: transparent;
            cursor: pointer;
        }

        .card-fix:hover {
            color: #2563eb;
            border-color: #93b6e8;
        }

        /* #137: 次级信息（标签 / 跳转提示 / 纠错）收进卡片下方的浮层。
           指针设备上 hover 或键盘聚焦时展开，触屏设备保持常驻。 */
        .card-extra {
            display: grid;
            gap: 8px;
            padding: 0 12px 10px;
        }

        @media (hover: hover) and (pointer: fine) {
            .card-extra {
                position: absolute;
                left: 4px;
                right: 4px;
                top: calc(100% - 2px);
                z-index: 21;
                padding: 10px 12px;
                border: 1px solid #d8e4ef;
                border-radius: 12px;
                background: #ffffff;
                box-shadow: 0 16px 28px rgba(20, 48, 80, 0.16);
                opacity: 0;
                visibility: hidden;
                transform: translateY(-6px);
                pointer-events: none;
                transition: opacity 0.16s ease, transform 0.16s ease, visibility 0.16s;
            }

            .card-cell:hover .card-extra,
            .card-cell:focus-within .card-extra {
                opacity: 1;
                visibility: visible;
                transform: translateY(0);
                pointer-events: auto;
            }
        }

        .tags-wrap {
            display: flex;
            flex-wrap: wrap;
            gap: 6px;
        }

        .tag {
            display: inline-block;
            background: #f0f6ff;
            color: #5f7083;
            border: 1px solid #d4e3f3;
            border-radius: 999px;
            padding: 2px 8px;
            font-size: 0.72rem;
        }

        .go-mark {
            font-size: 0.8rem;
            color: #2f8f74;
            font-weight: 700;
        }

        /* 测试工程师常用工具集：引流介绍卡 */
        .toolset-intro {
            background: linear-gradient(135deg, #101a33 0%, #1a2b52 55%, #24356e 100%);
            border: 1px solid #2f4a86;
            border-radius: 18px;
            padding: 22px 24px;
            margin: 6px 0 16px;
            color: #eaf1ff;
            box-shadow: 0 12px 30px rgba(16, 26, 51, 0.22);
        }
        .toolset-top {
            display: flex;
            align-items: center;
            gap: 16px;
            flex-wrap: wrap;
        }
        .toolset-logo {
            width: 64px;
            height: 64px;
            border-radius: 16px;
            background: #0c1430;
            object-fit: cover;
            flex: 0 0 64px;
        }
        .toolset-title {
            font-size: 1.16rem;
            font-weight: 800;
            color: #ffffff;
            line-height: 1.3;
        }
        .toolset-subtitle {
            font-size: 0.9rem;
            color: #9fc4ff;
            margin-top: 2px;
        }
        .toolset-desc {
            margin: 16px 0 0;
            font-size: 0.94rem;
            line-height: 1.7;
            color: #d7e3ff;
        }
        .toolset-points {
            display: flex;
            flex-wrap: wrap;
            gap: 8px;
            margin: 14px 0 0;
        }
        .toolset-point {
            background: rgba(120, 170, 255, 0.14);
            border: 1px solid rgba(140, 185, 255, 0.32);
            border-radius: 999px;
            padding: 4px 12px;
            font-size: 0.8rem;
            color: #cfe0ff;
        }
        .toolset-actions {
            display: flex;
            flex-wrap: wrap;
            gap: 12px;
            margin-top: 20px;
        }
        .toolset-btn {
            display: inline-block;
            text-decoration: none !important;
            padding: 10px 20px;
            border-radius: 10px;
            font-size: 0.92rem;
            font-weight: 700;
            transition: transform 0.16s ease, box-shadow 0.16s ease;
        }
        .toolset-btn:hover {
            transform: translateY(-2px);
        }
        .toolset-btn-primary {
            background: linear-gradient(135deg, #ff7a2f, #ff9f4a);
            color: #fff !important;
            box-shadow: 0 8px 18px rgba(255, 122, 47, 0.32);
        }
        .toolset-btn-secondary {
            background: rgba(255, 255, 255, 0.08);
            color: #dbe8ff !important;
            border: 1px solid rgba(160, 195, 255, 0.34);
        }

        .skillhot-shell {
            border: 1px solid #d8e6f2;
            border-radius: 16px;
            background: linear-gradient(155deg, #ffffff, #f5fbff);
            box-shadow: 0 10px 22px rgba(21, 48, 79, 0.08);
            padding: 12px;
            margin-bottom: 12px;
        }

        .skillhot-head {
            font-size: 1.02rem;
            font-weight: 800;
            color: #1b2e42;
            margin-bottom: 8px;
            display: flex; align-items: baseline; gap: 12px; flex-wrap: wrap;
        }
        .skillhot-status { font-size: 12px; font-weight: 500; color: var(--text-muted, #646c75); }
        /* 与上方热门工具网格贴合成一个看板（#188） */
        .tool-section[data-section="hot"] { margin-bottom: 0; }
        .skillhot-shell { margin-top: 6px; }

        .skillhot-group {
            margin-bottom: 12px;
        }

        .skillhot-group:last-child {
            margin-bottom: 0;
        }

        .skillhot-group-title {
            font-size: 0.86rem;
            color: #45607a;
            font-weight: 800;
            margin-bottom: 8px;
        }

        .skillhot-grid {
            display: grid;
            grid-template-columns: repeat(2, minmax(0, 1fr));
            gap: 10px;
        }

        .skillhot-card {
            border: 1px solid #d9e7f3;
            border-radius: 12px;
            background: #ffffff;
            padding: 10px;
            display: grid;
            gap: 7px;
        }

        .skillhot-top {
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 8px;
        }

        .skillhot-name {
            font-size: 0.92rem;
            font-weight: 800;
            color: #1f3449;
            line-height: 1.3;
        }

        .skillhot-archived {
            display: inline-block;
            margin-left: 6px;
            padding: 1px 6px;
            font-size: 0.66rem;
            font-weight: 700;
            color: #7a7f87;
            background: #eef0f3;
            border: 1px solid #d7dbe0;
            border-radius: 999px;
            vertical-align: middle;
        }

        .skillhot-star {
            font-size: 0.73rem;
            font-weight: 800;
            color: #8b4e1c;
            background: #fff3e8;
            border: 1px solid #ffd2ae;
            border-radius: 999px;
            padding: 2px 8px;
            white-space: nowrap;
        }

        .skillhot-desc {
            color: #4a6178;
            font-size: 0.82rem;
            line-height: 1.45;
        }

        .skillhot-row {
            font-size: 0.78rem;
            color: #5f7488;
            line-height: 1.4;
        }

        .skillhot-row a {
            color: #0f5f95 !important;
            text-decoration: none !important;
            font-weight: 700;
        }

        .skillhot-row a:hover {
            text-decoration: underline !important;
        }

        .skillhot-tags {
            display: flex;
            flex-wrap: wrap;
            gap: 6px;
        }

        .skillhot-tag {
            font-size: 0.72rem;
            color: #597087;
            background: #f1f7ff;
            border: 1px solid #d2e2f2;
            border-radius: 999px;
            padding: 2px 8px;
        }

        /* #290 news pager: 单行经典分页（共N条 ‹ 1 2 3 … 末 › 跳至 [X] 页 确定） */
        .pager-total { font-size: 0.86rem; color: #64748b; white-space: nowrap; }
        .pager-total b { color: #334155; font-weight: 800; }
        .pager-gap { display: inline-block; padding: 0 2px; color: #94a3b8; }
        .pager-jump-label { font-size: 0.82rem; color: #64748b; white-space: nowrap; }
        /* #218: st.columns 默认按权重把列铺满整行，控件之间会拉出巨大空白。
           改为按内容宽度聚拢 + 整体居中，才是经典分页器的紧凑比例。 */
        .stHorizontalBlock:has(.pager-total) {
            align-items: center !important;
            justify-content: center !important;
            gap: 8px !important;
        }
        .stHorizontalBlock:has(.pager-total) > [data-testid="stColumn"] {
            flex: 0 0 auto !important;
            width: auto !important;
            min-width: 0 !important;
        }
        /* #291: 跳页输入框与页码按钮同高、同基线，消除右端整组下沉。
           Streamlit 的 number_input 即使 label_visibility=collapsed，label 仍占位
           （把控件往下推），外层高度也大于普通按钮——这里显式压平。 */
        .stHorizontalBlock:has(.pager-total) > [data-testid="stColumn"]:has([data-testid="stNumberInput"]) {
            min-width: 42px !important;
        }
        .stHorizontalBlock:has(.pager-total) [data-testid="stNumberInput"] {
            max-width: 42px !important;
            height: 28px !important;
            min-height: 28px !important;
            display: flex !important;
            flex-direction: column !important;
            justify-content: center !important;
            margin: 0 !important;
        }
        /* 隐藏 label 占位（collapsed 只隐藏可见性，仍撑高度，导致下沉） */
        .stHorizontalBlock:has(.pager-total) [data-testid="stNumberInput"] label { display: none !important; }
        .stHorizontalBlock:has(.pager-total) [data-testid="stNumberInput"] > div { height: 28px !important; }
        /* React-Aria 内部容器有 40px 最小高度，会把 input 往下推 6px——压平 */
        .stHorizontalBlock:has(.pager-total) [data-testid="stNumberInputContainer"] {
            height: 28px !important;
            min-height: 28px !important;
            align-items: center !important;
        }
        .stHorizontalBlock:has(.pager-total) [data-testid="stNumberInput"] input {
            padding: 0 4px !important;
            text-align: center !important;
            height: 28px !important;
            min-height: 28px !important;
            border-radius: 3px !important;
            font-size: 0.82rem !important;
        }
        .stHorizontalBlock:has(.pager-total) [data-testid="stNumberInput"] button { display: none !important; }
        /* markdown 文字（共N条 / 跳至 / 页）压到按钮行高并垂直居中 */
        .stHorizontalBlock:has(.pager-total) [data-testid="stColumn"] > div {
            display: flex !important;
            align-items: center !important;
            height: 28px !important;
        }
        /* 截图里的方形页码：当前页实底蓝，其余浅灰方块；只作用于含 .pager-total 的那一行 */
        .stHorizontalBlock:has(.pager-total) button[kind] {
            min-width: 28px !important;
            height: 28px !important;
            padding: 0 6px !important;
            border-radius: 3px !important;
            border: 1px solid #e2e8f0 !important;
            background: #f4f5f7 !important;
            color: #475569 !important;
            font-size: 0.82rem !important;
            font-weight: 600 !important;
        }
        .stHorizontalBlock:has(.pager-total) button[kind="primary"] {
            background: #4b52e0 !important;
            border-color: #4b52e0 !important;
            color: #fff !important;
        }
        .stHorizontalBlock:has(.pager-total) button[kind]:disabled {
            background: #fafafa !important;
            color: #cbd5e1 !important;
        }
        /* #220: 筛选标签行——刷新按钮退到标签右端的小号次操作，搜索框独占整行 */
        .news-filter-head {
            font-size: 0.86rem; font-weight: 600; color: #475569; padding-top: 4px;
        }
        .stHorizontalBlock:has(.news-filter-head) button[kind] {
            min-height: 30px !important;
            padding: 3px 10px !important;
            font-size: 0.78rem !important;
            border-radius: 6px !important;
        }

        .news-shell {
            border: 1px solid var(--color-border, #d8e4ef);
            border-radius: var(--news-radius-shell, 16px);
            background: var(--color-surface, #ffffff);
            box-shadow: 0 10px 22px rgba(21, 48, 79, 0.08);
            overflow: hidden;
        }

        .news-head {
            display: flex;
            justify-content: space-between;
            align-items: center;
            gap: 8px;
            padding: 12px 14px;
            border-bottom: 1px solid #e3edf6;
            background: linear-gradient(90deg, #fff4ea, #edf8ff);
        }

        .news-title-main {
            font-size: var(--text-lg, 1.02rem);
            font-weight: 700;
            color: var(--color-text, #1b2e42);
        }

        .news-meta {
            font-size: var(--text-sm, 0.8rem);
            color: var(--color-text-muted, #597086);
        }

        .agent-hot-card {
            border-color: #d1e7f8;
            background: linear-gradient(165deg, #ffffff, #f5fbff);
        }

        .agent-topic-tag {
            display: inline-flex;
            align-items: center;
            border-radius: 999px;
            padding: 3px 9px;
            font-size: 0.72rem;
            font-weight: 800;
            border: 1px solid #bedef3;
            background: linear-gradient(90deg, #edf8ff, #eef5ff);
            color: #2f6488;
            white-space: nowrap;
        }

        .agent-topic-tag.codex {
            border-color: #d5daf9;
            background: linear-gradient(90deg, #f4f1ff, #edf2ff);
            color: #3f4f9a;
        }

        .agent-topic-tag.dual {
            border-color: #ffd2b7;
            background: linear-gradient(90deg, #fff1e6, #eef6ff);
            color: #8f4f22;
        }

        .breaking-wrap {
            margin-bottom: 12px;
            border: 1px solid #f1c9c9;
            border-radius: 12px;
            background: linear-gradient(90deg, #fff5f5, #fffaf8);
            overflow: hidden;
            position: relative;
        }

        .breaking-label {
            position: absolute;
            left: 0;
            top: 0;
            bottom: 0;
            width: 82px;
            display: flex;
            align-items: center;
            justify-content: center;
            font-size: 0.74rem;
            font-weight: 800;
            color: #9c1b1b;
            background: linear-gradient(90deg, #ffd9d9, #fff2f2);
            border-right: 1px solid #f0c7c7;
        }

        .breaking-ticker {
            margin-left: 82px;
            white-space: nowrap;
            overflow: hidden;
            padding: 10px 0;
        }

        .breaking-track {
            display: inline-flex;
            gap: 26px;
            padding-right: 26px;
            animation: breaking-scroll 30s linear infinite;
            will-change: transform;
        }

        .breaking-ticker:hover .breaking-track {
            animation-play-state: paused;
        }

        .breaking-item {
            color: #532323 !important;
            text-decoration: none !important;
            font-size: 0.86rem;
            font-weight: 700;
        }

        .breaking-item:hover {
            text-decoration: underline !important;
            color: #7a1818 !important;
        }

        .breaking-new {
            display: inline-block;
            margin-right: 6px;
            padding: 1px 6px;
            border-radius: 999px;
            /* #290 对比度：#ff4c4c→#d92d20，白字 3.29:1→4.83:1 达 AA */
            background: var(--color-error, #d92d20);
            color: #fff;
            font-size: var(--text-xs, 0.75rem);
            font-weight: 700;
            letter-spacing: 0.03em;
        }

        @keyframes breaking-scroll {
            0% { transform: translateX(0); }
            100% { transform: translateX(-50%); }
        }

        .hot-grid {
            display: grid;
            /* #290 移动优先：默认单列，空间足够时自动扩展为多列，免断点媒体查询 */
            grid-template-columns: repeat(auto-fit, minmax(min(100%, 280px), 1fr));
            gap: 10px;
            padding: 12px;
            background: var(--color-bg, #f7fbff);
        }

        .hot-card {
            display: grid;
            gap: 8px;
            border: 1px solid var(--color-border, #deebf7);
            border-radius: var(--news-radius-card, 12px);
            background: var(--color-surface, #ffffff);
            padding: 10px 11px;
            transition: transform 0.15s ease, box-shadow 0.15s ease, border-color 0.15s ease;
        }

        .hot-card:hover {
            transform: translateY(-1px);
            border-color: #a7c9e8;
            box-shadow: 0 8px 16px rgba(24, 56, 88, 0.12);
        }

        .hot-card-link {
            text-decoration: none !important;
            color: inherit !important;
            display: block;
        }

        .hot-card-link:hover .hot-title {
            color: #0f5f95;
        }

        .hot-top {
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 8px;
        }

        .hot-left {
            display: flex;
            align-items: center;
            gap: 8px;
            min-width: 0;
        }

        .rank-badge {
            width: 28px;
            height: 28px;
            border-radius: 8px;
            background: linear-gradient(135deg, #ff9b62, #ff7a43);
            color: #fff;
            font-size: 0.78rem;
            font-weight: 800;
            display: grid;
            place-items: center;
            flex: 0 0 28px;
            box-shadow: 0 5px 10px rgba(222, 110, 61, 0.28);
        }

        .hot-tier {
            font-size: 0.74rem;
            font-weight: 700;
            color: #2f688d;
            background: #eef7ff;
            border: 1px solid #cfe3f4;
            border-radius: 999px;
            padding: 3px 8px;
            width: fit-content;
            white-space: nowrap;
        }

        .hot-score {
            color: #7a4a19;
            background: #fff3e8;
            border: 1px solid #ffd4af;
            border-radius: 999px;
            padding: 3px 8px;
            font-size: 0.74rem;
            font-weight: 800;
            white-space: nowrap;
        }

        .news-time {
            color: #6e8296;
            font-size: 0.78rem;
            white-space: nowrap;
        }

        .news-link {
            color: #1e3247 !important;
            text-decoration: none !important;
            font-size: 0.95rem;
            font-weight: 700;
            line-height: 1.4;
        }

        .news-link:hover {
            color: #0f5f95 !important;
            text-decoration: underline !important;
        }

        /* #197: Streamlit 的 .stMarkdown p / h3 规则会盖掉类选择器，字号必须
           显式 !important；摘要统一最多三行，超出用省略号截断，卡片高度才齐。 */
        .news-summary {
            color: #4b6177;
            font-size: 0.84rem !important;
            line-height: 1.55;
            display: -webkit-box;
            -webkit-box-orient: vertical;
            -webkit-line-clamp: 3;
            line-clamp: 3;
            overflow: hidden;
        }

        .news-source-line {
            color: #5f7387;
            font-size: 0.78rem;
            line-height: 1.35;
        }

        .hot-tags {
            display: flex;
            flex-wrap: wrap;
            gap: 6px;
        }

        .hot-tag {
            display: inline-flex;
            align-items: center;
            border-radius: 999px;
            padding: 2px 8px;
            font-size: 0.72rem;
            font-weight: 700;
            border: 1px solid #d4e3f3;
            background: #f0f6ff;
            color: #5f7083;
        }

        .hot-tag.just {
            background: #ffecec;
            border-color: #ffc9c9;
            color: #a32a2a;
        }

        .countdown-wrap {
            margin: 12px 0 14px;
            border: 1px solid #dbe8f3;
            border-radius: 14px;
            background: #ffffff;
            overflow: hidden;
            box-shadow: 0 8px 18px rgba(24, 56, 88, 0.08);
        }

        .countdown-head {
            padding: 10px 12px;
            border-bottom: 1px solid #e5eff8;
            background: linear-gradient(90deg, #eef8ff, #fff4eb);
            color: #243b52;
            font-weight: 800;
            font-size: 0.9rem;
        }

        .countdown-grid {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
            gap: 10px;
            padding: 11px;
            background: #f8fbff;
        }

        .countdown-card {
            border: 1px solid #d9e7f3;
            border-radius: 12px;
            background: #ffffff;
            padding: 10px;
            display: grid;
            gap: 7px;
            transition: transform 0.15s ease, box-shadow 0.15s ease, border-color 0.15s ease;
        }

        .countdown-card:hover {
            transform: translateY(-1px);
            border-color: #9fc2e3;
            box-shadow: 0 8px 16px rgba(24, 56, 88, 0.12);
        }

        .countdown-card.soon {
            border-color: #ffc6c6;
            background: linear-gradient(160deg, #fffefe, #fff7f7);
        }

        /* #291: 顶部徽章行固定高度、不换行，避免 tag 折行把卡片撑高导致高度不一 */
        .countdown-top {
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 8px;
            min-height: 22px;
        }

        .countdown-tag {
            display: inline-flex;
            align-items: center;
            border-radius: 999px;
            padding: 2px 8px;
            font-size: 0.72rem;
            font-weight: 700;
            border: 1px solid #d3e3f3;
            background: #eef7ff;
            color: #53718e;
            white-space: nowrap;
            flex: 0 0 auto;
        }

        .countdown-left {
            display: inline-flex;
            align-items: center;
            border-radius: 999px;
            padding: 2px 8px;
            font-size: 0.72rem;
            font-weight: 800;
            border: 1px solid #ffd2b0;
            background: #fff3e8;
            color: #8b4e1c;
            white-space: nowrap;
            flex: 0 0 auto;
            white-space: nowrap;
        }

        /* #291: 发布会标题限 2 行，多个事件卡片高度一致。 */
        .countdown-title {
            font-size: 0.94rem;
            font-weight: 700;
            color: #1d3349;
            line-height: 1.38;
            min-height: calc(0.94rem * 1.38 * 2);
            display: -webkit-box;
            -webkit-box-orient: vertical;
            -webkit-line-clamp: 2;
            line-clamp: 2;
            overflow: hidden;
        }

        .countdown-link {
            text-decoration: none !important;
            color: inherit !important;
            display: block;
        }

        .countdown-link:hover .countdown-title {
            color: #0f5f95;
        }

        .countdown-meta {
            font-size: 0.78rem;
            color: #667f96;
        }

        .countdown-bar {
            height: 8px;
            border-radius: 999px;
            background: #eaf2fa;
            overflow: hidden;
        }

        .countdown-bar > span {
            display: block;
            height: 100%;
            background: linear-gradient(90deg, #ff8c57, #2fa5bc);
            border-radius: 999px;
            min-width: 4px;
        }

        .countdown-foot {
            font-size: 0.75rem;
            color: #7a8ea1;
        }

        /* ===== 参考 ai-bot.cn 每日快讯：hero + 按日期时间轴 ===== */
        /* #214: 刷新按钮从侧栏移到关键词筛选行右侧，做成实底主按钮
           #290: 配色收敛到站点主色紫蓝（原 #2563eb 蓝色），窄屏纵向重排 */
        .stHorizontalBlock:has(input[placeholder*="OpenAI"]) {
            flex-direction: column !important;
            align-items: stretch !important;
            gap: 6px !important;
        }
        @media (min-width: 576px) {
            .stHorizontalBlock:has(input[placeholder*="OpenAI"]) {
                flex-direction: row !important;
                align-items: flex-end !important;
            }
        }
        .stHorizontalBlock:has(input[placeholder*="OpenAI"]) button[kind] {
            min-width: 104px !important;
            min-height: 44px !important;
            height: 44px !important;
            margin-top: 0 !important;
            padding: 0 14px !important;
            border: 1px solid var(--color-primary, #5961f9) !important;
            border-radius: 10px !important;
            background: var(--color-primary, #5961f9) !important;
            color: #fff !important;
            font-size: var(--text-sm, 0.9rem) !important;
            font-weight: 600 !important;
            white-space: nowrap !important;
        }
        .stHorizontalBlock:has(input[placeholder*="OpenAI"]) button[kind]:hover {
            background: var(--color-primary-strong, #4b52e0) !important;
            border-color: var(--color-primary-strong, #4b52e0) !important;
        }
        html[data-theme="dark"] .stHorizontalBlock:has(input[placeholder*="OpenAI"]) button[kind] {
            background: var(--color-primary, #9aa2ff) !important;
            border-color: var(--color-primary, #9aa2ff) !important;
            color: #1c1e1f !important;
        }
        .daily-hero {
            margin: 4px 0 16px;
            padding: 18px 20px 20px;
            border: 1px solid #dbe4f0;
            border-radius: 16px;
            background: #ffffff;
            box-shadow: 0 8px 24px rgba(21, 48, 79, 0.06);
        }
        .daily-hero-head { margin-bottom: 14px; }
        .daily-hero-title {
            font-size: var(--text-xl, 1.55rem);
            font-weight: 700;
            color: var(--color-text, #282a2d);
            line-height: 1.25;
        }
        .daily-hero-meta {
            display: flex;
            flex-wrap: wrap;
            align-items: center;
            gap: 7px;
            margin-top: 8px;
            font-size: var(--text-sm, 0.8rem);
            color: var(--color-text-muted, #646c75);
        }
        .daily-hero-cat {
            display: inline-block;
            padding: 2px 10px;
            border-radius: 999px;
            background: #eef0ff;
            color: #4b52e0;
            font-weight: 600;
        }
        .daily-hero-dot { color: #aeb4ba; }
        .daily-hero-stats { margin-left: auto; color: var(--color-text-muted, #646c75); }
        .daily-banner {
            position: relative;
            display: flex;
            align-items: center;
            gap: 18px;
            min-height: 108px;
            padding: 18px 24px;
            border-radius: 14px;
            overflow: hidden;
            background: linear-gradient(115deg, #5961f9 0%, #7b6cf3 48%, #ee9ae5 100%);
            color: #ffffff;
        }
        .daily-banner::after {
            content: "";
            position: absolute;
            right: -30px;
            bottom: -60px;
            width: 190px;
            height: 190px;
            border-radius: 50%;
            background: rgba(255, 255, 255, 0.14);
        }
        .daily-banner-paper {
            position: relative;
            z-index: 1;
            flex: 0 0 auto;
            display: grid;
            place-items: center;
            width: 78px;
            height: 68px;
            border-radius: 10px;
            background: #ffffff;
            color: #5961f9;
            font-weight: 800;
            font-size: 1.05rem;
            letter-spacing: 1px;
            box-shadow: 0 6px 16px rgba(0, 0, 0, 0.12);
        }
        .daily-banner-copy { position: relative; z-index: 1; display: grid; gap: 6px; }
        .daily-banner-copy b { font-size: var(--text-3xl, 1.7rem); font-weight: 700; letter-spacing: 1px; }
        .daily-banner-copy small { font-size: var(--text-sm, 0.82rem); opacity: 0.94; }
        /* #224: 刷新按钮嵌入横幅右下角——半透明玻璃胶囊，和渐变底同层 */
        .daily-refresh {
            position: absolute;
            z-index: 2;
            right: 22px;
            top: 50%;
            transform: translateY(-50%);
            display: inline-flex;
            align-items: center;
            gap: 8px;
            padding: 9px 16px;
            border: 1px solid rgba(255, 255, 255, 0.55);
            border-radius: 999px;
            background: rgba(255, 255, 255, 0.16);
            -webkit-backdrop-filter: blur(8px);
            backdrop-filter: blur(8px);
            color: #ffffff;
            font-size: var(--text-sm, 0.82rem);
            font-weight: 600;
            letter-spacing: 0.2px;
            cursor: pointer;
            transition: background 0.18s ease, border-color 0.18s ease, transform 0.18s ease;
        }
        .daily-refresh:hover {
            background: rgba(255, 255, 255, 0.28);
            border-color: rgba(255, 255, 255, 0.85);
        }
        .daily-refresh:active { transform: translateY(-50%) scale(0.97); }
        .daily-refresh-spin { font-size: 1.05rem; line-height: 1; }
        .daily-refresh[data-busy="1"] .daily-refresh-spin {
            animation: daily-refresh-spin 0.8s linear infinite;
        }
        @keyframes daily-refresh-spin { to { transform: rotate(360deg); } }
        /* 原生 st.button 保留（nonce+1 的 fragment 刷新靠它），仅视觉隐藏 */
        .st-key-news_refresh {
            position: absolute !important;
            width: 1px !important;
            height: 1px !important;
            padding: 0 !important;
            margin: -1px !important;
            overflow: hidden !important;
            clip: rect(0 0 0 0) !important;
            white-space: nowrap !important;
            border: 0 !important;
        }
        .daily-intro {
            margin: 14px 0 0;
            font-size: var(--text-base, 0.9rem);
            line-height: 1.7;
            color: var(--color-text-muted, #4b5563);
        }

        .daily-digest {
            margin-top: 14px;
            border: 1px solid var(--color-border, #dbe7f2);
            border-radius: var(--news-radius-shell, 14px);
            background: var(--color-surface, #ffffff);
            overflow: hidden;
        }
        /* #NEXT: 每日快讯头 + 分类筛选条重设——去掉大面积渐变和紫实心块，
           改成克制的白底细描边 + 主色下划线激活态，层次更清楚、也更耐看。 */
        .daily-digest-head {
            display: flex; align-items: baseline; flex-wrap: wrap; gap: 10px;
            padding: 16px 20px 14px;
            border-bottom: 1px solid #eef1f6;
            background: #fff;
            color: #2b2f36;
            font-weight: 750;
            font-size: 1.05rem;
            letter-spacing: 0.2px;
        }
        .daily-digest-head::before {
            content: ""; width: 4px; height: 18px; border-radius: 4px;
            background: linear-gradient(180deg, #5961f9, #8b6cf0);
            align-self: center;
        }
        .daily-digest-head span {
            margin-left: 2px;
            font-size: 0.78rem;
            font-weight: 500;
            letter-spacing: 0.2px;
            color: #9aa1ac;
        }
        /* 只作用于「快讯分类」这一组（Streamlit 1.67 把 st.pills 渲染成
           stButtonGroup + 内层 role=radiogroup 的 button），避免影响其他 tab 的筛选器 */
        [data-testid="stButtonGroup"]:has([aria-label="快讯分类"]) {
            padding: 12px 20px 14px;
            background: #fff !important;
            border-bottom: 1px solid #eef1f6;
        }
        [data-testid="stButtonGroup"] [aria-label="快讯分类"][role="radiogroup"] {
            gap: 8px; row-gap: 8px; flex-wrap: wrap;
        }
        [data-testid="stButtonGroup"] [aria-label="快讯分类"][role="radiogroup"] button {
            position: relative;
            border: 1px solid #e6e9f0 !important;
            border-radius: 10px !important;
            padding: 7px 15px 9px !important;
            background: #f8f9fc !important;
            color: #5b6472 !important;
            font-size: 0.84rem !important;
            font-weight: 600 !important;
            box-shadow: none !important;
            transition: background 0.18s ease, color 0.18s ease, border-color 0.18s ease, box-shadow 0.18s ease;
        }
        [data-testid="stButtonGroup"] [aria-label="快讯分类"][role="radiogroup"] button:hover {
            border-color: #c8cdfa !important;
            background: #f0f1ff !important;
            color: #4b52e0 !important;
        }
        [data-testid="stButtonGroup"] [aria-label="快讯分类"][role="radiogroup"] button::after {
            content: ""; position: absolute; left: 15px; right: 15px; bottom: 4px;
            height: 2px; border-radius: 2px; background: transparent;
            transition: background 0.18s ease;
        }
        [data-testid="stButtonGroup"] [aria-label="快讯分类"][role="radiogroup"] button[aria-checked="true"] {
            border-color: #d9dcff !important;
            background: #f0f1ff !important;
            color: #4b52e0 !important;
            font-weight: 700 !important;
            box-shadow: 0 2px 8px rgba(89, 97, 249, 0.08) !important;
        }
        [data-testid="stButtonGroup"] [aria-label="快讯分类"][role="radiogroup"] button[aria-checked="true"]::after {
            background: #5961f9;
        }
        .digest-day { padding: 4px 20px 8px; }
        .digest-day-label {
            display: flex;
            align-items: center;
            gap: 9px;
            margin: 18px 0 6px !important;
            font-size: 1rem !important;
            font-weight: 700 !important;
            line-height: 1.4 !important;
            color: #4b52e0 !important;
        }
        .digest-day-mark {
            display: inline-block;
            width: 10px;
            height: 10px;
            border-radius: 2px;
            background: #5961f9;
        }
        .digest-list { margin: 0; padding: 0; border-left: none; }
        /* #198：每日快讯改成图文卡片行——左图右文，标题放大，底部一行分类/来源/时间 */
        .digest-item {
            display: flex; gap: 16px; align-items: stretch;
            padding: 16px 18px; border-bottom: 1px solid #eef1f6;
            transition: background-color .15s ease;
        }
        .digest-item:last-child { border-bottom: none; }
        .digest-item:hover { background: #fafbff; }
        .digest-body { flex: 1 1 auto; min-width: 0; display: flex; flex-direction: column; gap: 7px; }
        .digest-foot { margin-top: auto; display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
        /* 快讯分类：st.pills 就地切换（fragment 内 rerun，不跳回顶部） */
        [data-testid="stButtonGroup"] [role="radiogroup"] {
            gap: 2px !important; flex-wrap: wrap !important;
            padding: 3px !important; background: #f1f3f5; border-radius: 999px;
            width: fit-content; margin: 0 16px 8px;
        }
        [data-testid="stButtonGroup"] [role="radiogroup"] button {
            min-height: 26px !important; padding: 2px 12px !important;
            border-radius: 999px !important; font-size: .78rem !important; font-weight: 500 !important;
            color: #5f6673 !important; background: transparent !important; border: none !important;
        }
        [data-testid="stButtonGroup"] [role="radiogroup"] button[aria-checked="true"] {
            background: var(--color-primary, #5961f9) !important; color: #fff !important; font-weight: 600 !important;
        }
        html[data-theme="dark"] [data-testid="stButtonGroup"] [role="radiogroup"] { background: #26292e !important; }
        html[data-theme="dark"] [data-testid="stButtonGroup"] [role="radiogroup"] button { color: #8b929a !important; }
        html[data-theme="dark"] [data-testid="stButtonGroup"] [role="radiogroup"] button[aria-checked="true"] {
            background: #5961f9 !important; color: #fff !important;
        }
        html[data-theme="dark"] .digest-cat { background: #2d3160 !important; color: #a9b0ff !important; }
        .digest-cat {
            padding: 2px 9px; border-radius: 999px; background: var(--color-primary-soft, #eef0ff);
            color: var(--color-primary-strong, #5961f9) !important; font-size: var(--text-xs, .72rem); font-weight: 600; white-space: nowrap;
        }
        /* 有封面图才渲染，加载失败/尺寸异常由脚本隐藏，不留破图 */
        .news-thumb {
            flex: 0 0 auto; display: block; border-radius: 10px;
            overflow: hidden; background: #eef2f7;
        }
        .news-thumb img { width: 100%; height: 100%; object-fit: cover; display: block; }
        /* #290 移动优先：基线 96×64，按可用宽度渐进放大，避免 320px 正文被挤 */
        .digest-thumb { flex: 0 0 96px; width: 96px; height: 64px; }
        .hot-card .news-thumb { width: 62px; height: 62px; border-radius: 9px; }
        .hot-body { display: flex; gap: 10px; align-items: flex-start; }
        .hot-main { flex: 1 1 auto; min-width: 0; display: grid; gap: 6px; }
        @media (min-width: 576px) { .digest-thumb { flex-basis: 120px; width: 120px; height: 84px; } }
        @media (min-width: 768px) { .digest-thumb { flex-basis: 160px; width: 160px; height: 100px; } }
        @media (min-width: 992px) { .digest-thumb { flex-basis: 200px; width: 200px; height: 125px; } }
        .digest-item { padding: 14px 12px; gap: 12px; }
        @media (min-width: 576px) { .digest-item { padding: 16px 18px; gap: 16px; } }

        /* #291: 快讯标题限 2 行 + 固定两行高度，卡片底部来源行对齐。 */
        .digest-title {
            margin: 0 !important;
            font-size: var(--text-lg, 1.05rem) !important;
            font-weight: 600 !important;
            line-height: 1.5 !important;
            min-height: calc(1.05rem * 1.5 * 2);
            display: -webkit-box !important;
            -webkit-box-orient: vertical !important;
            -webkit-line-clamp: 2 !important;
            line-clamp: 2 !important;
            overflow: hidden;
        }
        .digest-title a {
            color: var(--color-text, #282a2d) !important;
            text-decoration: none !important;
        }
        .digest-title a:hover { color: var(--color-primary, #5961f9) !important; }
        .digest-summary {
            margin: 0 !important;
            font-size: var(--text-sm, 0.84rem) !important;
            line-height: 1.62;
            color: var(--color-text-muted, #5b636d) !important;
            /* 卡片行内摘要两行足够，超出省略，保证每行高度一致 */
            display: -webkit-box;
            -webkit-box-orient: vertical;
            -webkit-line-clamp: 2;
            line-clamp: 2;
            overflow: hidden;
        }
        .digest-source { font-size: var(--text-xs, 0.75rem) !important; color: var(--color-text-muted, #646c75) !important; }
        .digest-time { margin-left: 6px; color: var(--color-text-muted, #646c75); }
        /* #290 移动优先：daily-hero 基线为窄屏，按 min-width 渐进增强。
           #290 P2 首屏压缩：banner 高度 108→88（窄屏），标题用 text-xl 而非 text-2xl。 */
        .daily-hero { padding: 14px; margin: 4px 0 14px; }
        .daily-hero-title { font-size: var(--text-xl, 1.3rem); }
        .daily-hero-stats { margin-left: 0; flex-basis: 100%; }
        .daily-banner { gap: 12px; padding: 14px 16px; min-height: 88px; }
        .daily-banner-paper { width: 60px; height: 54px; font-size: var(--text-sm, 0.85rem); }
        .daily-banner-copy b { font-size: var(--text-2xl, 1.3rem); }
        .digest-day { padding: 4px 12px 8px; }
        @media (min-width: 576px) {
            .daily-hero { padding: 18px 20px 20px; }
            .daily-hero-title { font-size: var(--text-2xl, 1.55rem); }
            .daily-hero-stats { margin-left: auto; flex-basis: auto; }
            .daily-banner { gap: 18px; padding: 18px 24px; min-height: 100px; }
            .daily-banner-paper { width: 78px; height: 68px; font-size: var(--text-base, 1.05rem); }
            .daily-banner-copy b { font-size: var(--text-3xl, 1.7rem); }
            .digest-day { padding: 4px 20px 8px; }
        }
        /* #224: 窄屏给嵌入刷新按钮让位——缩小胶囊，文案留出右侧安全区 */
        @media (max-width: 575px) {
            .daily-refresh { right: 12px; padding: 7px 11px; font-size: 0.74rem; gap: 5px; }
            .daily-banner-copy { padding-right: 104px; }
        }

        .timeline-wrap {
            margin-top: 14px;
            border: 1px solid #dbe7f2;
            border-radius: 14px;
            background: #ffffff;
            overflow: hidden;
        }

        .timeline-head {
            padding: 10px 12px;
            border-bottom: 1px solid #e5eff8;
            background: #f7fbff;
            color: #2c445a;
            font-weight: 800;
            font-size: 0.9rem;
        }

        .timeline-list {
            display: grid;
            gap: 0;
        }

        .timeline-item {
            padding: 10px 12px;
            border-bottom: 1px solid #edf3f9;
            display: grid;
            gap: 6px;
            transition: background-color 0.15s ease;
        }

        .timeline-item:last-child {
            border-bottom: none;
        }

        .timeline-item:hover {
            background: #fbfdff;
        }

        /* #291: 标题统一最多 2 行 + 固定两行高度，消除长短标题导致的
           卡片高低不齐、底部来源/热度行错位。超出 2 行省略号收尾。 */
        .hot-title {
            font-size: 0.95rem;
            font-weight: 700;
            color: #1e3247;
            line-height: 1.4;
            min-height: calc(0.95rem * 1.4 * 2);
            display: -webkit-box;
            -webkit-box-orient: vertical;
            -webkit-line-clamp: 2;
            line-clamp: 2;
            overflow: hidden;
        }

        .hot-meta-line {
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 8px;
        }

        .timeline-related {
            font-size: 0.78rem;
            color: #7b8fa3;
            padding-left: 4px;
        }

        .rank-badge.rank-1 {
            background: linear-gradient(135deg, #ffd700, #ffb300);
            box-shadow: 0 5px 10px rgba(255, 179, 0, 0.35);
        }

        .rank-badge.rank-2 {
            background: linear-gradient(135deg, #c0c0c0, #9e9e9e);
            box-shadow: 0 5px 10px rgba(158, 158, 158, 0.3);
        }

        .rank-badge.rank-3 {
            background: linear-gradient(135deg, #cd7f32, #b06a28);
            box-shadow: 0 5px 10px rgba(176, 106, 40, 0.3);
        }

        .breaking-hot {
            display: inline-block;
            margin-right: 6px;
            padding: 1px 6px;
            border-radius: 999px;
            background: linear-gradient(90deg, #ff4c4c, #ff6b3d);
            color: #fff;
            font-size: 0.66rem;
            font-weight: 800;
            letter-spacing: 0.03em;
            animation: pulse-hot 1.5s ease-in-out infinite;
        }

        @keyframes pulse-hot {
            0%, 100% { opacity: 1; }
            50% { opacity: 0.65; }
        }

        /* #138 — ai-bot.cn 视觉规格对齐：沿用同一套背景素材、配色和卡片尺寸。 */
        .stApp {
            background: #f9f9f9;
        }

        .stApp > header + div::before,
        [data-testid="stAppViewContainer"]::before {
            height: 550px;
            background: url('__HERO_BG_LIGHT__') center top / cover no-repeat;
        }

        [data-testid="stSidebar"] {
            background: #f0f2f4;
            border-right: 1px solid #e4e7ea;
        }

        .hero-shell {
            border: 0;
            border-radius: 0;
            background: transparent;
            box-shadow: none;
            /* #186: 底部留白和 section 自带的 0.8rem 下边距一起去掉，
               否则和 Streamlit 的 16px flex gap 叠起来，scope 行到搜索框
               会空出近 70px。 */
            padding: 22px 0 0;
            margin: 0 !important;
            text-align: center;
        }

        .hero-shell:before {
            display: none;
        }

        /* #177: hero 背后一层极淡的品牌光斑——参考站首屏的「高级感」主要来自
           这层柔光，而不是加边框或换配色。纯 CSS 伪元素，不动任何 DOM。 */
        .hero-shell {
            position: relative;
        }
        .hero-shell::after {
            content: '';
            position: absolute;
            left: 50%;
            top: -34px;
            width: min(780px, 96%);
            height: 320px;
            transform: translateX(-50%);
            background: radial-gradient(50% 50% at 50% 42%, rgba(124, 131, 255, 0.14), rgba(124, 131, 255, 0) 72%);
            pointer-events: none;
            z-index: 0;
        }
        .hero-shell > * {
            position: relative;
            z-index: 1;
        }

        .hero-badge {
            display: inline-block;
            margin-bottom: 10px;
            padding: 3px 12px;
            border: 1px solid rgba(0, 0, 0, 0.125);
            border-radius: 999px;
            background: #ffffff;
            color: #6c757d;
            font-size: 12px;
            font-weight: 700;
            letter-spacing: 0.03em;
        }

        .hero-logo {
            display: block;
            width: 360px;
            max-width: 100%;
            height: auto;
            margin: 0 auto;
        }

        .hero-shell .main-title {
            margin: 0;
            font-size: 0;
            line-height: 0;
        }

        .hero-shell .subtitle {
            text-align: center;
            color: #6c757d;
            font-size: 14px;
            margin: 6px 0 0;
        }

        /* #138: 静态版 hero 的装饰层——scope 行 / 居中大搜索框 / 搜索引擎 /
           四色入口 / 收录总量 / promo 横幅 / 热门工具标签。搜索框仍是真实
           st.text_input（只改外观），所以 :has() 用 placeholder 前缀精确锁定，
           不会误伤快报/配方/工作台自己的输入框。 */
        .hero-scope {
            display: flex;
            justify-content: center;
            flex-wrap: wrap;
            gap: 2px;
            margin-top: 10px;
            font-size: 14px;
            color: #6c757d;
        }
        .hero-scope .scope-btn {
            padding: 5px 16px;
            border: 0;
            background: transparent;
            color: #6c757d;
            font: inherit;
            text-decoration: none;
            cursor: pointer;
            border-radius: 6px;
        }
        .hero-scope .scope-btn:hover { color: #212529; }
        .hero-scope .scope-btn.active {
            color: #212529;
            font-weight: 600;
            box-shadow: inset 0 -2px 0 #5961f9;
        }

        /* #177: 只有带 hero 的首屏才把搜索框做成居中的窄条；其他栏目的
           搜索框保持铺满（上面那条 :not(:has(.hero-shell)) 负责）。 */
        .stMain:has(.hero-shell) [data-testid="stTextInput"] {
            max-width: 680px;
            margin: 4px auto 0;
        }

        /* #186: hero 容器自身还揣着 section 的收尾留白，加上 flex gap 之后
           scope 行到底下搜索框仍空出 60px+。这里把容器尾巴收掉，让短横线
           到搜索框只留一行呼吸空间。 */
        .stMain:has(.hero-shell) [data-testid="stElementContainer"]:has(.hero-shell) {
            margin-bottom: -22px;
        }
        .stMain:has(.hero-shell) [data-testid="stTextInput"] [data-testid="stWidgetLabel"] {
            display: none;
        }
        .stMain:has(.hero-shell) [data-testid="stTextInput"] [data-testid="stTextInputRootElement"] {
            background: #ffffff;
            border: 1px solid #e3e6ea;
            border-radius: 14px;
            box-shadow: 0 1px 2px rgba(16, 20, 30, 0.05);
        }
        .stMain:has(.hero-shell) [data-testid="stTextInput"] input {
            height: 50px;
            border: 0;
            border-radius: 14px;
            background: transparent;
            color: #212529;
            font-size: 15px;
            padding: 0 18px;
            box-shadow: none;
        }
        .stMain:has(.hero-shell) [data-testid="stTextInput"] input::placeholder {
            color: #9aa1a9;
        }

        .search-engines {
            display: flex;
            justify-content: center;
            flex-wrap: wrap;
            gap: 18px;
            margin-top: 6px;
            font-size: 14px;
            color: #6c757d;
        }
        .search-engines .engine-btn {
            border: 0;
            background: transparent;
            color: #6c757d;
            font: inherit;
            cursor: pointer;
            padding: 2px 4px;
            border-radius: 6px;
        }
        .search-engines .engine-btn:hover { color: #212529; }
        .search-engines .engine-btn.active { color: #212529; font-weight: 600; box-shadow: inset 0 -2px 0 #5961f9; }
        .search-engines .engine-group {
            display: flex;
            justify-content: center;
            flex-wrap: wrap;
            gap: 18px;
        }
        .search-engines .engine-group:not(.active) { display: none; }

        /* #179: 快捷入口回到用户偏好的「四块糖果色方块」版式——白卡里一行四格，
           每格按栏目配色（淡蓝/淡绿/淡粉/淡青），深色下换成同色系深底，不再浅
           底浅字看不清。 */
        .feature-strip {
            display: grid;
            grid-template-columns: repeat(4, minmax(0, 1fr));
            gap: 8px;
            max-width: 880px;
            margin: 18px auto 0;
            padding: 8px;
            background: #ffffff;
            border-radius: 14px;
            box-shadow: 0 1px 3px rgba(24, 28, 40, .06);
        }
        .feature-tile {
            display: inline-flex;
            align-items: center;
            justify-content: center;
            gap: 8px;
            min-height: 52px;
            padding: 0 10px;
            border: 0;
            border-radius: 10px;
            font-size: 15px;
            font-weight: 600;
            text-decoration: none;
            transition: background .15s ease, color .15s ease;
        }
        .feature-tile.blue { background: #e6efff; color: #22407e; }
        .feature-tile.green { background: #e6f4e9; color: #235c33; }
        .feature-tile.pink { background: #fbe8f1; color: #7d2247; }
        .feature-tile.cyan { background: #e2f2f6; color: #1a5563; }
        .feature-tile.blue .feature-mark { color: #2f5fd0; }
        .feature-tile.green .feature-mark { color: #2f7d46; }
        .feature-tile.pink .feature-mark { color: #b3185f; }
        .feature-tile.cyan .feature-mark { color: #14707f; }
        .feature-tile.blue:hover { background: #d8e6ff; }
        .feature-tile.green:hover { background: #d7ecdb; }
        .feature-tile.pink:hover { background: #f7d9e7; }
        .feature-tile.cyan:hover { background: #d2eaef; }
        /* Streamlit 的 a 规则优先级更高，这里用两级选择器把每格的颜色钉死 */
        .feature-strip a.feature-tile.blue { color: #22407e; }
        .feature-strip a.feature-tile.green { color: #235c33; }
        .feature-strip a.feature-tile.pink { color: #7d2247; }
        .feature-strip a.feature-tile.cyan { color: #1a5563; }
        .feature-mark { font-size: 16px; line-height: 1; color: inherit; }

        /* #177: 两条渐变横幅（深蓝→紫、深青→青）在整个页面里最抢眼，
           信息量却最低；降级成一行居中的弱提示，让 hero 只有一条视觉主线。 */
        .promo-banners {
            display: flex;
            justify-content: center;
            flex-wrap: wrap;
            gap: 10px;
            max-width: 680px;
            margin: 14px auto 0;
        }
        .promo-banners span {
            display: inline-flex;
            align-items: center;
            justify-content: center;
            min-height: 26px;
            padding: 0 12px;
            border: 1px solid #eceff2;
            border-radius: 999px;
            background: #fafbfc;
            color: #7b838c;
            font-size: 12px;
            font-weight: 500;
        }
        .promo-a, .promo-b { background: #fafbfc; }

        .section-label { display: flex; align-items: center; margin: 6px 0 12px; }
        .hot-pill {
            display: inline-flex;
            align-items: center;
            min-height: 28px;
            padding: 0 14px;
            border-radius: 999px;
            background: #5961f9;
            color: #ffffff;
            font-size: 14px;
        }

        /* 对比面板是 Streamlit 独有功能（静态版没有），折叠态压薄，
           避免它在热门标签和卡片之间撑出一块显眼的空白。 */
        [data-testid="stExpander"] details {
            border: 0 !important;
            border-radius: 4px !important;
            background: rgba(255, 255, 255, 0.6) !important;
            box-shadow: none !important;
        }
        [data-testid="stExpander"] summary {
            min-height: 32px !important;
            padding: 4px 10px !important;
            font-size: 13px !important;
        }

        .card-grid {
            grid-template-columns: repeat(2, minmax(0, 1fr));
            column-gap: 30px;
            row-gap: 0;
        }

        .card-cell {
            margin-bottom: 24px;
            z-index: auto;
        }

        .card-wrap {
            position: relative;
            height: 70px;
            padding: 15px;
            display: flex;
            align-items: center;
            border: 0;
            border-radius: 4px;
            background: #ffffff;
            box-shadow: 0 0 20px -5px rgba(158, 158, 158, 0.2);
        }

        .card-link:hover .card-wrap {
            transform: none;
            border-color: transparent;
            box-shadow: 0 0 20px -2px rgba(89, 97, 249, 0.28);
        }

        .card-top {
            flex: 1;
            min-width: 0;
            margin: 0;
            align-items: flex-start;
        }

        .card-left {
            display: flex;
            align-items: flex-start;
            gap: 14px;
            width: 100%;
            min-width: 0;
        }

        .card-icon,
        .card-icon-fallback {
            width: 40px;
            height: 40px;
            flex: 0 0 40px;
            padding: 0;
            border: 0;
            border-radius: 50%;
            background: rgba(128, 128, 128, 0.1);
            color: #5961f9;
        }

        .card-title {
            font-size: 14px;
            line-height: 17px;
            font-weight: 700;
            color: #282a2d;
            margin: 0;
        }

        .card-meta {
            display: none;
        }

        .card-desc {
            position: absolute;
            left: 69px;
            right: 15px;
            top: 36px;
            margin: 0;
            font-size: 12px;
            line-height: 18px;
            color: #6c757d;
            display: block;
            white-space: nowrap;
            overflow: hidden;
            text-overflow: ellipsis;
        }

        .card-category {
            border-color: transparent;
            border-radius: 999px;
            background: #5961f9;
            color: #ffffff;
        }

        @media (min-width: 992px) {
            .card-grid {
                grid-template-columns: repeat(4, minmax(0, 1fr));
            }
        }

        @media (min-width: 1200px) {
            .card-grid {
                grid-template-columns: repeat(5, minmax(0, 1fr));
            }
        }

        @media (min-width: 1440px) {
            .card-grid {
                grid-template-columns: repeat(6, minmax(0, 1fr));
            }
        }

        @media (prefers-color-scheme: dark) {
            .stApp > header + div::before,
            [data-testid="stAppViewContainer"]::before {
                background-image: url('__HERO_BG_DARK__');
            }

            .stApp {
                background: #2c2e2f;
            }

            [data-testid="stSidebar"] {
                background: #1f2122;
                border-right-color: #3a3d3f;
            }

            .hero-badge {
                background: #343739;
                border-color: rgba(255, 255, 255, 0.12);
                color: #aeb4ba;
            }

            .hero-scope { color: #aeb4ba; }
            .hero-scope .scope-btn { color: #aeb4ba; }
            .hero-scope .scope-btn:hover { color: #e9eaec; }
            .hero-scope .scope-btn.active { color: #e9eaec; box-shadow: inset 0 -2px 0 #8b91ff; }
            .search-engines { color: #aeb4ba; }
            .search-engines .engine-btn { color: #aeb4ba; }
            .search-engines .engine-btn:hover { color: #e9eaec; }
            .search-engines .engine-btn.active { color: #e9eaec; }
            .feature-strip { background: #1b1e22; }

            .card-wrap {
                background: #343739;
            }

            .card-title,
            .card-desc {
                color: #e9eaec;
            }
        }

        @media (max-width: 768px) {
            .feature-strip { grid-template-columns: repeat(2, minmax(0, 1fr)); }
            .feature-tile { min-height: 48px; font-size: 16px; }
            .promo-banners { grid-template-columns: 1fr; }

            .card-desc {
                min-height: auto;
            }
            .skillhot-grid {
                grid-template-columns: 1fr;
            }
            .hero-shell {
                padding: 16px 14px;
            }
            .breaking-label {
                position: static;
                width: 100%;
                border-right: none;
                border-bottom: 1px solid #f0c7c7;
                padding: 6px 0;
            }
            .breaking-ticker {
                margin-left: 0;
                padding: 8px 0;
            }
            .news-time {
                text-align: left;
            }
        }

        /* 栏目单选按钮改成 ai-bot.cn 的「左侧栏 + 右侧顶栏」文字导航。
           #171: 顶栏内容要藏，但整个 header 不能 display:none——原生
           「« 收起侧栏」后，重新展开的 » 按钮就在 header 里；直接隐藏会让
           用户收起后没有任何入口再打开（只剩一条空白窄条）。改成零高度 +
           子元素 visibility:hidden，展开按钮再单独浮出来。 */
        header[data-testid="stHeader"] {
            display: block !important;
            height: 0 !important;
            min-height: 0 !important;
            background: transparent !important;
            border: 0 !important;
            pointer-events: none !important;
        }
        header[data-testid="stHeader"] > * {
            visibility: hidden !important;
        }

        [data-testid="stSidebar"] {
            width: 220px !important;
            min-width: 220px !important;
        }

        [data-testid="stAppViewContainer"] .block-container {
            max-width: none !important;
            padding: 74px 15px 40px !important;
        }

        [data-testid="stRadioGroup"][aria-label="栏目"] {
            position: fixed;
            top: 0;
            left: 220px;
            right: 0;
            z-index: 1000;
            display: flex;
            flex-wrap: nowrap;
            align-items: center;
            gap: 0;
            width: auto;
            height: 74px;
            /* #192: 汉堡固定在 left:220px、宽 40px（占 220–260px），左边距
               原来只有 16px 会让首个栏目「前线快报」贴到汉堡上。留 60px
              （40px 按钮 + 20px 呼吸区），收起态 integrate 由下方 left 覆盖。 */
            padding: 0 16px 0 60px !important;
            overflow-x: auto;
            /* #177: 固定导航原来没有底色，滚动时正文从导航底下穿过去，
               叠字看着很脏。补一层半透明毛玻璃 + 底部细线。 */
            background: rgba(255, 255, 255, 0.88);
            -webkit-backdrop-filter: blur(14px) saturate(160%);
            backdrop-filter: blur(14px) saturate(160%);
            border-bottom: 1px solid rgba(17, 24, 39, 0.07);
        }

        /* #171: Streamlit 原生收起后，把 header 里的 » 展开按钮浮到左上角，
           顶栏导航同步左移，避免留出 220px 空白。 */
        html.native-sidebar-collapsed header[data-testid="stHeader"] [data-testid="stExpandSidebarButton"] {
            visibility: visible !important;
            pointer-events: auto !important;
            position: fixed !important;
            top: 17px !important;
            left: 12px !important;
            width: 40px !important;
            height: 40px !important;
            display: flex !important;
            align-items: center !important;
            justify-content: center !important;
            border-radius: 10px !important;
            background: #ffffff !important;
            border: 1px solid #d7e5f2 !important;
            box-shadow: 0 2px 8px rgba(16, 20, 30, .08) !important;
            z-index: 1002 !important;
        }
        /* header 的子元素整体 visibility:hidden 会连图标一起藏掉，
           只剩一个空白圆角框（用户眼里就是「一个没内容的方块」）。 */
        html.native-sidebar-collapsed header[data-testid="stHeader"] [data-testid="stExpandSidebarButton"] * {
            visibility: visible !important;
        }
        @media (min-width: 992px) {
            html.native-sidebar-collapsed [data-testid="stRadioGroup"][aria-label="栏目"] {
                left: 60px !important;
            }
            /* 原生收起态下 » 已经负责展开，汉堡再显示就是两个重复入口。 */
            html.native-sidebar-collapsed .sidebar-toggle {
                display: none !important;
            }
            /* #199: 侧栏收成 80px rail 后，导航左缘从 220 变成 80，汉堡必须
               一起左移；否则它停在 220 压在第一个栏目「前线快报」上，左边
               还空出 60px 一条白。 */
            html.sidebar-collapsed .sidebar-toggle {
                left: 80px !important;
            }
        }

        /* 汉堡改成真实按钮：点击可把侧栏收成图标 rail。 */
        [data-testid="stRadioGroup"][aria-label="栏目"]::before {
            display: none;
        }

        /* #183: 侧栏顶部那一块是 Streamlit 自带的「« 收起」区（60px 高 + 16px 间距），
           顶栏已经有汉堡按钮管收起/展开（窄屏还是抽屉入口），这里重复且占着大片空白，
           直接整块不渲染，分类列表整体上移 76px。
           用 html.has-sidebar-toggle 兜底：万一桥接脚本没跑起来，原生按钮仍在，
           不至于让人没有收起入口。 */
        html.has-sidebar-toggle [data-testid="stSidebarHeader"] {
            display: none !important;
        }

        .sidebar-toggle {
            display: inline-grid;
            place-items: center;
            /* #178: 挂在 <html> 上、fixed 对齐顶栏左缘（JS 只读 bar 的位置），
               不再塞进 React 管理的 radio 组。 */
            position: fixed;
            z-index: 1001;
            top: 9px;
            left: 220px;
            width: 40px;
            height: 56px;
            flex: 0 0 40px;
            margin-left: 0;
            padding: 0;
            border: 0;
            background: transparent;
            cursor: pointer;
            color: #6c757d;
        }
        .sidebar-toggle:hover { color: #5961f9; }
        .sidebar-toggle-bars,
        .sidebar-toggle-bars::before,
        .sidebar-toggle-bars::after {
            display: block;
            width: 18px;
            height: 2px;
            background: currentColor;
            border-radius: 1px;
        }
        .sidebar-toggle-bars { position: relative; }
        .sidebar-toggle-bars::before,
        .sidebar-toggle-bars::after {
            content: '';
            position: absolute;
            left: 0;
        }
        .sidebar-toggle-bars::before { top: -6px; }
        .sidebar-toggle-bars::after { top: 6px; }

        /* #215: 快报页没有侧栏——隐藏汉堡、导航贴左，消除红框里的空抽屉入口与留白。 */
        html.news-tab .sidebar-toggle { display: none !important; }
        html.news-tab [data-testid="stRadioGroup"][aria-label="栏目"] {
            left: 0 !important;
            padding-left: 20px !important;
        }
        html.news-tab [data-testid="stAppViewContainer"] .block-container {
            padding-left: 20px !important;
        }

        [data-results-anchor] { scroll-margin-top: 84px; }

        [data-testid="stRadioGroup"][aria-label="栏目"] > div {
            margin: 0 !important;
            padding: 0 !important;
            border: 0 !important;
            border-radius: 0 !important;
            background: transparent !important;
        }

        [data-testid="stRadioGroup"][aria-label="栏目"] label {
            display: flex;
            align-items: center;
            min-height: 74px !important;
            padding: 0 12px !important;
            border: 0 !important;
            border-radius: 0 !important;
            background: transparent !important;
            box-shadow: none !important;
            color: #6c757d !important;
            font-size: 13.5px !important;
            font-weight: 500 !important;
            letter-spacing: 0.01em;
            white-space: nowrap;
        }

        /* #177: 顶栏是纯文字导航，Streamlit 那个原生单选圆点必须先干掉，
           否则会出现「○ AI资源库 ○ Prompt」这种廉价感。 */
        [data-testid="stRadioGroup"][aria-label="栏目"] [data-testid="stRadioOption"] > div > div:first-child {
            display: none !important;
        }
        [data-testid="stRadioGroup"][aria-label="栏目"] [data-testid="stRadioOption"] > div {
            gap: 0 !important;
        }

        [data-testid="stRadioGroup"][aria-label="栏目"] [data-selected="true"] label {
            color: #5961f9 !important;
            font-weight: 600;
            box-shadow: inset 0 -2px 0 #5961f9 !important;
        }

        /* #185: 顶栏这几项是按钮不是链接。个别环境（浏览器扩展、字体回退、
           focus 态）会给 label 里的文字补一条下划线，长度只盖住文字，
           和真正选中的 inset 指示条叠在一起，看着就像两个栏目同时选中。
           这里显式清掉下划线，并把交互反馈补齐：hover 变深、按下下沉、
           rerun 之前先挂 pending 高亮（否则点完要等半秒才有变化，很像没点动）。 */
        [data-testid="stRadioGroup"][aria-label="栏目"] label,
        [data-testid="stRadioGroup"][aria-label="栏目"] label * {
            text-decoration: none !important;
            border-bottom: 0 !important;
            cursor: pointer !important;
        }

        @media (hover: hover) and (pointer: fine) {
            /* 颜色要打到 p 上：深色主题下 Streamlit 给 label 里的 p 单独
               设置了 color，只改 label 会被 p 自己的声明盖掉。 */
            [data-testid="stRadioGroup"][aria-label="栏目"] label:hover,
            [data-testid="stRadioGroup"][aria-label="栏目"] label:hover * {
                color: #3f46d6 !important;
            }
            [data-testid="stRadioGroup"][aria-label="栏目"] [data-selected="true"]:hover label,
            [data-testid="stRadioGroup"][aria-label="栏目"] [data-selected="true"]:hover label * {
                color: #5961f9 !important;
            }
        }

        [data-testid="stRadioGroup"][aria-label="栏目"] label:active {
            transform: translateY(1px);
        }

        /* 点击即时反馈：用伪元素闪一条紫线再自己淡出。
           不直接把颜色/下划线写在 label 上——rerun 之后 React 会把 class
           复制到新节点，而桥接脚本里的定时器随 iframe 重建一起没了，
           残留的高亮会让两个栏目同时「选中」。动画结束后 opacity 归零，
           class 留着也不会有视觉副作用。 */
        @keyframes nav-pending-fade {
            0% { opacity: 0.95; }
            70% { opacity: 0.55; }
            100% { opacity: 0; }
        }

        [data-testid="stRadioGroup"][aria-label="栏目"] label {
            position: relative;
        }

        [data-testid="stRadioGroup"][aria-label="栏目"] label.nav-tab-pending::after {
            content: '';
            position: absolute;
            left: 12px;
            right: 12px;
            bottom: 0;
            height: 2px;
            border-radius: 2px;
            background: #5961f9;
            animation: nav-pending-fade 1.3s ease-out forwards;
        }

        html[data-theme="dark"] [data-testid="stRadioGroup"][aria-label="栏目"] label:hover,
        html[data-theme="dark"] [data-testid="stRadioGroup"][aria-label="栏目"] label:hover * {
            color: #8f98ff !important;
        }
        html[data-theme="dark"] [data-testid="stRadioGroup"][aria-label="栏目"] label.nav-tab-pending::after {
            background: #8f98ff;
        }

        /* 分类快选：目标站是浅灰描边胶囊 + 紫色当前项。 */
        [role="radiogroup"][aria-label$="子标签"] {
            flex-wrap: wrap !important;
            gap: 8px 6px !important;
            border-bottom: 0 !important;
        }

        [role="radiogroup"][aria-label$="子标签"] [role="radio"] {
            display: inline-flex !important;
            flex: 0 0 auto !important;
            min-height: 36px !important;
            padding: 0 14px !important;
            border: 1px solid rgba(0, 0, 0, 0.125) !important;
            border-radius: 999px !important;
            background: #ffffff !important;
            color: #6c757d !important;
            font-size: 13px !important;
            box-shadow: none !important;
        }

        [role="radiogroup"][aria-label$="子标签"] [role="radio"][data-selected="true"] {
            border-color: transparent !important;
            background: #5961f9 !important;
            color: #ffffff !important;
            font-weight: 600;
            box-shadow: none !important;
        }

        [role="radiogroup"][aria-label$="子标签"] [role="radio"] p {
            color: inherit !important;
            margin: 0;
        }

        /* 左侧分类菜单：纵向、贴边、无描边，和 ai-bot.cn 的侧栏一致。 */
        [data-testid="stSidebar"]::before {
            content: '';
            display: block;
            height: 74px;
            background: #ffffff url('__SIDE_LOGO__') 16px center / 156px auto no-repeat;
            border-bottom: 1px solid #e4e7ea;
        }
        /* #217: 品牌名跟随当前栏目——盖住 SVG 里写死的「AI资源库」文字，
           左侧花瓣图标保留；文字由桥接脚本按选中栏目写入。 */
        [data-testid="stSidebar"] .side-brand-overlay {
            position: absolute;
            top: 0;
            /* #221: 必须留在 60px 才能完整盖住 SVG 里写死的「AI资源库」（文字从约 65px 起）。
               图标与文字的间距改用 padding-left 拉开，而不是把遮罩右移露出旧字。 */
            left: 60px;
            right: 0;
            height: 74px;
            display: flex;
            align-items: center;
            padding: 0 12px 0 16px;
            background: #ffffff;
            color: #1f2a44;
            font-size: 1.28rem;
            font-weight: 800;
            letter-spacing: -0.03em;
            white-space: nowrap;
            pointer-events: none;
            z-index: 2;
        }

        [data-testid="stSidebar"] [role="radiogroup"] {
            flex-direction: column !important;
            align-items: stretch !important;
            gap: 0 !important;
            padding: 8px 0 !important;
            overflow: visible !important;
        }

        [data-testid="stSidebar"] [role="radiogroup"] [role="radio"],
        [data-testid="stSidebar"] [role="radiogroup"] [data-testid="stRadioOption"] {
            position: relative;
            display: flex !important;
            flex: 0 0 auto !important;
            align-items: center !important;
            justify-content: flex-start !important;
            width: 204px !important;
            margin: 1.5px 8px !important;
            padding: 10px 14px !important;
            border: 0 !important;
            border-radius: 9px !important;
            background: transparent !important;
            color: #515c6b !important;
            font-size: 14px !important;
            font-weight: 500 !important;
            gap: 14px !important;
            box-shadow: none !important;
        }

        /* Streamlit renders an empty built-in radio dot; replace it with our
           own masked line icon (artwork injected from assets/sidebar-icons.css). */
        [data-testid="stSidebar"] [role="radiogroup"] [data-testid="stRadioOption"] > div > div:first-child {
            display: none !important;
        }

        [data-testid="stSidebar"] [role="radiogroup"] [data-testid="stRadioOption"]::before {
            content: '';
            display: block;
            width: 20px;
            height: 20px;
            flex: 0 0 20px;
            background: #71808f;
            -webkit-mask: var(--side-icon, none) center / contain no-repeat;
            mask: var(--side-icon, none) center / contain no-repeat;
        }

        [data-testid="stSidebar"] [role="radiogroup"] [role="radio"][data-selected="true"],
        [data-testid="stSidebar"] [role="radiogroup"] [data-testid="stRadioOption"][data-selected="true"] {
            background: #e8eaee !important;
            color: #515c6b !important;
            font-weight: 600 !important;
        }

        /* #180: 深色下选中行不能还是浅灰底（对比跳、发白），换深靛底浅字。 */
        html[data-theme="dark"] [data-testid="stSidebar"] [role="radiogroup"] [role="radio"][data-selected="true"],
        html[data-theme="dark"] [data-testid="stSidebar"] [role="radiogroup"] [data-testid="stRadioOption"][data-selected="true"] {
            background: #2d3160 !important;
            color: #d7dbff !important;
        }

        [data-testid="stSidebar"] [role="radiogroup"] [data-testid="stRadioOption"][data-selected="true"]::before {
            background: #5961f9;
        }

        [data-testid="stSidebar"] [role="radiogroup"] [data-testid="stRadioOption"][data-selected="true"]::after {
            content: '›';
            position: absolute;
            right: 12px;
            top: 50%;
            transform: translateY(-50%);
            color: #9aa1a9;
            font-size: 18px;
            font-weight: 400;
        }

        [data-testid="stSidebar"] [role="radiogroup"] p {
            color: inherit !important;
        }

        [data-testid="stSidebar"] [data-testid="stWidgetLabel"] {
            display: none !important;
        }
        /* 上面的全局隐藏是为了侧栏紧凑；但高级设置折叠区里的四个滑块必须
           看到中文标签才知道每个数字控制什么，否则只剩裸数字看不懂。恢复显示。 */
        [data-testid="stSidebar"] [data-testid="stExpander"] [data-testid="stWidgetLabel"] {
            display: block !important;
        }

        @media (prefers-color-scheme: dark) {
            [data-testid="stSidebar"]::before {
                background-image: url('__SIDE_LOGO_DARK__');
            }
        }

        /* 侧栏收起：只留图标 rail，宽度与静态版一致（80px）。 */
        html.sidebar-collapsed [data-testid="stSidebar"] {
            width: 80px !important;
            min-width: 80px !important;
        }
        html.sidebar-collapsed [data-testid="stRadioGroup"][aria-label="栏目"] {
            left: 80px !important;
        }
        html.sidebar-collapsed [data-testid="stSidebar"]::before {
            background: #ffffff url('__SIDE_MARK__') center center / 44px auto no-repeat;
        }
        /* #221: 收起成 80px rail 后品牌区只放花瓣图标，文字必须隐藏——
           否则绝对定位的文字会从 78px 溢出到顶栏，压在「前线快报」等 tab 上。 */
        html.sidebar-collapsed [data-testid="stSidebar"] .side-brand-overlay {
            display: none !important;
        }
        /* #146 收起态对齐：容器左右内边距清零 + 条目 auto 居中，
           否则 56px 的条目会从 x=32 开始，超出 80px 的 rail 显得歪。
           选中项自带的 › 箭头也要藏掉，它会挤压图标导致偏心。 */
        html.sidebar-collapsed [data-testid="stSidebar"] [role="radiogroup"] {
            padding-left: 0 !important;
            padding-right: 0 !important;
            align-items: center !important;
        }
        html.sidebar-collapsed [data-testid="stSidebar"] [role="radiogroup"] [data-testid="stRadioOption"] {
            width: 44px !important;
            min-height: 44px !important;
            margin: 6px auto !important;
            padding: 0 !important;
            justify-content: center !important;
            gap: 0 !important;
        }
        html.sidebar-collapsed [data-testid="stSidebar"] [role="radiogroup"] [data-testid="stRadioOption"]::after {
            display: none !important;
        }
        html.sidebar-collapsed [data-testid="stSidebar"] [role="radiogroup"] [data-testid="stRadioOption"] p {
            display: none !important;
        }
        html.sidebar-collapsed [data-testid="stSidebar"] [role="radiogroup"] [data-testid="stRadioOption"]::before {
            width: 26px;
            height: 26px;
            flex: 0 0 26px;
        }
        html.sidebar-collapsed [data-testid="stSidebar"] [data-testid="stSidebarCollapseButton"] {
            display: none !important;
        }


        /* #144/#159 窄屏（Streamlit 在 <=991 会把侧栏内容裁掉、只留个空占位）：
           这里接管成可控抽屉——默认隐藏在左侧，点顶栏汉堡按钮拉开，带半透明遮罩。
           断点必须覆盖到 991px，和桌面 >=992px 无缝衔接；否则 768~991px 之间
           侧栏既不是抽屉也不是桌面样式，会裸奔成一块空白（用户实测截图）。
           静态版窄屏有 chips 兜底，Streamlit 没有，所以必须给一个能打开的入口。 */
        .aitool-sidebar-backdrop { display: none; }
        @media (max-width: 991px) {
            /* #199: 窄屏的侧栏是覆盖式抽屉（默认 translateX(-100%) 藏在屏外），
               但顶栏导航 left 还停在桌面端的 220px，抽屉收着的时候左上角就
               空出一大块白板。抽屉态下顶栏贴左，60px 左内边距正好给汉堡让位。 */
            [data-testid="stRadioGroup"][aria-label="栏目"] {
                left: 0 !important;
            }
            [data-testid="stSidebar"] {
                position: fixed !important;
                top: 0 !important;
                left: 0 !important;
                height: 100vh !important;
                height: 100dvh !important;
                width: 264px !important;
                min-width: 264px !important;
                transform: translateX(-100%) !important;
                transition: transform .24s ease !important;
                z-index: 1000003 !important;
                box-shadow: 0 16px 44px rgba(15, 20, 32, .2);
            }
            html.sidebar-drawer-open [data-testid="stSidebar"] {
                transform: translateX(0) !important;
            }
            /* 抽屉从左上角盖过来时，汉堡要压在它上面——否则抽屉一开就没有关闭入口了
               （侧栏自带的「«」已经随 header 一起去掉）。抽屉左上角是品牌 logo，
               所以按钮挪到抽屉右上，避免两条紫杠压在 logo 上。 */
            html.sidebar-drawer-open .sidebar-toggle {
                left: 216px !important;
                z-index: 1000004 !important;
            }
            /* 窄屏只留汉堡这一个入口：原生 » 收起，两个按钮会叠在导航上。 */
            html.has-sidebar-toggle header[data-testid="stHeader"] [data-testid="stExpandSidebarButton"] {
                display: none !important;
            }
            .aitool-sidebar-backdrop {
                position: fixed;
                inset: 0;
                background: rgba(16, 20, 30, .36);
                z-index: 1000002;
            }
            html.sidebar-drawer-open .aitool-sidebar-backdrop {
                display: block;
            }
            /* 窄屏不玩 80px 图标 rail，抽屉就是要看完整分类 */
            html.sidebar-collapsed [data-testid="stSidebar"] {
                width: 264px !important;
                min-width: 264px !important;
            }
            /* 抽屉有 264px 宽，品牌文字要回来（覆盖上面的 rail 隐藏规则） */
            html.sidebar-collapsed [data-testid="stSidebar"] .side-brand-overlay {
                display: flex !important;
            }
            html.sidebar-collapsed [data-testid="stRadioGroup"][aria-label="栏目"] {
                left: 0 !important;
            }
            html.sidebar-collapsed [data-testid="stSidebar"] [role="radiogroup"] [data-testid="stRadioOption"] p {
                display: block !important;
            }
        }
        __SIDE_ICONS_CSS__
        /* issue #141: curated sections (hot / latest / category), static parity */
        .tool-section { margin: 4px 0 22px; }
        .section-head { display: flex; align-items: center; gap: 10px; margin: 10px 0 12px; flex-wrap: wrap; }
        .section-pill { display: inline-flex; align-items: center; min-height: 28px; padding: 0 14px; border-radius: 999px; background: var(--color-primary, #5961f9); color: #fff; font-size: 14px; font-weight: 600; }
        .section-pill--clock { background: linear-gradient(100deg, #7c4ddb, #ee9ae5); }
        .section-count { font-size: 12px; color: var(--text-muted, #646c75); }
        /* #188: 热门池按小时轮换，标题右侧给出批次时间。 */
        .section-rotated { font-size: 12px; color: var(--text-muted, #646c75); }
        .tool-section[data-section="hot"] .mini-grid { grid-template-columns: repeat(6, minmax(0, 1fr)); }
        .section-grid { margin-bottom: 8px; }

        /* #145 分类板块：图标 + 名称 + 子分类胶囊（参考站版式） */
        .tool-section--cat { margin: 2px 0 18px; scroll-margin-top: 84px; }
        .tool-section--cat .section-head { gap: 8px; margin: 12px 0 10px; }
        .section-icon {
            width: 17px; height: 17px; flex: 0 0 17px; display: inline-block;
            background: var(--color-primary, #5961f9);
            -webkit-mask: var(--side-icon, none) center / contain no-repeat;
            mask: var(--side-icon, none) center / contain no-repeat;
        }
        .section-title { font-size: 15px; font-weight: 700; color: var(--color-text, #212529); }
        /* #146 参考站版式：胶囊条整体一个浅灰圆角容器，内部 chip 无底色，
           选中项才变主色；右侧「查看更多」和胶囊条同一行。 */
        .section-bar { display: flex; align-items: center; gap: 10px; margin: 0 0 10px; }
        .section-bar-spacer { flex: 1 1 auto; }
        .section-chips {
            display: flex; align-items: center; gap: 2px; padding: 4px;
            border-radius: 999px; background: #f1f3f5;
            overflow-x: auto; max-width: 100%; scrollbar-width: none;
        }
        .section-chips::-webkit-scrollbar { display: none; }
        /* #197: chip 是 <a>，Streamlit 的 .stMarkdown a 会染成蓝色并加下划线，
           这里全部 !important 压回去，做成分段控件：胶囊轨道 + 选中实心主色。 */
        .section-chip {
            display: inline-flex; align-items: center; height: 26px; padding: 0 13px;
            border-radius: 999px; background: transparent; color: #5f6673 !important;
            font-size: 12px; font-weight: 500; line-height: 1;
            text-decoration: none !important; white-space: nowrap;
            transition: background-color 0.15s ease, color 0.15s ease;
        }
        .section-chip:hover { background: #e4e7eb; color: #212529 !important; text-decoration: none !important; }
        .section-chip.active,
        .section-chip.active:hover {
            background: var(--color-primary, #5961f9) !important;
            color: #fff !important; font-weight: 600;
        }
        .section-more {
            font-size: 12px; color: #6b7280 !important; text-decoration: none !important; white-space: nowrap;
        }
        .section-more:hover { color: var(--color-primary, #5961f9) !important; text-decoration: none !important; }

        /* #145 紧凑卡片网格：6 列、细线分隔，像参考站的表格状密排 */
        .mini-grid {
            display: grid;
            grid-template-columns: repeat(auto-fill, minmax(178px, 1fr));
            border-top: 1px solid var(--line, #e9ecef);
            border-left: 1px solid var(--line, #e9ecef);
            border-radius: 10px; overflow: hidden;
        }
        .mini-card {
            position: relative; display: flex; align-items: flex-start; gap: 9px;
            padding: 11px 10px; min-width: 0; min-height: 78px; text-decoration: none; background: #fff;
            border-right: 1px solid var(--line, #e9ecef); border-bottom: 1px solid var(--line, #e9ecef);
            transition: background .15s ease;
        }
        /* 「查看更多」做成参考站那种文字入口（位置由 st.container 右对齐） */
        [data-testid="stElementContainer"]:has(> [data-testid="stButton"]) [data-testid="stButton"] button {
            border: 0; background: transparent; padding: 2px 4px; min-height: 0;
            color: var(--color-primary, #5961f9); font-size: 13px; font-weight: 600;
        }
        [data-testid="stElementContainer"]:has(> [data-testid="stButton"]) [data-testid="stButton"] button:hover {
            background: transparent; color: #3b45e0; text-decoration: underline;
        }
        .mini-card:hover { background: #f8f9fb; }
        .mini-hit { position: absolute; inset: 0; z-index: 1; }
        .mini-fix {
            position: absolute; right: 6px; top: 5px; z-index: 2; opacity: 0;
            padding: 1px 5px; border-radius: 6px; background: rgba(255,255,255,.94);
            color: var(--text-muted, #646c75); font-size: 10px; text-decoration: none;
            transition: opacity .15s ease;
        }
        .mini-card:hover .mini-fix, .mini-fix:focus-visible { opacity: 1; color: var(--color-primary, #5961f9); }
        .mini-icon { width: 26px; height: 26px; flex: 0 0 26px; margin-top: 3px; border-radius: 7px; object-fit: contain; background: #fff; }
        .mini-initial {
            position: absolute; left: 10px; top: 11px; width: 26px; height: 26px; border-radius: 7px;
            display: none; place-items: center; background: #eef0f4; color: #495057;
            font-size: 12px; font-weight: 700;
        }
        .mini-text { display: flex; flex-direction: column; gap: 2px; min-width: 0; }
        .mini-name {
            font-size: 13px; font-weight: 600; color: var(--color-text, #212529);
            overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
        }
        .mini-desc {
            font-size: 11px; line-height: 1.35; color: var(--text-muted, #646c75);
            overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
        }
        .mini-warn {
            position: absolute; right: 6px; top: 6px; width: 6px; height: 6px; border-radius: 50%;
            background: #e8590c;
        }
        /* #177 修 bug：这条原本写 `html:not(.is-home)`，但 is-home 从来没被
           加上过，于是「非首页铺满」对所有页面生效，把 hero 的 680px 居中
           搜索条也拉成了整屏宽——首屏看着最丑的一点就是它。改为只有真正
           没有 hero 的栏目才铺满。 */
        [data-testid="stSidebar"] ~ div .stMain:not(:has(.hero-shell)) [data-testid="stTextInput"] { max-width: 100% !important; }

        /* #160 L2 聚焦头：与静态版同源的光斑/图标/徽章/胶囊，六个次级栏目统一。 */
        .spotlight {
            position: relative; margin: 6px 0 14px; padding: 18px 20px 16px;
            border-radius: 14px;
            background: linear-gradient(100deg, var(--color-primary-soft, #eef0ff) 0%, var(--color-surface, #fff) 46%, var(--color-accent-soft, #fdf0fb) 100%);
            border: 1px solid var(--color-border, rgba(0,0,0,.125));
        }
        .spotlight-row { display: flex; align-items: center; gap: 14px; min-width: 0; }
        .spotlight-copy { min-width: 0; }
        .spotlight-icon {
            width: 34px; height: 34px; flex: 0 0 34px;
            background: var(--color-primary, #5961f9);
            -webkit-mask: var(--side-icon, none) center / contain no-repeat;
            mask: var(--side-icon, none) center / contain no-repeat;
        }
        .spotlight-title { font-size: 20px; font-weight: 800; letter-spacing: -.3px; color: var(--color-text, #282a2d); }
        .spotlight-desc { margin: 3px 0 0; font-size: 14px; color: var(--text-muted, #646c75); }
        .spotlight .cover-badge { margin-left: auto; }
        .spotlight-chips { display: flex; gap: 8px; margin-top: 14px; overflow-x: auto; scrollbar-width: thin; padding-bottom: 4px; }
        .spot-chip {
            flex: 0 0 auto; min-height: 36px; padding: 7px 14px; border-radius: 999px;
            border: 1px solid var(--color-border, rgba(0,0,0,.125)); background: var(--color-surface, #fff);
            color: var(--color-text, #282a2d) !important; font-size: 14px; cursor: pointer; transition: .2s ease;
            text-decoration: none !important; display: inline-flex; align-items: center;
        }
        .spot-chip:hover { border-color: var(--color-border-strong, #adb5bd); transform: translateY(-2px); color: var(--color-text, #282a2d) !important; }
        .spot-chip.active,
        .spot-chip.active:hover { background: var(--color-primary, #5961f9) !important; color: #fff !important; border-color: transparent; font-weight: 600; }
        @media (min-width: 992px) { .spot-chip { min-height: 40px; } }

        /* #153 封面卡：浅色渐变带 + 图标 + 说明 + 右上角徽章 */
        .page-cover {
            position: relative; display: flex; align-items: center; justify-content: space-between;
            gap: 16px; margin: 6px 0 14px; padding: 16px 20px;
            border-radius: 14px;
            background: linear-gradient(100deg, #eef1ff 0%, #f6f1ff 55%, #fdf1fa 100%);
            border: 1px solid #e8eaf6;
        }
        .cover-left { display: flex; align-items: center; gap: 14px; min-width: 0; }
        .cover-icon {
            width: 34px; height: 34px; flex: 0 0 34px; background: var(--color-primary, #5961f9);
            -webkit-mask: var(--side-icon, none) center / contain no-repeat;
            mask: var(--side-icon, none) center / contain no-repeat;
        }
        .cover-title { font-size: 20px; font-weight: 800; color: #1f2a44; letter-spacing: -.3px; }
        .cover-desc { margin: 3px 0 0; font-size: 13px; color: #5c6478; }
        .cover-badge {
            flex: 0 0 auto; padding: 5px 12px; border-radius: 999px;
            background: rgba(255, 255, 255, .8); border: 1px solid #e3e6f3;
            font-size: 12px; color: #4b5563; white-space: nowrap;
        }

        /* #152 非 AI资源库 栏的紧凑页头 */
        .page-head { padding: 18px 4px 10px; }
        .page-head-row { display: flex; align-items: center; gap: 10px; }
        .page-head-icon {
            width: 22px; height: 22px; flex: 0 0 22px; background: var(--color-primary, #5961f9);
            -webkit-mask: var(--side-icon, none) center / contain no-repeat;
            mask: var(--side-icon, none) center / contain no-repeat;
        }
        .page-head-title { font-size: 22px; font-weight: 800; letter-spacing: -.4px; color: var(--color-text, #212529); }
        .page-head-count { font-size: 12px; color: var(--text-muted, #646c75); }
        .page-head-desc { margin: 6px 0 0 32px; font-size: 13px; color: var(--text-muted, #646c75); }

        /* #146 「查看更多」统一成文字入口（原来的描边胶囊已经不用了） */
        .section-more { display: inline-block; margin: 0; padding: 0; border: 0; background: transparent; color: #6b7280; font-size: 12px; font-weight: 500; text-decoration: none; white-space: nowrap; }
        .section-more:hover { background: transparent; color: var(--color-primary, #5961f9); }
        /* Streamlit 端的切换按钮是原生 st.button，居中 placement 与静态端一致 */
        .tool-section + [data-testid="stButton"], .card-grid + [data-testid="stButton"] { display: flex; justify-content: center; margin: 6px auto 18px; }
        .tool-section + [data-testid="stButton"] button, .card-grid + [data-testid="stButton"] button { border-radius: 999px !important; border: 1px solid var(--color-primary, #5961f9) !important; background: transparent !important; color: var(--color-primary, #5961f9) !important; font-size: 13px; }

        /* #158 交互细节：选中目标上方一个向下的小三角、分组下方短横条、
           搜索框右端圆形放大镜。放在样式块末尾，覆盖上面的浅色/深色下划线。 */
        .hero-scope .scope-btn { position: relative; }
        .hero-scope .scope-btn.active { box-shadow: none !important; }
        .hero-scope .scope-btn.active::after {
            content: '';
            position: absolute;
            left: 50%; bottom: 1px;
            transform: translateX(-50%);
            width: 18px; height: 3px;
            border-radius: 3px;
            background: var(--color-primary, #5961f9);
        }
        .search-engines { margin-top: 16px; }
        .search-engines .engine-btn { position: relative; }
        .search-engines .engine-btn.active { box-shadow: none !important; }
        .search-engines .engine-btn.active::before {
            content: '';
            position: absolute;
            top: -11px; left: 50%;
            transform: translateX(-50%);
            width: 0; height: 0;
            border-left: 6px solid transparent;
            border-right: 6px solid transparent;
            border-top: 7px solid var(--color-primary, #5961f9);
        }
        [data-testid="stTextInput"]:has(input[aria-label="搜索"]) { position: relative; }
        /* #247: 放大镜必须相对「输入框根容器」定位——stTextInput 外壳可能带 label /
           额外留白，相对它 right:9px 会把按钮甩到输入框外面（技术资源库截图复现）。 */
        [data-testid="stTextInput"]:has(input[aria-label="搜索"]) [data-testid="stTextInputRootElement"] { position: relative; }
        [data-testid="stTextInput"]:has(input[aria-label="搜索"]) input { padding-right: 58px !important; }
        .st-search-submit {
            position: absolute;
            right: 9px; top: 50%;
            transform: translateY(-50%);
            width: 40px; height: 40px;
            border: 0; border-radius: 50%;
            background: rgba(255, 255, 255, 0.9);
            color: #4b5563;
            cursor: pointer;
            display: grid; place-items: center;
            z-index: 5;
        }
        .st-search-submit::before {
            content: '';
            width: 15px; height: 15px;
            border: 2px solid currentColor;
            border-radius: 50%;
            box-sizing: border-box;
        }
        .st-search-submit::after {
            content: '';
            position: absolute;
            width: 7px; height: 2px;
            background: currentColor;
            border-radius: 2px;
            transform: rotate(45deg);
            margin: 12px 0 0 12px;
        }
        .st-search-submit:hover { filter: brightness(0.94); }
        .st-search-submit:focus-visible { outline: 2px solid #5961f9; outline-offset: 2px; }

        /* #157 侧栏分类树：分类项左图标（已有 ::before mask）+ 右侧 caret，
           展开的子项在圆角容器里缩进。Streamlit 的分类项是 stRadioOption。 */
        [data-testid="stSidebar"] [role="radiogroup"] [data-testid="stRadioOption"] { position: relative !important; }
        [data-testid="stSidebar"] [role="radiogroup"] [data-testid="stRadioOption"].has-subs { padding-right: 34px !important; }
        [data-testid="stSidebar"] [data-selected="true"]::after { display: none !important; }
        .side-caret {
            position: absolute;
            right: 10px; top: 50%;
            transform: translateY(-50%);
            width: 26px; height: 26px;
            border-radius: 8px;
            display: grid; place-items: center;
            cursor: pointer;
            color: #9aa1a9;
            font-size: 16px; line-height: 1;
            user-select: none;
            z-index: 2;
            transition: color .18s ease, background .18s ease;
        }
        .side-caret:hover { background: #eef1ff; color: #5961f9; }
        .side-caret:focus-visible { outline: 2px solid #5961f9; outline-offset: 1px; }
        .side-caret::before { content: '›'; display: block; transition: transform .18s ease; }
        .side-caret.open::before { transform: rotate(90deg); }
        .side-subtree {
            margin: 2px 8px 8px 16px;
            padding: 6px;
            border: 1px solid #e3e6f3;
            border-radius: 12px;
            background: rgba(89, 97, 249, 0.04);
            display: grid; gap: 2px;
        }
        .side-subtree[hidden] { display: none; }
        .side-subtree .side-sub {
            display: block; width: 100%;
            padding: 7px 10px;
            border: 0; border-radius: 8px;
            background: transparent;
            color: #6c757d;
            font-size: 12.5px;
            text-align: left;
            cursor: pointer;
        }
        .side-subtree .side-sub:hover { background: #eef0f3; color: #212529; }
        .side-subtree .side-sub.active { color: #5961f9; font-weight: 600; background: #eef1ff; }

        /* #175 右下角悬浮操作：回到顶部 + 深浅色切换，与静态版同构。
           按钮挂在 <html> 直属子节点（React 根树之外），rerun 不重建。 */
        .aitool-float-actions {
            position: fixed;
            right: 12px;
            bottom: 18px;
            z-index: 1000010;
            display: flex;
            flex-direction: column;
            gap: 8px;
        }
        .aitool-float-btn {
            display: inline-flex;
            align-items: center;
            justify-content: center;
            width: 40px;
            height: 40px;
            padding: 0;
            border: 1px solid #d7e5f2;
            border-radius: 50%;
            background: #ffffff;
            color: #6c757d;
            box-shadow: 0 2px 10px rgba(16, 20, 30, .12);
            cursor: pointer;
            transition: color .15s ease, border-color .15s ease, transform .15s ease;
        }
        .aitool-float-btn:hover { color: #5961f9; border-color: #5961f9; transform: translateY(-1px); }
        .aitool-float-btn[hidden] { display: none; }
        .aitool-float-btn svg { width: 20px; height: 20px; }
        @media (min-width: 641px) {
            .aitool-float-actions { right: 22px; bottom: 26px; gap: 10px; }
            .aitool-float-btn { width: 44px; height: 44px; }
        }

        /* #175 Streamlit 原生组件没有主题变量，深色模式按 testid/类逐项覆盖。
           显式 data-theme 优先于系统偏好；未选择时仍跟随系统（媒体查询）。 */
        html[data-theme="dark"] { color-scheme: dark; }
        html[data-theme="dark"] body,
        html[data-theme="dark"] .stApp,
        html[data-theme="dark"] [data-testid="stAppViewContainer"],
        html[data-theme="dark"] .stMain {
            background: #171a1d !important;
            color: #e6e8ea !important;
        }
        html[data-theme="dark"] [data-testid="stSidebar"] {
            background: #1f2226 !important;
            border-right-color: #343a41 !important;
        }
        html[data-theme="dark"] [data-testid="stSidebar"]::before {
            /* #177: 原来只换了 logo 图，`background` 简写里的白底还留着，
               深色下侧栏顶部是一块突兀的白条。 */
            background-color: #1b1e22;
            background-image: url('__SIDE_LOGO_DARK__');
            border-bottom-color: #2c3037;
        }
        /* #225: 上面这条暗色规则特异性高于亮色的「收起态用纯花瓣 mark」规则，
           导致暗色收起后仍显示带「AI资源库」文字的完整 logo，和亮色收起态不一致。
           这里补一条更高特异性的暗色收起态规则：同样只用花瓣 mark，仅背景换深色。 */
        html[data-theme="dark"].sidebar-collapsed [data-testid="stSidebar"]::before {
            background: #1b1e22 url('__SIDE_MARK__') center center / 44px auto no-repeat;
            border-bottom-color: #2c3037;
        }
        html[data-theme="dark"] [data-testid="stSidebar"] .side-brand-overlay {
            background: #1b1e22;
            color: #e6e8ea;
        }
        html[data-theme="dark"] .news-filter-head { color: #cbd5e1; }
        html[data-theme="dark"] [data-testid="stRadioGroup"][aria-label="栏目"] {
            background: rgba(15, 17, 20, 0.86);
            border-bottom-color: rgba(255, 255, 255, 0.07);
        }
        html[data-theme="dark"] .hero-shell::after {
            background: radial-gradient(50% 50% at 50% 42%, rgba(124, 131, 255, 0.22), rgba(124, 131, 255, 0) 72%);
        }
        html[data-theme="dark"] [data-testid="stSidebar"] p,
        html[data-theme="dark"] [data-testid="stSidebar"] label,
        html[data-theme="dark"] [data-testid="stSidebar"] span {
            color: #c9ced4 !important;
        }
        html[data-theme="dark"] [data-testid="stSidebar"] [data-testid="stSidebarUserContent"] hr {
            border-color: #343a41 !important;
        }
        html[data-theme="dark"] [data-testid="stSidebar"] [data-testid="stRadioOption"] p {
            color: #c9ced4 !important;
        }
        html[data-theme="dark"] [data-testid="stRadioOption"]:has(input:checked) p,
        html[data-theme="dark"] [data-testid="stSidebar"] [data-testid="stRadioOption"]:hover p {
            color: #8f98ff !important;
        }
        html[data-theme="dark"] [data-testid="stTextInput"] input {
            background: #26292e !important;
            color: #e6e8ea !important;
            border-color: #343a41 !important;
        }
        html[data-theme="dark"] [data-testid="stPopoverBody"] {
            background: #26292e !important;
            color: #e6e8ea !important;
            border-color: #343a41 !important;
        }
        html[data-theme="dark"] [data-testid="stBaseButton"] {
            color: #c9ced4 !important;
        }
        html[data-theme="dark"] .stTabs [data-baseweb="tab"] {
            color: #c9ced4 !important;
        }
        html[data-theme="dark"] [data-testid="stPills"] [data-testid="stWidgetLabel"] p {
            color: #c9ced4 !important;
        }
        html[data-theme="dark"] [data-testid="stExpander"] {
            background: #1f2226 !important;
            border-color: #343a41 !important;
        }
        html[data-theme="dark"] [data-testid="stExpander"] details {
            background: #1f2226 !important;
        }
        html[data-theme="dark"] [data-testid="stExpander"] summary,
        html[data-theme="dark"] [data-testid="stExpander"] p {
            color: #c9ced4 !important;
        }
        html[data-theme="dark"] [data-testid="stExpander"] summary > div {
            background: transparent !important;
        }
        html[data-theme="dark"] [data-testid="stDataFrame"], 
        html[data-theme="dark"] [data-testid="stTable"] {
            color: #e6e8ea !important;
        }
        html[data-theme="dark"] [data-testid="stMarkdownContainer"] p,
        html[data-theme="dark"] [data-testid="stMarkdownContainer"] span,
        html[data-theme="dark"] [data-testid="stMarkdownContainer"] li {
            color: #c9ced4 !important;
        }
        html[data-theme="dark"] [data-testid="stCaption"] {
            color: #8b929a !important;
        }
        html[data-theme="dark"] [data-testid="stAlert"] {
            background: #26292e !important;
            color: #c9ced4 !important;
        }
        html[data-theme="dark"] .mini-card {
            background: #22262b !important;
            border-color: #343a41 !important;
            color: #c9ced4 !important;
        }
        html[data-theme="dark"] .mini-card .mini-name { color: #e6e8ea !important; }
        html[data-theme="dark"] .mini-card .mini-meta { color: #8b929a !important; }
        html[data-theme="dark"] .section-chip { background: #26292e !important; border-color: #343a41 !important; color: #c9ced4 !important; }
        html[data-theme="dark"] .section-chip.active { background: #2d3160 !important; color: #a9b0ff !important; border-color: #5961f9 !important; }
        html[data-theme="dark"] .tool-section h2, html[data-theme="dark"] .tool-section h3 { color: #e6e8ea !important; }
        html[data-theme="dark"] .aitool-float-btn { background: #26292e !important; border-color: #343a41 !important; color: #c9ced4 !important; }
        html[data-theme="dark"] .aitool-float-btn:hover { color: #8f98ff !important; border-color: #5961f9 !important; }

        /* #176: 深色盲区补齐——跟随系统深色后这些浅色规则全部需要接管。 */
        html[data-theme="dark"] .news-thumb { background: #262b33 !important; border-color: #343a41 !important; }
        html[data-theme="dark"] .section-chips { background: #26292e !important; }
        html[data-theme="dark"] .section-chip { background: #26292e !important; border-color: transparent !important; color: #8b929a !important; }
        html[data-theme="dark"] .section-chip:hover { color: #c9ced4 !important; }
        html[data-theme="dark"] .section-chip.active { background: #2d3160 !important; color: #a9b0ff !important; border-color: #5961f9 !important; }
        html[data-theme="dark"] .section-count,
        html[data-theme="dark"] .section-title,
        html[data-theme="dark"] .section-more { color: #a9b0c0 !important; }
        html[data-theme="dark"] .mini-card:hover { background: #2b3038 !important; }
        html[data-theme="dark"] .mini-fix { background: #33373d !important; color: #c9ced4 !important; }
        /* #206 深色标签：浅色实底会变成一排白胶囊，改成低饱和描边/半透明填充；
           未收录的条目不显示徽标，这里只剩真正有信息的短标签。 */
        html[data-theme="dark"] .pl-badge { box-shadow: none !important; }
        /* 带上徽标父级提高权重：深色主题里 [stMarkdownContainer] span 的 !important
           灰字 (0,2,2) 会盖掉 html[data-theme="dark"] .pl-free (0,2,1)。 */
        html[data-theme="dark"] .mini-badges .pl-free,
        html[data-theme="dark"] .card-badges .pl-free { background: rgba(76,175,80,.14) !important; color: #7fd39c !important; border-color: rgba(127,211,156,.30) !important; }
        html[data-theme="dark"] .mini-badges .pl-mix,
        html[data-theme="dark"] .card-badges .pl-mix { background: rgba(124,131,255,.14) !important; color: #a9b0ff !important; border-color: rgba(143,152,255,.30) !important; }
        html[data-theme="dark"] .mini-badges .pl-paid,
        html[data-theme="dark"] .card-badges .pl-paid { background: rgba(232,181,106,.12) !important; color: #e8b56a !important; border-color: rgba(232,181,106,.26) !important; }
        html[data-theme="dark"] .mini-badges .pl-open,
        html[data-theme="dark"] .card-badges .pl-open { background: rgba(143,196,234,.12) !important; color: #8fc4ea !important; border-color: rgba(143,196,234,.26) !important; }
        html[data-theme="dark"] .mini-badges .pl-closed,
        html[data-theme="dark"] .card-badges .pl-closed,
        html[data-theme="dark"] .mini-badges .pl-na,
        html[data-theme="dark"] .card-badges .pl-na { background: rgba(255,255,255,.05) !important; color: #9aa1ab !important; border-color: rgba(255,255,255,.10) !important; }
        html[data-theme="dark"] .hero-badge { background: #26292e !important; border-color: rgba(255,255,255,.14) !important; color: #8b929a !important; }
        html[data-theme="dark"] .hero-shell .subtitle { color: #8b929a !important; }
        html[data-theme="dark"] .hero-scope { color: #aeb4ba !important; }
        html[data-theme="dark"] .hero-scope .scope-btn { color: #aeb4ba !important; }
        html[data-theme="dark"] .hero-scope .scope-btn:hover { color: #e9eaec !important; }
        html[data-theme="dark"] .hero-scope .scope-btn.active { color: #e9eaec !important; box-shadow: inset 0 -2px 0 #8b91ff !important; }
        html[data-theme="dark"] .search-box input,
        html[data-theme="dark"] [data-testid="stTextInput"]:has(input[placeholder^="站内工具搜索"]) input {
            background: #26292e !important; border-color: #343a41 !important; color: #e6e8ea !important;
        }
        html[data-theme="dark"] .search-engines { color: #aeb4ba !important; }
        html[data-theme="dark"] .search-engines .engine-btn { color: #aeb4ba !important; }
        html[data-theme="dark"] .search-engines .engine-btn:hover { color: #e9eaec !important; }
        html[data-theme="dark"] .search-engines .engine-btn.active { color: #e9eaec !important; }
        html[data-theme="dark"] .engine-group { background: rgba(38, 41, 46, .9) !important; border-color: #343a41 !important; }
        html[data-theme="dark"] .feature-strip { background: #1b1e22 !important; box-shadow: none !important; }
        html[data-theme="dark"] .feature-strip a.feature-tile.blue { background: #1d2740 !important; color: #b9c6ff !important; }
        html[data-theme="dark"] .feature-strip a.feature-tile.green { background: #1b2b21 !important; color: #b4dcc0 !important; }
        html[data-theme="dark"] .feature-strip a.feature-tile.pink { background: #33202a !important; color: #f3c0d4 !important; }
        html[data-theme="dark"] .feature-strip a.feature-tile.cyan { background: #172a2f !important; color: #b6dde6 !important; }
        html[data-theme="dark"] .feature-tile:hover { filter: brightness(1.15); }
        html[data-theme="dark"] .promo-banners span {
            background: #1b1e22 !important;
            border-color: #262a30 !important;
            color: #79818b !important;
        }
        html[data-theme="dark"] .promo-a, html[data-theme="dark"] .promo-b { background: #1b1e22 !important; }
        /* #177: 首屏搜索框在深色下是深灰面板 + 细描边，不再是半透明黑条。 */
        html[data-theme="dark"] .stMain:has(.hero-shell) [data-testid="stTextInput"] [data-testid="stTextInputRootElement"] {
            background: #1b1e22 !important;
            border-color: #2c3037 !important;
            box-shadow: none !important;
        }
        html[data-theme="dark"] .stMain:has(.hero-shell) [data-testid="stTextInput"] input {
            background: transparent !important;
            color: #e8eaec !important;
        }
        html[data-theme="dark"] .stMain:has(.hero-shell) [data-testid="stTextInput"] input::placeholder {
            color: #79818b !important;
        }
        html[data-theme="dark"] .ann-card { background: #22262b !important; border-color: #343a41 !important; }
        html[data-theme="dark"] .ann-title { color: #8fc7e8 !important; }
        html[data-theme="dark"] .ann-line { color: #c3ccd4 !important; }
        html[data-theme="dark"] .ann-label { color: #7ab8e0 !important; }
        /* 关于我们页深色补全：ann-shell 这套结构此前只有上面旧版 ann-card 的
           文字色覆盖，白底渐变卡片 / 白色条目 / 浅蓝徽标 / 浅蓝页脚全部露白，
           浅字压浅底既不协调也难读。统一按上面的深色体系接管背景与边框。 */
        html[data-theme="dark"] .ann-shell {
            background: linear-gradient(155deg, #22262b 0%, #1b1e22 55%, #20242a 100%) !important;
            border-color: #343a41 !important;
            box-shadow: none !important;
        }
        html[data-theme="dark"] .ann-kicker {
            background: #26292e !important; border-color: #3a4048 !important; color: #8fc7e8 !important;
        }
        html[data-theme="dark"] .ann-intro { color: #c3ccd4 !important; }
        html[data-theme="dark"] .ann-list li {
            background: #1c2024 !important; border-color: #343a41 !important;
        }
        html[data-theme="dark"] .ann-no {
            background: #2d3160 !important; border-color: #5961f9 !important; color: #a9b0ff !important;
        }
        html[data-theme="dark"] .ann-footer {
            background: #1c2024 !important; border-color: #343a41 !important; color: #9aa3ad !important;
        }
        /* 侧栏「内容导航」(关于我们) /「视图」(方案中心) 两组 radio 走 Streamlit
           默认白底，深色下需接管未选中/选中/hover 的背景与边框；「栏目」组有自己
           的样式，不受影响。 */
        html[data-theme="dark"] [data-testid="stRadioGroup"][aria-label="内容导航"] [data-testid="stRadioOption"],
        html[data-theme="dark"] [data-testid="stRadioGroup"][aria-label="视图"] [data-testid="stRadioOption"] {
            background: #26292e !important;
            border-color: #343a41 !important;
        }
        html[data-theme="dark"] [data-testid="stRadioGroup"][aria-label="内容导航"] [data-testid="stRadioOption"][data-selected="true"],
        html[data-theme="dark"] [data-testid="stRadioGroup"][aria-label="视图"] [data-testid="stRadioOption"][data-selected="true"] {
            background: #2d3160 !important;
        }
        html[data-theme="dark"] [data-testid="stRadioGroup"][aria-label="内容导航"] [data-testid="stRadioOption"]:hover,
        html[data-theme="dark"] [data-testid="stRadioGroup"][aria-label="视图"] [data-testid="stRadioOption"]:hover {
            background: #2b3038 !important;
        }
        /* 方案中心深色素养：搜索框 / Prompt 代码块 / 下载按钮 / 折叠面板全是
           Streamlit 原生组件，浅色底 + 深字在深色下白板一片、文字看不清。 */
        html[data-theme="dark"] [data-testid="stTextInputRootElement"] {
            background: #26292e !important;
            border-color: #3a4048 !important;
        }
        html[data-theme="dark"] [data-testid="stTextInput"] input::placeholder {
            color: #79818b !important;
        }
        /* 下拉框/多选框的占位文字（如「选择要对比的来源（最多 3 个）」）默认
           深棕 rgba(47,45,43,.7)，深色下拉底上几乎看不到，统一转浅灰。 */
        html[data-theme="dark"] [data-testid="stSelectbox"] input::placeholder,
        html[data-theme="dark"] [data-testid="stMultiSelect"] input::placeholder,
        html[data-theme="dark"] [data-testid="stSelectbox"] [role="combobox"] [data-baseweb="input"] input::placeholder {
            color: #9aa1ab !important;
            opacity: 1 !important;
        }
        /* 我的工作台：st.info 空状态提示的内层 .stAlertContainer 仍是浅蓝底深蓝字，
           外层 stAlert 覆盖不到它；上传区 section 是 Streamlit 原生米白底。 */
        html[data-theme="dark"] [data-testid="stAlert"] .stAlertContainer {
            background: #26292e !important;
            color: #a9b0ba !important;
            border-color: #3a4048 !important;
        }
        html[data-theme="dark"] [data-testid="stAlert"] .stAlertContainer * {
            color: #a9b0ba !important;
        }
        html[data-theme="dark"] [data-testid="stFileUploader"] section {
            background: #26292e !important;
            border-color: #3a4048 !important;
            color: #c9ced4 !important;
        }
        /* 上传区内「200MB per file · JSON」默认是深棕 rgba(47,45,43,.7)，深色底看不到 */
        html[data-theme="dark"] [data-testid="stFileUploaderDropzoneInstructions"],
        html[data-theme="dark"] [data-testid="stFileUploaderDropzoneInstructions"] * {
            color: #9aa1ab !important;
        }
        html[data-theme="dark"] [data-testid="stCode"] pre {
            background: #1b1e22 !important;
            color: #c9ced4 !important;
        }
        html[data-theme="dark"] [data-testid="stBaseButton-secondary"] {
            background: #26292e !important;
            border-color: #3a4048 !important;
            color: #c9ced4 !important;
        }
        html[data-theme="dark"] [data-testid="stBaseButton-secondary"]:hover {
            background: #2d3160 !important;
            border-color: #5961f9 !important;
            color: #d7dbff !important;
        }
        html[data-theme="dark"] [data-testid="stExpander"] details [data-testid="stCode"] pre {
            background: #1b1e22 !important;
        }
        html[data-theme="dark"] .side-subtree .side-sub { color: #8b929a !important; }
        html[data-theme="dark"] .side-subtree .side-sub:hover { background: #26292e !important; color: #e6e8ea !important; }
        html[data-theme="dark"] .side-subtree .side-sub.active { color: #a9b0ff !important; background: #2d3160 !important; }
        html[data-theme="dark"] .side-caret { border-top-color: #8b929a !important; }

        html[data-theme="dark"] .side-caret.open { border-top-color: #a9b0ff !important; }

        /* #201 深色补全：L2 聚焦头 / 封面卡 / Skill 热点 / 每日快讯 / Streamlit 原生筛选。
           这些组件此前只在浅色定义（部分 var(--color-*) 令牌在 Streamlit 端无定义，
           回退到 #fff），深色下露白。统一在此覆盖，配色沿用上面的深色体系。 */
        html[data-theme="dark"] .spotlight,
        html[data-theme="dark"] .page-cover {
            background: linear-gradient(100deg, #232746 0%, #1b1e22 46%, #2e2030 100%) !important;
            border-color: #343a41 !important;
        }
        html[data-theme="dark"] .spotlight-title,
        html[data-theme="dark"] .cover-title { color: #e6e8ea !important; }
        html[data-theme="dark"] .spotlight-desc,
        html[data-theme="dark"] .cover-desc { color: #9aa1ab !important; }
        html[data-theme="dark"] .spot-chip {
            background: #26292e !important; border-color: #3a4048 !important; color: #c9ced4 !important;
        }
        html[data-theme="dark"] .spot-chip:hover { color: #e6e8ea !important; border-color: #5961f9 !important; }
        html[data-theme="dark"] .spot-chip.active,
        html[data-theme="dark"] .spot-chip.active:hover {
            background: #4c53c9 !important; color: #fff !important; border-color: transparent !important;
        }
        html[data-theme="dark"] .cover-badge {
            background: rgba(38, 41, 46, .9) !important; border-color: #3a4048 !important; color: #b9c0c8 !important;
        }
        html[data-theme="dark"] .toolset-btn-secondary {
            background: rgba(139, 145, 255, .12) !important; border-color: #5961f9 !important; color: #b9c6ff !important;
        }
        /* Skill 热点卡 */
        html[data-theme="dark"] .skillhot-shell {
            border-color: #343a41 !important;
            background: linear-gradient(155deg, #1b1e22, #20252b) !important;
            box-shadow: none !important;
        }
        html[data-theme="dark"] .skillhot-card {
            background: #22262b !important; border-color: #343a41 !important;
        }
        html[data-theme="dark"] .skillhot-name { color: #e6e8ea !important; }
        html[data-theme="dark"] .skillhot-desc,
        html[data-theme="dark"] .skillhot-row { color: #a9b0ba !important; }
        html[data-theme="dark"] .skillhot-row a { color: #8fa8ff !important; }
        /* 命令里的 <code>（git clone xxx）带 emotion 自带的 color-scheme:light，
           深色下会退回浏览器默认白底深字，在深色卡片上很突兀。强制深底浅字。 */
        html[data-theme="dark"] .skillhot-row code {
            background: #26292e !important; color: #b9c0ff !important;
            border: 1px solid #343a41 !important; color-scheme: dark !important;
        }
        html[data-theme="dark"] .skillhot-star {
            background: #3a2d1c !important; border-color: #6b4f28 !important; color: #f0c48a !important;
        }
        html[data-theme="dark"] .skillhot-tag {
            background: #262b3a !important; border-color: #37406a !important; color: #b4c0e0 !important;
        }
        html[data-theme="dark"] .skillhot-archived {
            background: #33373d !important; border-color: #454b53 !important; color: #aeb4ba !important;
        }
        html[data-theme="dark"] .skillhot-status { color: #8b929a !important; }
        /* 每日快讯：大壳 / 头 / 日期 / 条目 / 摘要 / 来源 */
        html[data-theme="dark"] .news-shell,
        html[data-theme="dark"] .daily-digest {
            background: #1b1e22 !important; border-color: #343a41 !important; box-shadow: none !important;
        }
        html[data-theme="dark"] .news-head {
            background: linear-gradient(90deg, #262a44, #2e2030) !important; border-bottom-color: #343a41 !important;
        }
        html[data-theme="dark"] .daily-digest-head {
            background: #1b1e22 !important; border-bottom-color: #343a41 !important;
        }
        html[data-theme="dark"] .news-title-main,
        html[data-theme="dark"] .daily-digest-head { color: #e6e8ff !important; }
        html[data-theme="dark"] .daily-digest-head span { color: #8b929a !important; }
        html[data-theme="dark"] [data-testid="stButtonGroup"]:has([aria-label="快讯分类"]) {
            background: #1b1e22 !important; border-bottom-color: #343a41 !important;
        }
        html[data-theme="dark"] [data-testid="stButtonGroup"] [aria-label="快讯分类"][role="radiogroup"] button {
            border-color: #3a4048 !important; background: #23272c !important; color: #b9c0ca !important;
        }
        html[data-theme="dark"] [data-testid="stButtonGroup"] [aria-label="快讯分类"][role="radiogroup"] button:hover {
            border-color: #6a72d8 !important; background: #2a2e44 !important; color: #c3c8ff !important;
        }
        html[data-theme="dark"] [data-testid="stButtonGroup"] [aria-label="快讯分类"][role="radiogroup"] button[aria-checked="true"] {
            border-color: #6a72d8 !important; background: #2a2e44 !important; color: #c3c8ff !important; box-shadow: none !important;
        }
        html[data-theme="dark"] [data-testid="stButtonGroup"] [aria-label="快讯分类"][role="radiogroup"] button[aria-checked="true"]::after {
            background: #9aa2ff;
        }
        html[data-theme="dark"] .news-meta,
        html[data-theme="dark"] .news-summary,
        html[data-theme="dark"] .news-source-line { color: #a9b0ba !important; }
        html[data-theme="dark"] .digest-day-label { color: #a9b0ff !important; }
        html[data-theme="dark"] .digest-day-mark { background: #8b91ff !important; }
        html[data-theme="dark"] .digest-title a,
        html[data-theme="dark"] .news-link { color: #e6e8ea !important; }
        html[data-theme="dark"] .digest-title a:hover,
        html[data-theme="dark"] .news-link:hover { color: #8f98ff !important; }
        html[data-theme="dark"] .digest-item { border-bottom-color: #343a41 !important; }
        html[data-theme="dark"] .digest-item:hover { background: #22262b !important; }
        html[data-theme="dark"] .daily-intro { color: #a9b0ba !important; }
        html[data-theme="dark"] .agent-hot-card {
            background: linear-gradient(165deg, #1b1e22, #202a33) !important; border-color: #343a41 !important;
        }
        html[data-theme="dark"] .agent-topic-tag {
            background: #262b3a !important; border-color: #37406a !important; color: #b4c0e0 !important;
        }
        /* #225: hot-title 原本写死 #1e3247（深蓝黑），深色卡片上几乎全黑看不清。
           与 daily-hero-title 统一成浅色，保证明暗两套都可读。 */
        html[data-theme="dark"] .hot-title { color: #e6e8ea !important; }
        html[data-theme="dark"] .hot-card-link:hover .hot-title { color: #a9b4ff !important; }
        /* 前线快报主内容：daily-hero 横幅 / 倒计时卡 / hot-card 热点资讯卡
           此前只有浅色定义，深色下整片白底 + 深字，不协调且难读。统一接管。 */
        html[data-theme="dark"] .daily-hero {
            background: #1b1e22 !important; border-color: #343a41 !important;
            box-shadow: none !important;
        }
        html[data-theme="dark"] .daily-hero-title { color: #e6e8ea !important; }
        html[data-theme="dark"] .daily-hero-meta,
        html[data-theme="dark"] .daily-hero-stats { color: #9aa1ab !important; }
        html[data-theme="dark"] .daily-hero-cat {
            background: #2d3160 !important; color: #c3c8ff !important;
        }
        /* NEWS 方块原本白底紫字，深色下像一块白板浮在横幅上；改成磨砂玻璃质感，
           与横幅白字标题呼应，不再突兀。横幅本身是彩色渐变，两种模式共用，故只覆盖深色。 */
        html[data-theme="dark"] .daily-banner-paper {
            background: rgba(255, 255, 255, 0.18) !important;
            border: 1px solid rgba(255, 255, 255, 0.42) !important;
            color: #ffffff !important;
            box-shadow: none !important;
        }
        html[data-theme="dark"] .daily-intro { color: #a9b0ba !important; }
        html[data-theme="dark"] .daily-digest {
            background: #1b1e22 !important;
            background-image: linear-gradient(90deg, #23263f, #2a2033) !important;
            border-color: #343a41 !important;
        }
        html[data-theme="dark"] .countdown-grid { background: #1b1e22 !important; }
        html[data-theme="dark"] .countdown-card {
            background: #22262b !important; border-color: #343a41 !important;
        }
        html[data-theme="dark"] .countdown-card.soon {
            background: linear-gradient(160deg, #2a2323, #2b2020) !important;
            border-color: #5a3838 !important;
        }
        html[data-theme="dark"] .countdown-tag {
            background: #26292e !important; color: #9fb4c9 !important;
        }
        html[data-theme="dark"] .countdown-left {
            background: #3a2e20 !important; color: #e0b98a !important;
        }
        html[data-theme="dark"] .countdown-title { color: #e6e8ea !important; }
        html[data-theme="dark"] .countdown-link:hover .countdown-title { color: #b9c6ff !important; }
        html[data-theme="dark"] .countdown-meta,
        html[data-theme="dark"] .countdown-foot { color: #8b929a !important; }
        html[data-theme="dark"] .countdown-bar { background: #2c3037 !important; }
        html[data-theme="dark"] .hot-card {
            background: #22262b !important; border-color: #343a41 !important;
        }
        html[data-theme="dark"] .hot-card:hover {
            border-color: #5961f9 !important; box-shadow: 0 8px 16px rgba(0, 0, 0, 0.4) !important;
        }
        html[data-theme="dark"] .hot-tier {
            background: #26292e !important; color: #9fb4c9 !important;
        }
        html[data-theme="dark"] .hot-score {
            background: #3a2e20 !important; color: #e0b98a !important;
        }
        html[data-theme="dark"] .news-time,
        html[data-theme="dark"] .news-summary,
        html[data-theme="dark"] .news-source-line { color: #8b929a !important; }
        html[data-theme="dark"] .news-link { color: #b9c6ff !important; }
        html[data-theme="dark"] .news-link:hover { color: #d7dbff !important; }
        html[data-theme="dark"] .hot-tag {
            background: #26292e !important; color: #9aa1ab !important;
        }
        html[data-theme="dark"] .hot-tag.just {
            background: #3a2530 !important; color: #f3a9c9 !important;
        }
        /* 实时头条跑马灯：浅粉底 + 深红字在深色下像一条刺眼白条，转深红主题。 */
        html[data-theme="dark"] .breaking-wrap {
            background: linear-gradient(90deg, #2a2020, #26292e) !important;
            border-color: #5a3838 !important;
        }
        html[data-theme="dark"] .breaking-label {
            background: linear-gradient(90deg, #3a2424, #312020) !important;
            color: #f3a9a9 !important;
            border-right-color: #5a3838 !important;
        }
        html[data-theme="dark"] .breaking-item { color: #e7c9c9 !important; }
        html[data-theme="dark"] .breaking-item:hover { color: #ff9b9b !important; }
        /* 快报卡片外层容器与高级设置的滑块（Streamlit 原生白底） */
        html[data-theme="dark"] .countdown-wrap { background: transparent !important; }
        html[data-theme="dark"] .hot-grid { background: transparent !important; }
        html[data-theme="dark"] [data-testid="stSlider"] input[type="range"] {
            background: transparent !important;
        }
        html[data-theme="dark"] [data-testid="stSlider"] input[type="range"]::-webkit-slider-thumb {
            background: #9aa2ff !important;
        }
        /* Streamlit 原生 multiselect / selectbox（来源、区域、时间范围、对比项）。
           1.32+ 用 react-aria-ComboBox，外壳是它下面首个 div，旧 data-baseweb 选择器不再命中。 */
        html[data-theme="dark"] [data-testid="stMultiSelect"] .react-aria-ComboBox > div:first-child,
        html[data-theme="dark"] [data-testid="stSelectbox"] .react-aria-ComboBox > div:first-child,
        html[data-theme="dark"] [data-testid="stMultiSelect"] [data-baseweb="select"],
        html[data-theme="dark"] [data-testid="stSelectbox"] [data-baseweb="select"] {
            background: #26292e !important; border-color: #3a4048 !important;
        }
        html[data-theme="dark"] [data-testid="stMultiSelect"] [data-baseweb="tag"],
        html[data-theme="dark"] [data-testid="stMultiSelect"] [data-baseweb="tag"] span,
        html[data-theme="dark"] [data-testid="stMultiSelect"] [data-testid="stMultiSelectTagsContainer"] span {
            background: #2d3160 !important; color: #c3c8ff !important;
        }
        html[data-theme="dark"] [data-testid="stMultiSelect"] svg { fill: #c3c8ff !important; }
        html[data-theme="dark"] [data-testid="stMultiSelect"] input,
        html[data-theme="dark"] [data-testid="stSelectbox"] input { color: #e6e8ea !important; }
        html[data-theme="dark"] [data-baseweb="menu"],
        html[data-theme="dark"] [data-testid="stMultiSelect"] [role="listbox"] {
            background: #26292e !important; border-color: #3a4048 !important; color: #e6e8ea !important;
        }
        html[data-theme="dark"] [role="option"]:hover { background: #2d3160 !important; }

        </style>
"""


# #198: 品牌 SVG 也像图标 CSS / 主 CSS 一样带内容指纹。改名（AI工具集 →
# AI资源库）后，无指纹的 URL 被 CDN 长期缓存，导航/CSS 都新了唯独 logo 还是旧字。
_BRAND_SVG_NAMES = ("logo-remix.svg", "sidebar-logo.svg", "sidebar-logo-dark.svg")


def _brand_svg_href(name: str) -> str | None:
    """带内容指纹的品牌 SVG URL；找不到指纹文件时返回 None 走回退。"""
    stem, dot, ext = name.rpartition(".")
    if not dot:
        return None
    if STATIC_DIR.is_dir():
        fingerprints = sorted(STATIC_DIR.glob(f"{stem}.*.{ext}"))
        if fingerprints:
            return f"{STATIC_BASE}{fingerprints[-1].name}"
    return None


def _embedded_asset(name: str) -> str:
    """Prefer Streamlit's cacheable /app/static/ URL; inline only as fallback."""
    static_path = STATIC_DIR / name
    if static_path.is_file():
        # #198: 品牌 SVG 优先用指纹 URL 破缓存；其余资源保持原名。
        if name in _BRAND_SVG_NAMES:
            href = _brand_svg_href(name)
            if href:
                return href
        return STATIC_BASE + name
    path = Path(__file__).resolve().parent / "assets" / name
    if not path.exists():
        return ""
    mime = {
        ".svg": "image/svg+xml",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".webp": "image/webp",
    }.get(path.suffix.lower(), "image/png")
    return "data:" + mime + ";base64," + base64.b64encode(path.read_bytes()).decode("ascii")


def _brand_mark_uri() -> str:
    """#226: 花瓣 mark 内联 data URI（桥接脚本用，AppTest 临时目录无 assets 时安全降级）。"""
    path = Path(__file__).resolve().parent / "assets" / "sidebar-mark.svg"
    try:
        return "data:image/svg+xml;base64," + base64.b64encode(path.read_bytes()).decode("ascii")
    except OSError:
        return "data:,"


def _css_asset(name: str) -> str:
    """#200: 主 CSS 里的图片引用，一律写成**相对文件名**。

    主样式已经外置到 header.<hash>.css，可能从两个地方加载：
      1. 正常态 `/app/static/header.<hash>.css`；
      2. Cloud 不服务 /app/static/ 时，桥接脚本把 @import 换成 jsDelivr 的
         `.../static/header.<hash>.css`。
    之前这里写死 `/app/static/sidebar-logo.svg` 这类绝对路径——降级到 CDN 后
    样式本身能下来，图片却还在打已经失效的 /app/static/，侧栏顶部就剩一条
    白板（用户截图红框）。相对路径在两种加载方式下都指向「CSS 所在目录」，
    天然跟着走；内联回退（static 目录缺失）时下面的 data URI 兜底。
    """
    static_path = STATIC_DIR / name
    if static_path.is_file():
        if name in _BRAND_SVG_NAMES:
            href = _brand_svg_href(name)
            if href:
                return href.rsplit("/", 1)[-1]
        return name
    path = Path(__file__).resolve().parent / "assets" / name
    if not path.exists():
        return ""
    mime = "image/svg+xml" if path.suffix == ".svg" else "image/png"
    return "data:" + mime + ";base64," + base64.b64encode(path.read_bytes()).decode("ascii")


def _embedded_text(name: str) -> str:
    """Inline fallback only; the static build serves this stylesheet itself."""
    if (STATIC_DIR / name).is_file():
        return ""
    path = Path(__file__).resolve().parent / "assets" / name
    return path.read_text(encoding="utf-8") if path.exists() else ""


_HEADER_CSS = (
    _HEADER_CSS.replace("__HERO_BG_LIGHT__", _css_asset("blury-shape-bg-light.png"))
    .replace("__HERO_BG_DARK__", _css_asset("blury-shape-bg-dark.png"))
    .replace("__SIDE_LOGO__", _css_asset("sidebar-logo.svg"))
    .replace("__SIDE_LOGO_DARK__", _css_asset("sidebar-logo-dark.svg"))
    .replace("__SIDE_MARK__", _css_asset("sidebar-mark.svg"))
    .replace("__SIDE_ICONS_CSS__", _embedded_text("sidebar-icons.css"))
)
# @import must be the first rule inside <style>; keep the 50 KB line-icon
# stylesheet in a browser-cached file instead of resending it on every rerun.
# #181: 规则是按「选项索引」生成的，缓存里留着旧副本时，索引超出旧规则数的分类
# 会退回灰色方块；所以引用带内容指纹的文件名，文件一变 URL 就变，缓存自动失效。
def _sidebar_icons_href() -> str:
    if STATIC_DIR.is_dir():
        fingerprinted = sorted(STATIC_DIR.glob("sidebar-icons.*.css"))
        if fingerprinted:
            return f"{STATIC_BASE}{fingerprinted[-1].name}"
    return f"{STATIC_BASE}sidebar-icons.css"


if (STATIC_DIR / "sidebar-icons.css").is_file():
    _HEADER_CSS = _HEADER_CSS.replace(
        "<style>", f'<style>\n        @import url("{_sidebar_icons_href()}");', 1
    )


def _header_css_href() -> str:
    """#197: 带内容指纹的主 CSS URL。

    主样式已外置到 /app/static/header.<hash>.css（由
    `scripts/build_header_css.py` 生成，随内容变化换指纹），这样每次 rerun
    只发一行 @import（~100 字节）而不是整块 ~98KB 的 <style>，浏览器缓存后
    跨 rerun 零重传。外置文件缺失时返回空串，render_header 回退到内联。
    """
    if STATIC_DIR.is_dir():
        # 不能取 sorted(glob)[-1]：发布沙箱跨版本保留旧文件，旧指纹若字典序更大
        # （如 755eaf67 > 3e02abb1）会被选中，导致线上永远加载旧 CSS。
        # 改为按当前 _HEADER_CSS 内容算指纹（与 build_header_css.py 的 _css_body 同口径），
        # 只引用那一个确切文件；旧文件留着也不会被误用。
        body = _HEADER_CSS
        if "<style>" in body and "</style>" in body:
            body = body.split("<style>", 1)[1].split("</style>", 1)[0]
        icons = sorted(STATIC_DIR.glob("sidebar-icons.*.css"))
        if icons:
            body = re.sub(
                r'@import\s+url\([^)]*sidebar-icons[^)]*\)\s*;',
                icons[-1].read_text(encoding="utf-8"),
                body,
                count=1,
            )
        digest = hashlib.md5(body.encode("utf-8")).hexdigest()[:8]
        target = STATIC_DIR / f"header.{digest}.css"
        if target.is_file():
            return f"{STATIC_BASE}{target.name}"
    return ""


# #156: hero 聚合搜索的「分组标签 + 组内搜索目标」唯一来源是 data.json 的
# searchGroups；静态版由 build_static_data.py 导出到 data.js，双端不手写配置。
def _search_groups(data: dict) -> list[dict]:
    """只保留有 id 且有目标的分组，脏数据不会把 hero 渲染弄崩。"""
    return [
        g
        for g in (data.get("searchGroups") or [])
        if g.get("id") and g.get("targets")
    ]


def _site_total(data: dict) -> int:
    """Same four sections the static build counts in its hero (#138).

    prompts / skills / mcps / openClaw are folded into aiResources, so counting
    them separately would double-count those entries; techResources holds the
    non-AI dev/doc resources that now sit in 技术资源库.
    """
    return sum(
        len(data.get(key) or [])
        for key in ("aiTools", "aiResources", "techResources", "testTools", "learningSites",
                    "devResources", "archResources", "opsResources", "embeddedResources",
                    "securityResources", "dataAiResources", "mobileNetworkResources")
    )


def _hero_after_search(data: dict) -> str:
    """Static-build hero decorations rendered right after the search widget.

    The search field stays a real st.text_input (widget order / deep links are
    guarded by tests); only the decoration around it is plain HTML. Quick tiles
    navigate via ?tab=, which the existing query hydration already understands.
    """
    tabs = [str(t) for t in (data.get("tabs") or [])]
    news_tab = next((t for t in tabs if "快报" in t), "")
    # 四个快捷入口与顶栏 tab 名一一对应（#226）：
    # 前线快报 → 快报栏目；方案中心 → 方案中心；技术资源库 → 技术资源库栏目；
    # 开源项目探索 → 开源探索栏。入口名直接用栏目名，不再用「热门工具 / 场景配方」等内部旧称。
    # #233: 第二格由 AI资源库 换成 方案中心（顶栏仍有 AI资源库，入口更突出工作台）。
    tiles = [
        ("blue", "✦", "前线快报", {"tab": news_tab}),
        ("green", "◈", "方案中心", {"tab": WORKBENCH_TAB}),
        ("pink", "✎", "技术资源库", {"tab": TEST_TOOLSET_TAB}),
        ("cyan", "▤", "开源项目探索", {"tab": OSS_TAB}),
    ]
    tile_html = "".join(
        f'<a class="feature-tile {tone}" href="?{urlencode(params)}">'
        f'<span class="feature-mark">{mark}</span>{label}</a>'
        for tone, mark, label, params in tiles
        if params.get("tab") in tabs
    )
    # #156: 5 组目标全部输出，只有 .engine-group.active 可见；桥接脚本按
    # localStorage 切组，Streamlit rerun 后也能恢复，不用 query 重载整页。
    def _engine_button(t: dict, ti: int) -> str:
        url = str(t.get("url", ""))
        label = str(t.get("label", ""))
        ph = str(t.get("placeholder", "") or label)
        title = "在当前站内结果中筛选" if not url else "站外搜索：" + ph
        active = " active" if ti == 0 else ""
        return (
            f'<button type="button" class="engine-btn{active}" '
            f'data-engine="{escape(str(t.get("id", "")), quote=True)}" '
            f'data-engine-url="{escape(url, quote=True)}" '
            f'data-engine-placeholder="{escape(ph, quote=True)}" '
            f'title="{escape(title, quote=True)}">{escape(label)}</button>'
        )

    engine_blocks = "".join(
        f'<div class="engine-group{" active" if gi == 0 else ""}" '
        f'data-engine-group="{escape(str(group["id"]), quote=True)}">'
        + "".join(_engine_button(t, ti) for ti, t in enumerate(group["targets"]))
        + "</div>"
        for gi, group in enumerate(_search_groups(data))
    )
    # #247: 去掉 hero 底部的收录量与巡检统计行——与静态端一致，
    # 首屏只留搜索 / 引擎 / 快捷入口，不再堆统计文案。
    return (
        f'<div class="search-engines" role="group" aria-label="搜索目标">{engine_blocks}</div>'
        f'<div class="feature-strip" role="group" aria-label="快捷入口">{tile_html}</div>'
        # issue #141: 热门工具现在由 render_tools 里的板块呈现；这里只留滚动
        # 锚点，不再重复显示旧标签（点侧栏分类仍需滚到结果区顶部）。
        '<div class="section-label" data-results-anchor aria-hidden="true"></div>'
    )


# 侧栏交互桥：Streamlit 的 radio 点击属于原生 widget，组件脚本在父文档里
# 挂事件委托即可同时做到「点分类后右侧定位」与「汉堡收起侧栏」，不用重排
# widget 顺序（deep link / 搜索 key 都有回归守卫）。
_UI_BRIDGE_JS = """
/* #198: 快讯封面兜底——Streamlit 会重渲染，用捕获阶段监听，覆盖后插入的节点 */
(function () {
  var hide = function (img) {
    var box = img && img.closest ? img.closest('.news-thumb') : null;
    if (box) { box.style.display = 'none'; }
  };
  document.addEventListener('error', function (e) {
    var t = e.target;
    if (t && t.tagName === 'IMG') { hide(t); }
  }, true);
  document.addEventListener('load', function (e) {
    var t = e.target;
    if (!t || t.tagName !== 'IMG' || !t.closest || !t.closest('.news-thumb')) { return; }
    if (!t.naturalWidth || t.naturalWidth < 80 || t.naturalHeight < 50) { hide(t); }
  }, true);
})();

<script>
(function () {
  var doc = window.parent.document;
  var win = window.parent;
  var KEY = 'aitool-sidebar-collapsed';
  var SCROLL_KEY = 'aitool-scroll-to-results';
  var ENGINE_KEY = 'aitool-search-engine';
  var GROUP_KEY = 'aitool-search-group';
  var SUBTREE_KEY = 'aitool-sidebar-subtrees';
  // #164: 静态资源降级——Cloud 偶尔不服务 /app/static/，用 jsDelivr 镜像兜底。
  var STATIC_PREFIX = '/app/static/';
  // #207: CDN 前缀由 Python 端从 CDN_BASE 注入（单一真相源，与卡片图标同源）。
  var CDN_PREFIX = '__CDN_PREFIX__';
  var STATIC_FALLBACK_KEY = 'aitool-static-fallback';
  // #157: data.json 的 categorySubs 在 render_ui_bridge 里注入，双端同源。
  var SUBS = __CATEGORY_SUBS__;
  // #211: 「视图」(方案中心) /「内容导航」(关于我们) 两组 radio 的图标，由 Python 端注入。
  var NAV_ICONS = __NAV_ICONS__;

  // #211: 给方案中心视图 / 关于我们内容导航两组侧栏 radio 注入线性图标，
  // 与静态端 workbenchButtons / 内容导航的 side-icon 视觉语言一致。
  function ensureNavIcons() {
    // #211: 样式随桥接脚本注入，避免改动 _HEADER_CSS 触发 CDN tag 发版顺序约束。
    if (!doc.getElementById('nav-radio-icon-style')) {
      var st = doc.createElement('style');
      st.id = 'nav-radio-icon-style';
      st.textContent =
        '[data-testid="stRadioGroup"][aria-label="视图"] [data-testid="stRadioOption"],' +
        '[data-testid="stRadioGroup"][aria-label="内容导航"] [data-testid="stRadioOption"]' +
        '{display:flex!important;align-items:center!important;gap:10px!important;}' +
        /* #223: 这些组没有 categorySubs 生成的 --side-icon，基础 ::before 会退化成纯色方块；
           已由下方 .nav-radio-icon 提供线性图标，必须把伪元素藏掉，避免“方块+图标”双份。
           #238: 按 aria-label 枚举会漏（工作台改成「收藏类型」后一直双份），
           改成 :has(.nav-radio-icon) 通用规则，任何注入了线性图标的组都自动藏掉方块。 */
        '[data-testid="stSidebar"] [data-testid="stRadioOption"]:has(.nav-radio-icon)::before' +
        '{display:none!important;}' +
        /* 兼容不支持 :has() 的浏览器，保留按标签的显式兜底。 */
        '[data-testid="stRadioGroup"][aria-label="视图"] [data-testid="stRadioOption"]::before,' +
        '[data-testid="stRadioGroup"][aria-label="内容导航"] [data-testid="stRadioOption"]::before,' +
        '[data-testid="stRadioGroup"][aria-label="收藏类型"] [data-testid="stRadioOption"]::before' +
        '{display:none!important;}' +
        '.nav-radio-icon{width:17px!important;height:17px!important;flex:0 0 17px!important;' +
        'display:inline-block!important;background:currentColor!important;' +
        '-webkit-mask:var(--side-icon,none) center/contain no-repeat!important;' +
        'mask:var(--side-icon,none) center/contain no-repeat!important;opacity:.75;}' +
        '[data-testid="stRadioOption"][data-selected="true"] .nav-radio-icon{opacity:1!important;}';
      doc.head.appendChild(st);
    }
    var groups = doc.querySelectorAll('[data-testid="stSidebar"] [data-testid="stRadioGroup"]');
    for (var g = 0; g < groups.length; g++) {
      var grp = groups[g];
      var label = grp.getAttribute('aria-label') || '';
      if (label !== '视图' && label !== '内容导航' && label !== '收藏类型') continue;
      var opts = grp.querySelectorAll('[data-testid=stRadioOption]');
      for (var i = 0; i < opts.length; i++) {
        var opt = opts[i];
        if (opt.querySelector('.nav-radio-icon')) continue;
        var p = opt.querySelector('p');
        var text = ((p ? p.textContent : opt.textContent) || '').trim();
        // #237: 工作台「收藏类型」的 format_func 会在文本后追加 " (n)"，
        // 查图标时先剥掉计数后缀，否则带计数的项退化成灰色方块。
        var slug = NAV_ICONS[text] || NAV_ICONS[text.replace(/\\s*\\(\\d+\\)\\s*$/, '')];
        if (!slug) continue;
        var ico = doc.createElement('span');
        ico.className = 'side-icon nav-radio-icon';
        ico.setAttribute('data-icon', slug);
        ico.setAttribute('aria-hidden', 'true');
        opt.insertBefore(ico, opt.firstChild);
      }
    }
  }

  // #OSS-COVER: st.markdown 会剥离 inline onload/onerror，导致「封面加载成功后
  // 隐藏彩色占位」的逻辑在 Streamlit 端失效——已加载的封面被占位块 permanently 盖住，
  // 表现为整屏空白块。改用 addEventListener 绑定（JS 注册的监听器不会被剥离）。
  function ensureOssCoverFallback() {
    var imgs = doc.querySelectorAll('.oss-cover img');
    for (var i = 0; i < imgs.length; i++) {
      var img = imgs[i];
      // #OSS-COVER-SYNC: 即便已绑定过，也每次按当前加载结果同步一次。
      // 背景：loading=lazy 的图片会晚于 DOM 就绪才 load；若那一帧没有
      // MutationObserver 回调（如切 tab 后静止），旧逻辑因 data-cover-bound
      // 提前 continue，load 回调里 captured 的 fb 又可能在 rerun 重建 DOM 后失效，
      // 于是封面已加载却永久停在字母占位块（本地快、线上慢时更明显）。
      var fbNow = img.parentNode ? img.parentNode.querySelector('.oss-cover-fallback') : null;
      if (fbNow && img.naturalWidth > 0) {
        img.style.display = 'block';
        fbNow.style.display = 'none';
      }
      if (img.getAttribute('data-cover-bound') === '1') continue;
      img.setAttribute('data-cover-bound', '1');
      // 事件回调里实时取 fallback，不用绑定时捕获的旧引用（rerun 会换节点）。
      var showCover = function () {
        var fb = this.parentNode ? this.parentNode.querySelector('.oss-cover-fallback') : null;
        if (fb) fb.style.display = 'none';
      };
      var showFallback = function () {
        this.style.display = 'none';
        var fb = this.parentNode ? this.parentNode.querySelector('.oss-cover-fallback') : null;
        if (fb) fb.style.display = 'flex';
      };
      img.addEventListener('load', showCover);
      img.addEventListener('error', showFallback);
      // 图片可能已缓存完成（load 不会再触发），立即按结果同步一次。
      if (img.complete) {
        if (img.naturalWidth > 0) showCover.call(img); else showFallback.call(img);
      }
    }
  }

  // #216 UI 精修：把 Streamlit 部署版的侧栏导航 / 分页 / 发现·路径卡片
  // 对齐静态站视觉。样式随桥接脚本注入（与 #211 同理），不改 _HEADER_CSS，
  // 避免触发外置 header CSS 的内容指纹变化与 CDN tag 发版顺序约束。
  function ensureUIRefine() {
    if (doc.getElementById('aitool-ui-refine-style')) return;
    var st = doc.createElement('style');
    st.id = 'aitool-ui-refine-style';
    st.textContent =
      /* A. 侧栏「视图」/「内容导航」radio → 无圈导航项（对齐静态站 .side-item） */
      '[data-testid="stRadioGroup"][aria-label="视图"] [data-testid="stRadioOption"],' +
      '[data-testid="stRadioGroup"][aria-label="内容导航"] [data-testid="stRadioOption"]' +
      '{position:relative!important;display:flex!important;align-items:center!important;' +
      'gap:10px!important;padding:10px 12px!important;min-height:44px!important;' +
      'border-radius:10px!important;border:1px solid transparent!important;' +
      'box-sizing:border-box!important;background:transparent!important;}' +
      /* 隐藏 radio 原生圆圈：label > div > div:first-child 即 ex50key4 圆点壳 */
      '[data-testid="stRadioGroup"][aria-label="视图"] [data-testid="stRadioOption"] > div > div:first-child,' +
      '[data-testid="stRadioGroup"][aria-label="内容导航"] [data-testid="stRadioOption"] > div > div:first-child' +
      '{display:none!important;}' +
      '[data-testid="stRadioGroup"][aria-label="视图"] [data-testid="stRadioOption"]:hover,' +
      '[data-testid="stRadioGroup"][aria-label="内容导航"] [data-testid="stRadioOption"]:hover' +
      '{background:var(--color-surface-raised,#f6f7f9)!important;}' +
      '[data-testid="stRadioGroup"][aria-label="视图"] [data-testid="stRadioOption"][data-selected="true"],' +
      '[data-testid="stRadioGroup"][aria-label="内容导航"] [data-testid="stRadioOption"][data-selected="true"]' +
      '{background:var(--color-accent-soft,#fdf0fb)!important;' +
      'border-color:var(--color-accent,#ee9ae5)!important;}' +
      '[data-testid="stRadioGroup"][aria-label="视图"] [data-testid="stRadioOption"][data-selected="true"]::after,' +
      '[data-testid="stRadioGroup"][aria-label="内容导航"] [data-testid="stRadioOption"][data-selected="true"]::after' +
      '{content:"\\203A";position:absolute;right:12px;top:50%;transform:translateY(-50%);' +
      'font-size:1.15rem;line-height:1;color:var(--color-accent-soft-text,#4b52e0);}' +
      /* B. 暗黑模式分页：页码/输入框改深色底浅字，与深色背景协调 */
      'html[data-theme="dark"] .stHorizontalBlock:has(.pager-total) button[kind]' +
      '{background:#2b3038!important;border-color:#3a4048!important;color:#c3ccd4!important;}' +
      'html[data-theme="dark"] .stHorizontalBlock:has(.pager-total) button[kind="primary"]' +
      '{background:#5961f9!important;border-color:#5961f9!important;color:#fff!important;}' +
      'html[data-theme="dark"] .stHorizontalBlock:has(.pager-total) button[kind]:disabled' +
      '{background:#23262a!important;color:#5c636b!important;border-color:#2e333a!important;}' +
      'html[data-theme="dark"] .stHorizontalBlock:has(.pager-total) [data-testid="stNumberInput"] input' +
      '{background:#2b3038!important;color:#e6e8ea!important;border-color:#3a4048!important;}' +
      'html[data-theme="dark"] .pager-total,' +
      'html[data-theme="dark"] .pager-total b,' +
      'html[data-theme="dark"] .pager-jump-label{color:#aeb4ba!important;}' +
      'html[data-theme="dark"] .pager-gap{color:#7b838c!important;}' +
      /* C. 每日发现 / 学习路径卡片（对齐静态站 panel-card）。
         Streamlit 1.67 的 st.container(border=True) 边框壳是紧包 markdown 的
         那个 stVerticalBlock（class e399r293 / padding 15px / 1px 边框）。 */
      '[data-testid="stVerticalBlock"]:has(> [data-testid="stElementContainer"] .rc-head),' +
      '[data-testid="stVerticalBlock"]:has(> [data-testid="stElementContainer"] .rc-steps)' +
      '{padding:18px!important;border-radius:14px!important;' +
      'background:var(--color-surface-raised,#fff)!important;' +
      'border:1px solid var(--color-border,#d8e4ef)!important;' +
      'box-shadow:0 0 20px -5px rgba(21,48,79,.18)!important;}' +
      '[data-testid="stVerticalBlock"]:has(> [data-testid="stElementContainer"] .rc-discover)' +
      '{border-left:3px solid #f0a202!important;}' +
      '[data-testid="stVerticalBlock"]:has(> [data-testid="stElementContainer"] .rc-steps)' +
      '{border-left:3px solid #4caf50!important;}' +
      '.rc-head{display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;}' +
      '.rc-title{font-size:1.1rem;font-weight:700;line-height:1.35;}' +
      '.rc-badges{display:flex;gap:5px;flex-wrap:wrap;}' +
      '.rc-badge{padding:2px 8px;border-radius:999px;font-size:.72rem;line-height:1.5;' +
      'background:var(--color-accent-soft,#fdf0fb);color:var(--color-accent-soft-text,#4b52e0);white-space:nowrap;}' +
      '.rc-desc{color:var(--color-text-muted,#646c75);line-height:1.6;margin:8px 0 12px;font-size:.9rem;}' +
      '.rc-steps{list-style:none; padding:0; margin:4px 0 12px; counter-reset:rc;}' +
      '.rc-steps li{position:relative;padding:8px 0 8px 30px;border-bottom:1px dashed var(--color-border,#d8e4ef);}' +
      '.rc-steps li:last-child{border-bottom:none;}' +
      '.rc-steps li::before{counter-increment:rc;content:counter(rc);position:absolute;left:0;top:8px;' +
      'width:22px;height:22px;border-radius:50%;background:rgba(76,175,80,.18);' +
      'color:var(--color-text,#282a2d);font-size:.8rem;font-weight:700;' +
      'display:flex;align-items:center;justify-content:center;}' +
      '.rc-step-kind{display:inline-block;padding:1px 7px;border-radius:6px;font-size:.74rem;' +
      'background:rgba(76,175,80,.14);opacity:.85;margin-right:4px;}' +
      '.rc-step-label{font-size:.82rem;opacity:.78;margin-top:2px;line-height:1.5;}' +
      '.mini-warn{font-size:.78rem;color:#e0673b;}' +
      /* 深色下导航项与卡片的边框/底色再校准 */
      'html[data-theme="dark"] [data-testid="stRadioGroup"][aria-label="视图"] [data-testid="stRadioOption"],' +
      'html[data-theme="dark"] [data-testid="stRadioGroup"][aria-label="内容导航"] [data-testid="stRadioOption"]' +
      '{background:transparent!important;}' +
      'html[data-theme="dark"] [data-testid="stRadioGroup"][aria-label="视图"] [data-testid="stRadioOption"][data-selected="true"],' +
      'html[data-theme="dark"] [data-testid="stRadioGroup"][aria-label="内容导航"] [data-testid="stRadioOption"][data-selected="true"]' +
      '{background:rgba(154,162,255,.16)!important;border-color:#5961f9!important;}' +
      'html[data-theme="dark"] [data-testid="stVerticalBlock"]:has(> [data-testid="stElementContainer"] .rc-head),' +
      'html[data-theme="dark"] [data-testid="stVerticalBlock"]:has(> [data-testid="stElementContainer"] .rc-steps)' +
      '{background:#22262b!important;border-color:#343a41!important;box-shadow:none!important;}' +
      'html[data-theme="dark"] .rc-title,' +
      'html[data-theme="dark"] .rc-steps li{color:#e6e8ea!important;}' +
      'html[data-theme="dark"] .rc-steps li{border-bottom-color:#343a41!important;}' +
      'html[data-theme="dark"] .rc-desc,' +
      'html[data-theme="dark"] .rc-step-label{color:#aeb4ba!important;}' +
      /* #223: Streamlit 原生 st.link_button / st.button 默认是白底深字，深色卡片里像破图；
         对齐静态站 .panel-btn（主操作实心、收藏次级浅底），两端视觉一致。 */
      '[data-testid="stVerticalBlock"]:has(.rc-discover) [data-testid="stLinkButton"] a,' +
      '[data-testid="stVerticalBlock"]:has(.rc-steps) [data-testid="stLinkButton"] a' +
      '{background:var(--color-primary,#5961f9)!important;border-color:transparent!important;' +
      'color:#fff!important;box-shadow:none!important;}' +
      '[data-testid="stVerticalBlock"]:has(.rc-discover) [data-testid="stButton"] button,' +
      '[data-testid="stVerticalBlock"]:has(.rc-steps) [data-testid="stButton"] button' +
      '{background:var(--color-primary-soft,#eef0ff)!important;border-color:transparent!important;' +
      'color:var(--color-primary-soft-text,#4b52e0)!important;box-shadow:none!important;}' +
      'html[data-theme="dark"] [data-testid="stVerticalBlock"]:has(.rc-discover) [data-testid="stLinkButton"] a,' +
      'html[data-theme="dark"] [data-testid="stVerticalBlock"]:has(.rc-steps) [data-testid="stLinkButton"] a' +
      '{background:#5961f9!important;border-color:#5961f9!important;color:#fff!important;}' +
      'html[data-theme="dark"] [data-testid="stVerticalBlock"]:has(.rc-discover) [data-testid="stButton"] button,' +
      'html[data-theme="dark"] [data-testid="stVerticalBlock"]:has(.rc-steps) [data-testid="stButton"] button' +
      '{background:rgba(89,97,249,.16)!important;border-color:rgba(154,162,255,.35)!important;' +
      'color:#c3c8ff!important;}' +
      /* #OSS 开源项目探索：图文卡片网格（封面16:9 + 标题2行 + 描述2行 + 元信息 + 双入口） */
      '.oss-card{background:var(--color-surface-raised,#fff)!important;border:1px solid var(--color-border,#d8e4ef)!important;' +
      'border-top:3px solid var(--oss-accent,#5961f9)!important;border-radius:13px!important;overflow:hidden;' +
      'margin-bottom:18px!important;box-shadow:0 2px 14px -6px rgba(21,48,79,.16)!important;' +
      'display:flex;flex-direction:column;transition:transform .16s,box-shadow .16s;position:relative;}' +
      '.oss-card:hover{transform:translateY(-3px);box-shadow:0 8px 22px -8px rgba(21,48,79,.28)!important;}' +
      '.oss-cover{position:relative;width:100%;aspect-ratio:16/9;overflow:hidden;background:var(--color-surface,#f4f6fb)!important;}' +
      '.oss-cover img{width:100%;height:100%;object-fit:cover;display:block;}' +
      '.oss-cover-fallback{position:absolute;inset:0;align-items:center;justify-content:center;' +
      'font-size:2.6rem;font-weight:800;color:#fff;background:linear-gradient(135deg,var(--oss-accent,#5961f9),#8894ff);}' +
      '.oss-body{padding:14px 15px 15px!important;display:flex;flex-direction:column;flex:1;}' +
      '.oss-cat{font-size:.72rem;font-weight:700;letter-spacing:.02em;color:var(--oss-accent,#5961f9);' +
      'display:flex;align-items:center;gap:6px;margin-bottom:5px!important;}' +
      '.oss-new{background:#ff5630;color:#fff;font-size:.6rem;padding:1px 5px;border-radius:4px;letter-spacing:.05em;}' +
      '.oss-title{font-size:1.05rem!important;font-weight:750!important;line-height:1.35!important;margin:0 0 6px!important;' +
      'display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden;min-height:2.7em;' +
      'color:var(--color-text,#1a1d21)!important;}' +
      /* #231 有封面的卡片：封面已含项目名，正文省略标题后描述上移并略加大，保持视觉节奏 */
      '.oss-card--covered .oss-cat{margin-bottom:8px!important;}' +
      '.oss-card--covered .oss-desc{font-size:.9rem!important;font-weight:550!important;' +
      'line-height:1.5!important;margin:2px 0 10px!important;min-height:2.7em;}' +
      '.oss-desc{font-size:.82rem!important;line-height:1.55!important;color:var(--color-text-muted,#5b6470)!important;' +
      'margin:0 0 9px!important;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden;min-height:2.5em;}' +
      '.oss-badges{display:flex;flex-wrap:wrap;gap:5px;margin-bottom:8px!important;}' +
      '.oss-badge{font-size:.66rem;padding:2px 7px;border-radius:5px;background:var(--color-primary-soft,#eef0ff);' +
      'color:var(--color-primary-soft-text,#4b52e0);white-space:nowrap;}' +
      'a.oss-badge-link{text-decoration:none!important;cursor:pointer;}' +
      'a.oss-badge-link:hover{filter:brightness(.92);text-decoration:underline!important;}' +
      '.oss-meta{display:flex;flex-wrap:wrap;gap:10px;font-size:.72rem;color:var(--color-text-muted,#7a828d)!important;' +
      'margin-top:auto!important;padding-top:6px!important;}' +
      '.oss-stars{color:#e8590c!important;font-weight:700;}' +
      '.oss-links{display:flex;gap:8px;margin-top:11px!important;}' +
      '.oss-btn{flex:1;text-align:center;text-decoration:none!important;font-size:.78rem;font-weight:650;' +
      'padding:7px 8px;border-radius:7px;border:1px solid var(--color-border,#d8e4ef);' +
      'color:var(--color-text,#1a1d21)!important;background:var(--color-surface,#f4f6fb)!important;transition:opacity .15s;}' +
      '.oss-btn:hover{opacity:.82;}' +
      '.oss-btn.primary{background:var(--oss-accent,#5961f9)!important;border-color:var(--oss-accent,#5961f9)!important;color:#fff!important;}' +
      'html[data-theme="dark"] .oss-card{background:#22262b!important;border-color:#343a41!important;' +
      'border-top-color:var(--oss-accent,#5961f9)!important;box-shadow:0 2px 14px -6px rgba(0,0,0,.5)!important;}' +
      'html[data-theme="dark"] .oss-title{color:#eceef1!important;}' +
      'html[data-theme="dark"] .oss-desc,html[data-theme="dark"] .oss-meta{color:#a7b0bb!important;}' +
      'html[data-theme="dark"] .oss-cover{background:#2b3138!important;}' +
      'html[data-theme="dark"] .oss-badge{background:rgba(154,162,255,.16)!important;color:#c3c8ff!important;}' +
      'html[data-theme="dark"] .oss-btn{background:#2b3138!important;border-color:#3a424b!important;color:#eceef1!important;}' +
      /* #OSS-STAR: 按钮行内的收藏星标（空心☆/实心★），与 GitHub/中文解读并排。 */
      '.oss-star{flex:0 0 40px;min-width:40px;display:flex;align-items:center;justify-content:center;' +
      'border:1px solid var(--color-border,#d8e4ef);border-radius:7px;background:var(--color-surface,#f4f6fb);' +
      'color:#8a94a2;font-size:1.15rem;line-height:1;cursor:pointer;' +
      'transition:transform .15s,color .15s,background .15s;}' +
      '.oss-star:hover{transform:scale(1.06);color:#f0a202;border-color:#f0a202;}' +
      '.oss-star.faved{color:var(--oss-accent,#f0a202)!important;}' +
      'html[data-theme="dark"] .oss-star{background:#2b3138;border-color:#3a424b;color:#9aa4b0;}' +
      'html[data-theme="dark"] .oss-star.faved{color:var(--oss-accent,#f0a202)!important;}' +
      /* 承载 toggle 的原生 st.button 视觉隐藏，仅由星标转发点击触发。 */
      '[class*="st-key-oss_fav_"]{display:none!important;}' +
      /* #237 我的工作台独立 tab 的三格概览与空状态引导 */
      '.ws-stats{display:flex;gap:12px;margin:4px 0 18px!important;}' +
      '.ws-stat{flex:1;min-width:0;padding:14px 16px;border-radius:12px;' +
      'background:var(--color-surface,#f4f6fb);border:1px solid var(--color-border,#d8e4ef);' +
      'display:flex;flex-direction:column;gap:2px;}' +
      '.ws-stat-num{font-size:1.5rem;font-weight:750;color:var(--color-text,#1a1d21);line-height:1.15;}' +
      '.ws-stat-label{font-size:.75rem;color:var(--color-text-muted,#7a828d);}' +
      '.ws-empty-link{display:inline-block;margin-top:10px;font-size:.85rem;font-weight:650;' +
      'color:var(--color-primary-soft-text,#4b52e0);text-decoration:none!important;}' +
      '.ws-empty-link:hover{text-decoration:underline!important;}' +
      'html[data-theme="dark"] .ws-stat{background:#22262b!important;border-color:#343a41!important;}' +
      'html[data-theme="dark"] .ws-stat-num{color:#eceef1!important;}' +
      /* #226 侧栏顶部品牌图标：底图 sidebar-logo.svg 在 CDN 降级/图片未落地时会留白，
         用内联花瓣 mark 作 ::before 兜底。 */
      /* #239: 底图自带花瓣，兜底 mark 若同时显示就是「双花瓣」重影（收起再展开后更明显）。
         默认不画 mark，由 JS 探测底图能否加载：能加载就只留底图，加载失败才加
         html.brand-mark-only 让 mark 顶上——二选一，不会叠。 */
      '[data-testid="stSidebar"] .side-brand-overlay::before{' +
      'content:"";position:absolute;left:-48px;top:50%;transform:translateY(-50%);' +
      'width:40px;height:40px;background:url("__BRAND_MARK__") center/contain no-repeat;' +
      'pointer-events:none;display:none;}' +
      'html.brand-mark-only [data-testid="stSidebar"] .side-brand-overlay::before{display:block;}' +
      'html.sidebar-collapsed [data-testid="stSidebar"] .side-brand-overlay::before{display:none!important;}';
    doc.head.appendChild(st);
  }

  function loadSubtree() {
    try { return JSON.parse(win.localStorage.getItem(SUBTREE_KEY) || '{}') || {}; } catch (e) { return {}; }
  }
  function saveSubtree(m) {
    try { win.localStorage.setItem(SUBTREE_KEY, JSON.stringify(m)); } catch (e) {}
  }
  function subUrl(cat, label) {
    var p = new win.URLSearchParams(win.location.search || '');
    p.set('subcat', cat);
    if (label) p.set('sub', label); else p.delete('sub');
    p.delete('open');
    return '?' + p.toString();
  }
  function findTree(cat) {
    var all = doc.querySelectorAll('.side-subtree[data-subtree]');
    for (var i = 0; i < all.length; i++) {
      if (all[i].getAttribute('data-subtree') === cat) return all[i];
    }
    return null;
  }

  // #164: 是否处于 CDN 降级模式（会话内一次探测，结果存 sessionStorage）。
  var STATIC_USE_CDN = win.sessionStorage.getItem(STATIC_FALLBACK_KEY) === '1';

  // #164: 把文档里所有 /app/static/ 引用（<style> 文本、img src、link href）
  // 换成 CDN 前缀。幂等——已替换过的不含 STATIC_PREFIX，可反复对新注入的节点调用。
  function applyCdnFallback() {
    var styles = doc.querySelectorAll('style');
    for (var s = 0; s < styles.length; s++) {
      if (styles[s].textContent.indexOf(STATIC_PREFIX) !== -1) {
        styles[s].textContent = styles[s].textContent.split(STATIC_PREFIX).join(CDN_PREFIX);
      }
    }
    var imgs = doc.querySelectorAll('img[src^="/app/static/"], img[data-orig^="/app/static/"]');
    for (var i = 0; i < imgs.length; i++) {
      var src = imgs[i].getAttribute('src') || '';
      if (src.indexOf(STATIC_PREFIX) === 0) {
        imgs[i].setAttribute('data-orig', src);
        imgs[i].setAttribute('src', src.replace(STATIC_PREFIX, CDN_PREFIX));
      }
    }
    var links = doc.querySelectorAll('link[href^="/app/static/"]');
    for (var l = 0; l < links.length; l++) {
      links[l].setAttribute('href', links[l].getAttribute('href').replace(STATIC_PREFIX, CDN_PREFIX));
    }
  }

  // #164: 探测静态服务是否可用。加载一张已知静态图标，onerror/超时则启用 CDN；
  // 若已确认降级，则每次 DOM 变化都把新注入的静态引用再替换一遍（Streamlit
  // rerun 会重建 markdown 节点）。
  var STATIC_PROBE_CHECKED = false;
  function ensureStaticFallback() {
    if (STATIC_USE_CDN) { applyCdnFallback(); return; }
    if (STATIC_PROBE_CHECKED) return;
    STATIC_PROBE_CHECKED = true;
    var probe = new win.Image();
    var done = false;
    var finish = function (ok) {
      if (done) return;
      done = true;
      if (!ok) {
        STATIC_USE_CDN = true;
        win.sessionStorage.setItem(STATIC_FALLBACK_KEY, '1');
        applyCdnFallback();
      }
    };
    probe.onload = function () { finish(probe.naturalWidth > 0); };
    probe.onerror = function () { finish(false); };
    probe.src = STATIC_PREFIX + 'icons/qa_toolkit_logo.webp';
    win.setTimeout(function () { finish(false); }, 3500);
  }

  // #163: 子项就地筛选——只改一个板块里卡片的 hidden 与胶囊/计数，不 rerun、
  // 不导航、不滚动。卡片在服务端已全量渲染并带 data-subs / data-idx。
  function applySubFilter(sec, label) {
    if (!sec) return;
    var cat = sec.getAttribute('data-cat') || '';
    var expanded = sec.getAttribute('data-expanded') === '1';
    var preview = parseInt(sec.getAttribute('data-preview') || '20', 10);
    var cards = sec.querySelectorAll('.mini-card');
    var shown = 0;
    for (var i = 0; i < cards.length; i++) {
      var card = cards[i];
      var subs = card.getAttribute('data-subs') || '';
      var match = !label || subs.indexOf('|' + label + '|') !== -1;
      var visible = match && (expanded || shown < preview);
      if (match) shown++;
      card.hidden = !visible;
    }
    var count = sec.querySelector('.section-count');
    if (count) count.textContent = shown + ' 个';
    sec.setAttribute('data-sub-current', label || '');
    // 胶囊选中态（原位改类，不替换节点）
    var chips = sec.querySelectorAll('.section-chip');
    for (var j = 0; j < chips.length; j++) {
      var ch = chips[j];
      var on = label ? ch.textContent === label : ch.textContent === '全部';
      ch.classList.toggle('active', on);
    }
    // 侧栏子树选中态
    var tree = findTree(cat);
    if (tree) {
      var subs2 = tree.querySelectorAll('.side-sub');
      for (var k = 0; k < subs2.length; k++) {
        var sb = subs2[k];
        var wanted = label ? sb.textContent === label : sb.textContent.indexOf('常用') === 0;
        sb.classList.toggle('active', wanted);
      }
    }
    // 「查看更多」按筛选结果数量出现 / 消失
    var bar = sec.querySelector('.section-bar');
    if (bar) {
      var old = bar.querySelector('.section-more');
      if (shown > preview) {
        if (!old) {
          var more = doc.createElement('a');
          more.className = 'section-more';
          more.setAttribute('href', 'javascript:void(0)');
          more.textContent = '查看更多 »';
          more.setAttribute('data-section-more-local', cat);
          bar.appendChild(more);
        } else {
          old.textContent = expanded ? '收起' : '查看更多 »';
        }
      } else if (old) old.remove();
    }
  }

  // #163: 本地子项切换只改当前板块，绝不能让 applyTargetScroll 再把页面
  // 滚到板块顶部（那正是用户说的「跳到顶部」）。置位后由 applyTargetScroll
  // 读取并清掉，仅跳过这一次。
  var LOCAL_SUB_NAV = false;

  // 用 replaceState 同步深链，不触发导航 / rerun。
  function syncSubUrl(cat, label) {
    LOCAL_SUB_NAV = true;
    try {
      var p = new win.URLSearchParams(win.location.search || '');
      if (cat && label) { p.set('subcat', cat); p.set('sub', label); }
      else { p.delete('subcat'); p.delete('sub'); }
      p.delete('open');
      win.history.replaceState(null, '', '?' + p.toString());
    } catch (e) {}
  }
  // 每个主分类项：左图标（Streamlit 自带 ::before）+ 右侧可点 caret；
  // 点开在父项正下方铺一棵缩进子树，展开态写 localStorage，rerun 后恢复。
  function ensureSidebarTrees() {
    var group = doc.querySelector('[data-testid="stSidebar"] [role="radiogroup"]');
    if (!group) return;
    var opened = loadSubtree();
    var opts = group.querySelectorAll('[data-testid=stRadioOption]');
    for (var i = 0; i < opts.length; i++) {
      var opt = opts[i];
      var p = opt.querySelector('p');
      var cat = ((p ? p.textContent : opt.textContent) || '').split(' (')[0].trim();
      var subs = SUBS[cat];
      if (!subs || !subs.length || opt.querySelector('[data-side-toggle]')) continue;
      opt.classList.add('has-subs');
      var open = !!opened[cat];
      var caret = doc.createElement('span');
      caret.className = 'side-caret' + (open ? ' open' : '');
      caret.setAttribute('data-side-toggle', cat);
      caret.setAttribute('role', 'button');
      caret.setAttribute('tabindex', '0');
      caret.setAttribute('aria-expanded', String(open));
      caret.setAttribute('aria-label', (open ? '收起' : '展开') + cat + '的子分类');
      caret.addEventListener('keydown', function (ev) {
        if (ev.key === 'Enter' || ev.key === ' ') { ev.preventDefault(); this.click(); }
      });
      opt.appendChild(caret);
      var tree = doc.createElement('div');
      tree.className = 'side-subtree';
      tree.setAttribute('data-subtree', cat);
      tree.hidden = !open;
      var first = doc.createElement('a');
      first.className = 'side-sub active';
      first.textContent = '常用' + cat;
      first.href = subUrl(cat, '');
      tree.appendChild(first);
      subs.forEach(function (s) {
        var a = doc.createElement('a');
        a.className = 'side-sub';
        a.textContent = (s && s.label) || '';
        a.href = subUrl(cat, (s && s.label) || '');
        tree.appendChild(a);
      });
      if (opt.parentNode) opt.parentNode.insertBefore(tree, opt.nextSibling);
    }
  }
  // #158: 搜索框右端圆形放大镜（原生 st.text_input 里塞不进 HTML，靠父文档注入）。
  function ensureSearchSubmit() {
    var input = doc.querySelector('input[aria-label="搜索"]');
    if (!input) return;
    var host = input.closest('[data-testid="stTextInput"]');
    if (!host || host.querySelector('[data-search-submit]')) return;
    // #247: 按钮挂到输入框根容器（与 input 同宽同起点），right:9px 才落在框内；
    // 挂到 stTextInput 外壳时，外壳含 label / 额外留白会把按钮挤到框外。
    var root = input.closest('[data-testid="stTextInputRootElement"]') || input.parentElement || host;
    try { root.style.position = 'relative'; } catch (e) {}
    var btn = doc.createElement('button');
    btn.type = 'button';
    btn.className = 'st-search-submit';
    btn.setAttribute('data-search-submit', '');
    btn.setAttribute('aria-label', '开始搜索');
    btn.title = '开始搜索';
    root.appendChild(btn);
  }

  function applyCollapsed() {
    var collapsed = false;
    try { collapsed = win.localStorage.getItem(KEY) === '1'; } catch (e) {}
    doc.documentElement.classList.toggle('sidebar-collapsed', collapsed);
  }
  applyCollapsed();

  // #175: 右下角悬浮操作——回到顶部 + 深浅色切换。
  // 与旧实现（#172，已回退）的关键区别：
  //   1. 不订阅 childList MutationObserver（那个会与 React 增量渲染赛跑，
  //      在 React commit 前往其子树里 insertBefore/remove，触发
  //      removeChild NotFoundError）。
  //   2. 按钮一次性注入到 documentElement 直属层（React 根 #root 之外），
  //      Streamlit rerun 永远不会动它；重复执行只做幂等刷新。
  //   3. 滚动监听挂在 document 捕获阶段（.stMain 的 scroll 不冒泡），
  //      passive，一次注册永久有效。
  var FLOAT_THEME_KEY = 'aitool-theme';
  var FLOAT_UP_SVG = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 4.5l7.2 7.6-1.8 1.7-4.1-4.3V20h-2.6V9.5l-4.1 4.3-1.8-1.7z" fill="currentColor"/></svg>';
  var FLOAT_MOON_SVG = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M14.5 3.2a8.6 8.6 0 108.1 11.9 7 7 0 01-8.1-11.9z" fill="currentColor"/><path d="M6.2 4.1l.6 1.5 1.5.6-1.5.6-.6 1.5-.6-1.5L4.1 6.2l1.5-.6z" fill="currentColor"/><circle cx="9.1" cy="2.6" r=".7" fill="currentColor"/></svg>';
  var FLOAT_SUN_SVG = '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="4.2" fill="currentColor"/><g stroke="currentColor" stroke-width="1.8" stroke-linecap="round"><path d="M12 2.5v2.2M12 19.3v2.2M2.5 12h2.2M19.3 12h2.2M5.2 5.2l1.6 1.6M17.2 17.2l1.6 1.6M18.8 5.2l-1.6 1.6M6.8 17.2l-1.6 1.6"/></g></svg>';

  function savedFloatTheme() {
    try {
      var t = win.localStorage.getItem(FLOAT_THEME_KEY);
      return t === 'dark' || t === 'light' ? t : '';
    } catch (e) { return ''; }
  }

  function floatThemeNow() {
    var explicit = doc.documentElement.getAttribute('data-theme');
    if (explicit === 'dark' || explicit === 'light') return explicit;
    try {
      if (win.matchMedia && win.matchMedia('(prefers-color-scheme: dark)').matches) return 'dark';
    } catch (e) {}
    return 'light';
  }

  function updateFloatThemeButton() {
    var btn = doc.querySelector('[data-aitool-theme]');
    if (!btn) return;
    var dark = floatThemeNow() === 'dark';
    btn.innerHTML = dark ? FLOAT_SUN_SVG : FLOAT_MOON_SVG;
    btn.setAttribute('aria-label', dark ? '切换到浅色模式' : '切换到深色模式');
    btn.setAttribute('aria-pressed', String(dark));
    btn.title = dark ? '切换到浅色模式' : '切换到深色模式';
  }

  function applyFloatTheme(theme) {
    if (theme === 'dark' || theme === 'light') doc.documentElement.setAttribute('data-theme', theme);
    else doc.documentElement.removeAttribute('data-theme');
    updateFloatThemeButton();
  }

  function updateFloatTop() {
    var btn = doc.querySelector('[data-aitool-top]');
    if (!btn) return;
    var main = doc.querySelector('.stMain');
    var y = main ? main.scrollTop : (win.pageYOffset || 0);
    btn.hidden = y < 360;
  }

  // #201: 悬浮按钮挂在 parent document 的 <html> 上，桥接脚本却跑在
  // components.html 的 iframe 里。栏目切换触发 rerun 时 iframe 重建，旧的
  // addEventListener 回调属于已销毁的 realm → 按钮还在、点击却毫无反应。
  // 因此 handler 统一走「先 remove 旧引用、再绑当前 realm 新函数」的幂等重绑，
  // 每次 bridge 重跑都会刷新；函数引用存在 parent win 上跨 iframe 保留。
  function onFloatTopClick() {
    var main = doc.querySelector('.stMain');
    if (main && main.scrollTo) main.scrollTo({ top: 0, behavior: 'smooth' });
    else win.scrollTo({ top: 0, behavior: 'smooth' });
  }
  function onFloatThemeClick() {
    var next = floatThemeNow() === 'dark' ? 'light' : 'dark';
    try { win.localStorage.setItem(FLOAT_THEME_KEY, next); } catch (e) {}
    applyFloatTheme(next);
  }
  function rebindFloatHandler(sel, fnKey, fn) {
    var el = doc.querySelector(sel);
    if (!el) return;
    try { if (win[fnKey]) el.removeEventListener('click', win[fnKey]); } catch (e) {}
    el.addEventListener('click', fn);
    win[fnKey] = fn;
  }
  function ensureFloatActions() {
    var wrap = doc.querySelector('[data-aitool-float]');
    if (!wrap) {
      if (!doc.documentElement) return;
      // 挂在 <html> 直属层（React 根树之外）：只改自己创建的节点，
      // 不碰 React 管的任何子树，removeChild 冲突从结构上不可能发生。
      wrap = doc.createElement('div');
      wrap.className = 'aitool-float-actions';
      wrap.setAttribute('data-aitool-float', '');
      wrap.innerHTML =
        '<button class="aitool-float-btn" type="button" data-aitool-top aria-label="回到顶部" title="回到顶部" hidden>' + FLOAT_UP_SVG + '</button>' +
        '<button class="aitool-float-btn" type="button" data-aitool-theme aria-label="切换到深色模式" title="切换深浅色">' + FLOAT_MOON_SVG + '</button>';
      doc.documentElement.appendChild(wrap);
    }
    rebindFloatHandler('[data-aitool-top]', '__floatTopHandler', onFloatTopClick);
    rebindFloatHandler('[data-aitool-theme]', '__floatThemeHandler', onFloatThemeClick);
    if (win.__floatScrollHandler) {
      try { doc.removeEventListener('scroll', win.__floatScrollHandler, true); } catch (e) {}
    }
    doc.addEventListener('scroll', updateFloatTop, { capture: true, passive: true });
    win.__floatScrollHandler = updateFloatTop;
    updateFloatThemeButton();
    updateFloatTop();
  }
  ensureFloatActions();
  // #176: 未显式选择主题时跟随系统深色——Streamlit 端给 <html> 打上
  // data-theme，卡片/胶囊等浅色规则才会被深色覆盖接管（静态端逻辑同源）。
  var _saved = savedFloatTheme();
  applyFloatTheme(_saved || (win.matchMedia && win.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : ''));

  // #144 窄屏下 Streamlit 把侧栏整块挪到屏幕外，这里改用「抽屉」：默认收起，
  // 点汉堡拉开，点遮罩或选分类后关闭。
  function isNarrow() {
    try { return win.matchMedia('(max-width: 991px)').matches; } catch (e) { return false; }
  }

  function ensureBackdrop() {
    if (doc.querySelector('.aitool-sidebar-backdrop')) return;
    var bd = doc.createElement('div');
    bd.className = 'aitool-sidebar-backdrop';
    bd.setAttribute('aria-hidden', 'true');
    bd.addEventListener('click', function () {
      doc.documentElement.classList.remove('sidebar-drawer-open');
    });
    doc.body.appendChild(bd);
  }

  // #178: 汉堡按钮以前用 insertBefore 塞进顶栏 radio 组（React 管理的节点），
  // 一切栏目 React 重建子节点就抛 removeChild NotFoundError，整块 UI 半死——
  // 用户看到的就是「切过去点就没反应」。改成挂在 documentElement 上、fixed
  // 定位对齐顶栏左缘，只读 bar 的位置，不写进 React 子树。
  // #198: 主 CSS 改成 <style>@import header.css</style> 后是异步加载的。桥接脚本
  // 可能在样式生效前就跑到 placeToggle，此时 radio group 还没 position:fixed，
  // getBoundingClientRect().left 读到的是文档流坐标（约 460px），汉堡就被写到
  // 「AI资源库」文字上面。合法锚点只有：窄屏 8px、宽屏展开 220px、收起 80px/0。
  // 读到明显越界的值时显式回退到 220px，并延迟重试到读到合法锚点。
  function placeToggle(btn, bar) {
    var r = bar.getBoundingClientRect();
    if (isNarrow()) {
      btn.style.left = '8px';
      btn.style.top = Math.round(r.top + (r.height - 56) / 2) + 'px';
      return;
    }
    var left = Math.round(r.left);
    // >300 = radio group 还在流式布局（CSS 未生效）；0–260 才是真实锚点。
    if (left < 0 || left > 260) {
      // 显式给 220px 而不是清空靠 CSS 级联——CDN 降级/样式半加载时更稳。
      btn.style.left = '220px';
      btn.style.top = '9px';
      var retry = 0;
      var realign = function () {
        var b = doc.querySelector('[data-testid="stRadioGroup"][aria-label="栏目"]');
        var t = doc.querySelector('[data-sidebar-toggle]');
        if (b && t) {
          var lr = b.getBoundingClientRect();
          var lv = Math.round(lr.left);
          if (lv >= 0 && lv <= 260) {
            t.style.left = Math.max(8, lv) + 'px';
            t.style.top = Math.round(lr.top + (lr.height - 56) / 2) + 'px';
            return;
          }
        }
        if (++retry < 20) win.setTimeout(realign, 100);
      };
      win.setTimeout(realign, 100);
      return;
    }
    btn.style.left = Math.max(8, left) + 'px';
    btn.style.top = Math.round(r.top + (r.height - 56) / 2) + 'px';
  }

  // #215: 快报页没有侧栏，顶栏左侧的汉堡（展开空抽屉）和 220px 留白都要去掉。
  // #217: 侧栏顶部品牌名跟随当前栏目；logo SVG 里写死了「AI资源库」，用一个
  // 同色遮罩盖住右侧文字、改写为当前栏目标题，左侧花瓣图标保留。
  // 选中的栏目 label 带 data-selected="true"，据此同步，挂在 ensureToggle 里
  // ——它每次 rerun 由 MutationObserver 调用，切 tab 自动更新。
  function selectedTabLabel() {
    var bar = doc.querySelector('[data-testid="stRadioGroup"][aria-label="栏目"]');
    var sel = bar && bar.querySelector('[data-testid="stRadioOption"][data-selected="true"]');
    return sel ? (sel.textContent || '').trim() : '';
  }

  function syncSidebarBrand() {
    var label = selectedTabLabel();
    if (!label) return;
    doc.documentElement.classList.toggle('news-tab', label.indexOf('前线快报') >= 0);
    var sb = doc.querySelector('[data-testid="stSidebar"]');
    if (!sb) return; // 快报页无侧栏
    var overlay = sb.querySelector('.side-brand-overlay');
    if (!overlay) {
      overlay = doc.createElement('div');
      overlay.className = 'side-brand-overlay';
      sb.insertBefore(overlay, sb.firstChild);
    }
    if (overlay.textContent !== label) overlay.textContent = label;
    syncBrandMark();
  }

  // #239: 侧栏品牌花瓣只能有一份。底图 sidebar-logo.svg 自带花瓣，内联 mark 兜底
  // 同时显示就是重影（收起再展开后尤其明显）。这里探测一次底图能否解码：
  // 能 → 清掉 brand-mark-only；不能 → 打上 brand-mark-only 让 mark 顶上。
  function syncBrandMark() {
    var sb = doc.querySelector('[data-testid="stSidebar"]');
    if (!sb) return;
    var bg = win.getComputedStyle(sb, '::before').backgroundImage || '';
    // 不用正则抓 url()，避免 Python 字符串里的转义告警；getComputedStyle 形如
    // url("http://.../sidebar-logo.xxxx.svg")，切出引号里的地址即可。
    var at = bg.indexOf('url(');
    if (at < 0) return;
    var url = bg.slice(at + 4).replace(/^["']/, '');
    var close = url.lastIndexOf(')');
    if (close > 0) url = url.slice(0, close);
    url = url.replace(/["']$/, '');
    if (!url) return;
    if (doc.documentElement.getAttribute('data-brand-probe') === url) return;
    doc.documentElement.setAttribute('data-brand-probe', url);
    var probe = new win.Image();
    probe.onload = function () { doc.documentElement.classList.remove('brand-mark-only'); };
    probe.onerror = function () { doc.documentElement.classList.add('brand-mark-only'); };
    probe.src = url;
  }

  function ensureToggle() {
    var bar = doc.querySelector('[data-testid="stRadioGroup"][aria-label="栏目"]');
    if (!bar || !bar.isConnected) return;
    syncSidebarBrand();
    // #183: 只有确认汉堡真的挂上了，才允许 CSS 把原生「« 收起」那块 header 去掉，
    // 否则保留原入口，别把人锁死在展开状态。
    doc.documentElement.classList.add('has-sidebar-toggle');
    var btn = doc.querySelector('[data-sidebar-toggle]');
    if (!btn) {
      btn = doc.createElement('button');
      btn.type = 'button';
      btn.className = 'sidebar-toggle';
      btn.setAttribute('data-sidebar-toggle', '');
      btn.setAttribute('aria-label', '收起/展开侧栏');
      btn.title = '收起/展开侧栏';
      btn.innerHTML = '<span class="sidebar-toggle-bars"></span>';
      doc.documentElement.appendChild(btn);
    } else if (btn.parentNode !== doc.documentElement) {
      doc.documentElement.appendChild(btn); // 旧版本塞在 radio 里的，搬出来
    }
    placeToggle(btn, bar);
  }
  ensureToggle();
  doc.addEventListener(
    'scroll',
    function () {
      var bar = doc.querySelector('[data-testid="stRadioGroup"][aria-label="栏目"]');
      var btn = doc.querySelector('[data-sidebar-toggle]');
      if (bar && btn) placeToggle(btn, bar);
    },
    { capture: true, passive: true }
  );
  win.addEventListener('resize', ensureToggle);

  // #OSS-FAV: 星标转发单独走捕获阶段。卡片 HTML 由 st.markdown 注入，
  // Streamlit 的 React root 会在容器层处理合成事件并 stopPropagation，
  // 冒泡阶段的 document 监听偶发收不到（表现为「首次点击没反应，再点才行」）。
  // 捕获阶段先于 React root，转发后用 stopPropagation 截断，避免重复 toggle。
  doc.addEventListener('click', function (event) {
    var target = event.target;
    if (!target || !target.closest) return;
    var star = target.closest('[data-oss-fav]');
    if (!star) return;
    event.preventDefault();
    event.stopPropagation();
    if (star.getAttribute('data-fav-busy') === '1') return;
    star.setAttribute('data-fav-busy', '1');
    var oid = star.getAttribute('data-oss-fav') || '';
    var nativeFav = doc.querySelector('.st-key-oss_fav_' + oid + ' button');
    if (nativeFav && !nativeFav.disabled) nativeFav.click();
    win.setTimeout(function () {
      try { star.removeAttribute('data-fav-busy'); } catch (e) {}
    }, 1200);
  }, true);

  doc.addEventListener('click', function (event) {
    var target = event.target;
    if (!target || !target.closest) return;
    // #224: 横幅内嵌「立即刷新快报」——转发到原生 st.button（视觉隐藏但仍在
    // DOM 里），由它的回调 nonce+1 触发 fragment 重新拉取。busy 期间忽略连点。
    var dailyRefresh = target.closest('[data-daily-refresh]');
    if (dailyRefresh) {
      event.preventDefault();
      event.stopPropagation();
      if (dailyRefresh.getAttribute('data-busy') === '1') return;
      var nativeRefresh = doc.querySelector('.st-key-news_refresh button');
      if (nativeRefresh && !nativeRefresh.disabled) {
        dailyRefresh.setAttribute('data-busy', '1');
        nativeRefresh.click();
        // fragment rerun 可能复用 DOM 节点而不重建，busy 不会自己消失；
        // 定时兜底清除，避免按钮一直转圈 / 拒绝后续点击。
        win.setTimeout(function () {
          try { dailyRefresh.removeAttribute('data-busy'); } catch (e) {}
        }, 6000);
      }
      return;
    }
    // #185: 顶栏栏目点下去要等一次 rerun 才换色，中间那半秒毫无反馈，
    // 手感上就跟「按钮坏了」一样。这里在点击瞬间先给被点的项挂个
    // pending 类（只改 class、不碰 React 子树），rerun 完成后节点重建，
    // 这个类自然消失；万一点击没被受理，3 秒后也会自己摘掉。
    var navLabel = target.closest('[data-testid="stRadioGroup"][aria-label="栏目"] label');
    if (navLabel) {
      var stale = doc.querySelectorAll('.nav-tab-pending');
      for (var si = 0; si < stale.length; si++) stale[si].classList.remove('nav-tab-pending');
      navLabel.classList.add('nav-tab-pending');
      // 这个类只是给伪元素触发一次淡出动画，动画跑完自己收尾，不用定时器
      // 清理——桥接脚本在 iframe 里，rerun 时定时器会跟着上下文一起消失。
    }
    // #157: 点分类项右侧的小指向——只切这一棵子树，不 rerun、不滚动。
    var caret = target.closest('[data-side-toggle]');
    if (caret) {
      event.preventDefault();
      event.stopPropagation();
      var cat = caret.getAttribute('data-side-toggle') || '';
      var tree = findTree(cat);
      var next = !caret.classList.contains('open');
      caret.classList.toggle('open', next);
      caret.setAttribute('aria-expanded', String(next));
      caret.setAttribute('aria-label', (next ? '收起' : '展开') + cat + '的子分类');
      if (tree) tree.hidden = !next;
      var map = loadSubtree();
      map[cat] = next;
      saveSubtree(map);
      return;
    }
    // #163: 页面板块里的子分类胶囊——就地筛选当前板块，不 rerun / 不导航 / 不滚动。
    var chip = target.closest('.section-chip');
    if (chip) {
      var sec = chip.closest('.tool-section--cat[data-cat]');
      if (sec) {
        event.preventDefault();
        event.stopPropagation();
        var label = (chip.textContent || '').trim();
        if (label === '全部') label = '';
        applySubFilter(sec, label);
        syncSubUrl(sec.getAttribute('data-cat'), label);
      }
      return;
    }
    // #163: 侧栏子项（含「常用XX工具」）——就地筛选对应板块。
    var sideSub = target.closest('.side-sub');
    if (sideSub) {
      event.preventDefault();
      event.stopPropagation();
      var cat2 = (sideSub.closest('[data-subtree]') || {}).getAttribute
        ? sideSub.closest('[data-subtree]').getAttribute('data-subtree') : '';
      var sec2 = doc.querySelector('[data-section="cat:' + cat2 + '"]');
      if (sec2) {
        var label2 = (sideSub.textContent || '').trim();
        if (label2.indexOf('常用') === 0) label2 = '';
        applySubFilter(sec2, label2);
        syncSubUrl(cat2, label2);
        // #226: 用户改回要求「侧栏点击要自动定位」——筛选后平滑滚到对应板块顶部。
        // 板块已有 scroll-margin-top:84px 留出 header 高度，behavior:smooth 避免突兀。
        // syncSubUrl 置位的 LOCAL_SUB_NAV 只会让通用 applyTargetScroll 跳过，
        // 这里显式滚动，两者不冲突。
        try { sec2.scrollIntoView({ block: 'start', behavior: 'smooth' }); } catch (e) {}
      }
      return;
    }
    // #163: 板块「查看更多」就地展开，只显隐当前板块的超出卡片，不导航 / 不滚动。
    var localMore = target.closest('[data-section-more-local], .section-more');
    if (localMore) {
      var secMore = localMore.closest('.tool-section--cat[data-cat]');
      if (secMore) {
        event.preventDefault();
        event.stopPropagation();
        var cat3 = secMore.getAttribute('data-cat');
        var expanded3 = secMore.getAttribute('data-expanded') === '1';
        secMore.setAttribute('data-expanded', expanded3 ? '0' : '1');
        applySubFilter(secMore, secMore.getAttribute('data-sub-current') || '');
        // 同步 open 参数但不触发滚动 / rerun
        try {
          var pm = new win.URLSearchParams(win.location.search || '');
          if (!expanded3) pm.set('open', 'cat:' + cat3); else pm.delete('open');
          win.history.replaceState(null, '', '?' + pm.toString());
        } catch (e) {}
      }
      return;
    }
    // #158/#193: 圆形放大镜——站外目标带词新标签打开；站内目标必须真的
    // 「触发搜索」：输入即筛选，但页面停在 hero 看不到结果，所以点一下就
    // 滚到结果区（与静态端 scrollToResults 行为一致），而不只是 focus。
    var submitBtn = target.closest('[data-search-submit]');
    if (submitBtn) {
      event.preventDefault();
      event.stopPropagation();
      var input = doc.querySelector('input[aria-label="搜索"]');
      var activeBtn = doc.querySelector('.engine-group.active [data-engine].active')
        || doc.querySelector('.engine-group.active [data-engine]');
      var url = activeBtn ? (activeBtn.getAttribute('data-engine-url') || '') : '';
      var kw = input ? (input.value || '').trim() : '';
      if (url && kw) {
        win.open(url + encodeURIComponent(kw), '_blank', 'noopener');
      } else if (input) {
        // #193: Streamlit 的 st.text_input 只有 Enter 才提交（输入变化不
        // rerun），所以站内点击要模拟一次 Enter，让结果真的筛出来；站内
        // 的 keydown 捕获监听器不会拦截，Streamlit 会照常处理。先留滚动
        // 标记，rerun 后 observer 把结果区滚进视口。
        try { win.sessionStorage.setItem(SCROLL_KEY, '1'); } catch (e) {}
        input.focus();
        input.dispatchEvent(new win.KeyboardEvent('keydown', {
          key: 'Enter', code: 'Enter', keyCode: 13, which: 13, bubbles: true, cancelable: true
        }));
      }
      return;
    }
    if (target.closest('[data-sidebar-toggle]')) {
      event.preventDefault();
      event.stopPropagation();
      if (isNarrow()) {
        ensureBackdrop();
        doc.documentElement.classList.toggle('sidebar-drawer-open');
        return;
      }
      // #171: 原生「« 收起」后侧栏是整体移出屏幕，先把它展开回来，
      // 再让后续点击走 80px 图标 rail 的自定义收起。
      var sbNow = doc.querySelector('[data-testid="stSidebar"]');
      if (sbNow && sbNow.getAttribute('data-collapsed') === 'true') {
        var expandNow = doc.querySelector('[data-testid="stExpandSidebarButton"]');
        if (expandNow) { expandNow.click(); return; }
      }
      var next = !doc.documentElement.classList.contains('sidebar-collapsed');
      doc.documentElement.classList.toggle('sidebar-collapsed', next);
      try { win.localStorage.setItem(KEY, next ? '1' : '0'); } catch (e) {}
      // #199: 折叠会把导航左缘 220 ↔ 80 来回挪，汉堡不跟着走就会停在旧
      // 位置压在栏目文字上。等一帧让新布局落定，再按导航实际左缘重贴。
      win.requestAnimationFrame(function () {
        var b2 = doc.querySelector('[data-testid="stRadioGroup"][aria-label="栏目"]');
        var t2 = doc.querySelector('[data-sidebar-toggle]');
        if (b2 && t2) placeToggle(t2, b2);
        // #239: 收起/展开会重排品牌区，重新对一次花瓣来源，避免底图 + mark 双份。
        syncBrandMark();
      });
      return;
    }
    // #156: 切分组——只切标签与下方目标组的显隐，不 rerun、不开新页签，
    // 搜索框里已输入的内容和焦点都保留。
    var groupBtn = target.closest('[data-search-group]');
    if (groupBtn) {
      event.preventDefault();
      event.stopPropagation();
      var gid = groupBtn.getAttribute('data-search-group');
      doc.querySelectorAll('[data-search-group]').forEach(function (b) {
        b.classList.toggle('active', b === groupBtn);
      });
      doc.querySelectorAll('.engine-group').forEach(function (el) {
        el.classList.toggle('active', el.getAttribute('data-engine-group') === gid);
      });
      var targets = doc.querySelectorAll('.engine-group.active [data-engine]');
      targets.forEach(function (b, i) { b.classList.toggle('active', i === 0); });
      if (targets.length) {
        try { win.localStorage.setItem(ENGINE_KEY, targets[0].getAttribute('data-engine')); } catch (e) {}
        applyPlaceholder(targets[0]);
      }
      try { win.localStorage.setItem(GROUP_KEY, gid); } catch (e) {}
      return;
    }
    // #156: 组内选目标——只切选中态并持久化，不触发 rerun（不丢输入焦点）。
    var engineBtn = target.closest('[data-engine]');
    if (engineBtn) {
      event.preventDefault();
      event.stopPropagation();
      var id = engineBtn.getAttribute('data-engine') || 'site';
      try { win.localStorage.setItem(ENGINE_KEY, id); } catch (e) {}
      doc.querySelectorAll('.engine-group.active [data-engine]').forEach(function (b) {
        b.classList.toggle('active', b === engineBtn);
      });
      applyPlaceholder(engineBtn);
      return;
    }
    // Streamlit 的分类项是 label[data-testid=stRadioOption]，不是 role=radio。
    var sideRadio = target.closest('[data-testid="stSidebar"] [data-testid="stRadioOption"]');
    if (sideRadio) {
      try { win.sessionStorage.setItem(SCROLL_KEY, '1'); } catch (e) {}
      // 选完分类把窄屏抽屉收起来，否则遮罩会挡着结果区
      doc.documentElement.classList.remove('sidebar-drawer-open');
    }
  }, true);

  // #156: 搜索框回车——读当前分组里选中的目标，站外则新标签跳转并阻止
  // Streamlit 的 rerun（站内目标保持原行为，不拦截）。捕获阶段绑定。
  doc.addEventListener('keydown', function (event) {
    if (event.key !== 'Enter') return;
    var el = event.target;
    if (!el || !el.matches || !el.matches('input[aria-label="搜索"]')) return;
    var activeBtn = doc.querySelector('.engine-group.active [data-engine].active')
      || doc.querySelector('.engine-group.active [data-engine]');
    if (!activeBtn) return;
    var url = activeBtn.getAttribute('data-engine-url') || '';
    if (!url) return; // 站内：让 Streamlit 照常处理
    var keyword = (el.value || '').trim();
    if (!keyword) return;
    event.preventDefault();
    event.stopPropagation();
    win.open(url + encodeURIComponent(keyword), '_blank', 'noopener');
  }, true);

  function applyPlaceholder(btn) {
    var ph = btn.getAttribute('data-engine-placeholder') || '站内工具搜索';
    var input = doc.querySelector('input[aria-label="搜索"]');
    if (input) input.setAttribute('placeholder', ph);
  }

  // #156: Streamlit 每次 rerun 都会重新注入 hero HTML（默认回到第一组），
  // 所以 DOM 就绪后按 localStorage 恢复「分组 + 组内目标 + 搜索框提示」。
  // #171: 跟随 Streamlit 原生侧栏的 data-collapsed 状态打类，CSS 据此把
  // 顶部导航左移、把 » 展开按钮浮出来。收起/展开是属性变化，不触发 rerun，
  // 所以单独监听 body 的 attributes（subtree）即可，节点重建也能自动跟上。
  function syncNativeSidebar() {
    var sb = doc.querySelector('[data-testid="stSidebar"]');
    var collapsed = !!sb && sb.getAttribute('data-collapsed') === 'true';
    doc.documentElement.classList.toggle('native-sidebar-collapsed', collapsed);
  }

  function applySearchState() {
    var groups = doc.querySelectorAll('.engine-group');
    if (!groups.length) return;
    var savedGroup = 'common';
    try { savedGroup = win.localStorage.getItem(GROUP_KEY) || 'common'; } catch (e) {}
    var matched = false;
    groups.forEach(function (el) {
      var on = el.getAttribute('data-engine-group') === savedGroup;
      el.classList.toggle('active', on);
      if (on) matched = true;
    });
    if (!matched) groups[0].classList.add('active');
    var activeId = matched ? savedGroup : groups[0].getAttribute('data-engine-group');
    doc.querySelectorAll('[data-search-group]').forEach(function (b) {
      b.classList.toggle('active', b.getAttribute('data-search-group') === activeId);
    });

    var saved = 'site';
    try { saved = win.localStorage.getItem(ENGINE_KEY) || 'site'; } catch (e) {}
    var buttons = doc.querySelectorAll('.engine-group.active [data-engine]');
    var found = false;
    buttons.forEach(function (b) {
      if (b.getAttribute('data-engine') === saved) { b.classList.add('active'); found = true; }
      else { b.classList.remove('active'); }
    });
    if (!found && buttons.length) buttons[0].classList.add('active');
    var activeBtn = doc.querySelector('.engine-group.active [data-engine].active');
    if (activeBtn) applyPlaceholder(activeBtn);
  }
  applySearchState();

  // #143: Streamlit 会给 markdown 里的每个 <a> 补上 target="_blank"
  // rel="noopener noreferrer"，导致点一次就多一个页签。子分类胶囊、板块
  // 「查看更多」、关于我们 CTA 这类链接必须同标签页导航，所以渲染后把这两个
  // 属性摘掉。#156 起 hero 分组标签改成 button（无 href/target），本规则对它
  // 无害，保留作为以后改回链接时的兜底。
  // #150 点分类里的子分类胶囊会重新加载页面。Streamlit 会把 URL 的 hash 抹掉，
  // 只保留 query，所以定位信息放在 subcat 参数里：加载完成后滚到对应板块，
  // 而不是把用户甩回页面顶部。
  function applyTargetScroll() {
    if (LOCAL_SUB_NAV) { LOCAL_SUB_NAV = false; return; }
    var cat = '';
    try {
      var params = new win.URLSearchParams(win.location.search || '');
      cat = params.get('subcat') || '';
    } catch (e) { return; }
    if (!cat) return;
    var el = null;
    try { el = doc.getElementById('sec-' + cat); } catch (e) { return; }
    if (!el) return;
    var stamp = 'aitool-sec-scroll';
    try {
      if (win.sessionStorage.getItem(stamp) === cat) return;
      win.sessionStorage.setItem(stamp, cat);
    } catch (e) {}
    win.setTimeout(function () {
      // Streamlit 的内容在内部滚动容器里，window.scrollTo 不生效，必须用
      // 元素自身的 scrollIntoView（配合 CSS 的 scroll-margin-top 留白）。
      try { el.scrollIntoView({ block: 'start', behavior: 'auto' }); } catch (e) {}
    }, 150);
  }
  applyTargetScroll();

  function keepScopeLinksInline() {
    var links = doc.querySelectorAll('.hero-scope .scope-btn[target], .section-chip[target], .section-more[target], .ann-cta-btn[target]');
    if (!links.length) return;
    links.forEach(function (a) {
      a.removeAttribute('target');
      a.removeAttribute('rel');
    });
  }
  keepScopeLinksInline();

  // 视口跨过 991px 时同步抽屉状态：变宽就清掉抽屉，避免遮罩留在桌面端。
  try {
    var narrowMq = win.matchMedia('(max-width: 991px)');
    var onNarrowChange = function () {
      ensureBackdrop();
      if (!narrowMq.matches) doc.documentElement.classList.remove('sidebar-drawer-open');
    };
    if (narrowMq.addEventListener) narrowMq.addEventListener('change', onNarrowChange);
    else if (narrowMq.addListener) narrowMq.addListener(onNarrowChange);
    onNarrowChange();
  } catch (e) {}

  var observer = new win.MutationObserver(function () {
    ensureToggle();
    ensureSearchSubmit();
    ensureSidebarTrees();
    ensureNavIcons();
    ensureUIRefine();
    ensureOssCoverFallback();
    applySearchState();
    syncNativeSidebar();
    ensureStaticFallback();
    keepScopeLinksInline();
    applyTargetScroll();
    try {
      if (win.sessionStorage.getItem(SCROLL_KEY) !== '1') return;
      var anchor = doc.querySelector('[data-results-anchor]');
      if (!anchor) return;
      win.sessionStorage.removeItem(SCROLL_KEY);
      win.setTimeout(function () {
        if (anchor.scrollIntoView) anchor.scrollIntoView({ behavior: 'smooth', block: 'start' });
      }, 60);
    } catch (e) {}
  });
  observer.observe(doc.body, { childList: true, subtree: true });
  // #171: 侧栏 data-collapsed 是属性变化（不触发 childList），单独监听。
  try {
    new win.MutationObserver(syncNativeSidebar).observe(doc.body, {
      attributes: true,
      attributeFilter: ['data-collapsed'],
      subtree: true,
    });
  } catch (e) {}
  syncNativeSidebar();
  // #163: 桥接就绪信号。脚本在 components.html 里加载，主文档的胶囊在此之前
  // 还是普通链接；测试（和后续可选的前端逻辑）据此判断「就地筛选已接管」。
  try { doc.documentElement.setAttribute('data-aitool-bridge', 'ready'); } catch (e) {}
})();
</script>
"""


def render_ui_bridge() -> None:
    """注入侧栏交互脚本（幂等：脚本自己用 sessionStorage / DOM 去重）。

    #157: 把 data.json 的 categorySubs 注入桥接脚本，供侧栏分类展开树使用，
    双端共用同一份数据，不在 JS 里硬编码子分类。load_data 有 cache，重复
    读取零成本；保持无参签名，deep link / widget 顺序的回归守卫不受影响。
    """
    subs = (load_data().get("categorySubs") or {})
    payload = json.dumps(subs, ensure_ascii=False).replace("</", "<\\/")
    # #211: 侧栏视图 / 内容导航 radio 的图标映射，与静态端同源。
    nav_icons = {}
    for _meta in WORKBENCH_META.values():
        nav_icons[_meta[1]] = _meta[0]
    nav_icons.update(ANN_ICONS)
    # #237: 工作台「收藏类型」侧栏图标，与静态端 workspaceSidebarButtons 同源。
    nav_icons.update({
        "全部": "all", "工具": "sparkle", "开源项目": "code", "配方": "pen",
        "配方链": "network", "决策记录": "bolt", "每日发现": "sparkle",
        "学习路径": "book", "平替组": "network", "其他": "folder",
    })
    nav_payload = json.dumps(nav_icons, ensure_ascii=False).replace("</", "<\\/")
    # #207: 注入固定版本 CDN 前缀（与 to_cdn_url 共用 CDN_BASE 单一真相源）。
    bridge = (
        _UI_BRIDGE_JS.replace("__CATEGORY_SUBS__", payload)
        .replace("__NAV_ICONS__", nav_payload)
        .replace("__CDN_PREFIX__", CDN_BASE)
        .replace("__BRAND_MARK__", _brand_mark_uri())
    )
    st_component_html(bridge, height=0, scrolling=False)


# #152: 大 hero（logo + 副标题 + 分类快捷入口 + 站内搜索 + 引擎 + 四色入口 + promo）
# 只在「AI资源库」这一栏出现；其他栏目用一条更克制的页头，避免每切一栏都从头
# 看一遍同样的巨型介绍。
TAB_INTRO = {
    "Skill": ("Skill 索引", "可搜索的完整 Skill 列表；上方热点是高星自动榜单。"),
    "技术资源库": ("技术资源库", "覆盖软件测试、开发、架构、运维、嵌入式硬件、网络安全、数据与 AI 工程、移动端与网络通信、学习资源九大层面，每个层面下再按细分方向查找工具与文档。"),
    OSS_TAB: ("开源项目探索", "发现值得关注的 GitHub 开源项目与高星 Skill 仓库，按领域分类浏览，一键直达仓库与中文实战解读。"),
    "方案中心": ("方案中心", "场景配方 · 平替雷达 · 选型决策器 · 每日发现 · 学习路径：把工具组合成方案、找开源平替、按权重选型、每天发现新工具、照学习路线进阶。"),
    WORKSPACE_TAB: ("我的工作台", "汇总你的收藏与标签，把常用的工具、开源项目与方案集中在一处；按类型筛选、打标签、导出清单，登录 WorkBuddy 账号后还能跨设备同步。"),
    "🚀 前线快报": ("AI 前线快报", "按来源聚合的每日快讯，可筛选信源与时间窗。"),
    "关于我们": ("关于我们", "站点定位、内容范围、收录方式、联系渠道与作者博客公众号。"),
}

# #211 UI 统一：方案中心六个视图各有图标/标题/描述，与静态端 WORKBENCH_META 同源。
WORKBENCH_META = {
    "场景配方": ("pen", "场景配方", "按角色挑一套可照做的工具组合，逐条勾选验收清单，进度自动保存。"),
    "平替雷达": ("network", "平替雷达", "给商业工具找开源 / 免费替代，仅陈述可核对的授权与自部署差异。"),
    "选型决策器": ("bolt", "选型决策器", "按硬约束与权重给候选工具打分排序，可命名方案并回放对比。"),
    "每日发现": ("sparkle", "每日发现", "按日期从全站条目里稳定挑选，刷新不变，可分享给同事。"),
    "学习路径": ("book", "学习路径", "把学习网站、工具与场景配方串成可跟做的路线，照着走就能从入门到落地。"),
    "我的工作台": ("folder", "我的工作台", "汇总你的收藏与标签，把常用的工具、配方与决策集中在一处。"),
}
# #211: 关于我们内容导航图标，与静态端 ANN_ICONS 同源。
ANN_ICONS = {"关于本站": "sparkle", "探索本站": "globe", "收录与反馈": "pen", "联系我们": "phone", "关注作者": "users"}


def render_spotlight(
    tab: str,
    items: int | None = None,
    cats: int | None = None,
    category_list: list[str] | None = None,
    selected: str = "全部",
    view: str | None = None,
) -> None:
    """#160 L2 聚焦头：与静态版同源。复用首页 hero 的光斑/图标/徽章/胶囊，
    六个次级栏目统一走这一层；搜索组与 promo 仍是 AI资源库 首页专属。
    快捷分类沿用 ?tab=&category= 深链，点击后由 _apply_deep_link 落到 session_state。
    #211: view 传入方案中心当前视图时，头随视图切换（图标/标题/描述），与静态端一致。"""
    title, desc = TAB_INTRO.get(tab, (tab, ""))
    icon = CATEGORY_ICON_SLUGS.get(tab, "sparkle")
    if view and view in WORKBENCH_META:
        icon, title, desc = WORKBENCH_META[view]
    # 数量持续收录、非定值：焦点头不写死「N 个资源 / N 个分类」，改用定性标签。
    badge_html = (
        f"<span class='cover-badge'>{escape('持续收录 · 分类浏览')}</span>"
        if (items or cats) else ""
    )
    quick = ""
    if category_list:
        chips = []
        for cat in category_list[:6]:
            on = str(cat) == selected
            params = urlencode({"tab": tab, "category": str(cat)})
            chips.append(
                f"<a class='spot-chip{' active' if on else ''}' href='?{params}' "
                f"aria-current={'true' if on else 'false'}>{escape(str(cat))}</a>"
            )
        quick = f"<div class='spotlight-chips' role='group' aria-label='快捷分类'>{''.join(chips)}</div>"
    st.markdown(
        f"<header class='spotlight' data-spotlight='{escape(tab)}' data-view='{escape(view or '')}'>"
        f"<div class='spotlight-row'>"
        f"<span class='side-icon spotlight-icon' data-icon='{escape(icon)}' aria-hidden='true'></span>"
        f"<div class='spotlight-copy'>"
        f"<div class='spotlight-title'>{escape(title)}</div>"
        f"<p class='spotlight-desc'>{escape(desc)}</p></div>{badge_html}</div>{quick}</header>",
        unsafe_allow_html=True,
    )


def render_page_head(tab: str, count: int | None = None) -> None:
    """兼容旧签名；实际输出统一为 L2 聚焦头（#160）。"""
    render_spotlight(tab, items=count)


COVER_TABS = {"技术资源库", "方案中心"}


def render_page_cover(tab: str, count: int | None = None, cats: int | None = None, view: str | None = None) -> None:
    """兼容旧签名；#160 起封面卡并入统一 L2 聚焦头。#211 起支持方案中心视图。"""
    render_spotlight(tab, items=count, cats=cats, view=view)


def render_header(meta: dict, data: dict) -> None:
    # #197: 主 CSS 外置到浏览器可缓存的静态文件（内容指纹防陈旧）。
    # 外置成功时只发一行 @import（~100 字节），避免每次 rerun 重传 ~98KB
    # style 块 + markdown-it 解析；文件缺失时回退到内联，保证本地/无静态目录
    # 环境仍能看到完整样式。
    css_href = _header_css_href()
    if css_href:
        st.markdown(
            f'<style>@import url("{css_href}");</style>',
            unsafe_allow_html=True,
        )
    else:
        st.markdown(
            _HEADER_CSS,
            unsafe_allow_html=True,
        )
    # #152: 大 hero 只服务「AI资源库」；其他栏目交给内容区的紧凑页头
    # （render_tools 里输出，位于标签栏下方，不会浮在标签栏上面）。
    # #156: scope 行换成「搜索分组」标签（button，不是链接）。点标签由桥接脚本
    # 切下方目标组的显隐，不跳页签也不触发 rerun；站内分类改由侧栏 / chips 承担。
    scope_links = "".join(
        f'<button type="button" class="scope-btn{" active" if gi == 0 else ""}" '
        f'data-search-group="{escape(str(group["id"]), quote=True)}" '
        f'title="切换到「{escape(str(group["label"]))}」搜索">{escape(str(group["label"]))}</button>'
        for gi, group in enumerate(_search_groups(data))
    )
    active_tab = str(st.session_state.get("active_tab", "") or "")
    if active_tab not in ("", "AI资源库"):
        # #152: 非首页栏不再输出这套巨型 hero
        return
    st.markdown(
        f"""
        <section class="hero-shell">
            <div class="hero-badge">AITOOL · REMIX</div>
            <img class="hero-logo" src="{_embedded_asset('logo-remix.svg')}" alt="{escape(meta.get('title', '资源导航'))}" />
            <div class="main-title">{escape(meta.get('title', '资源导航'))}</div>
            <div class="subtitle">{escape(meta.get('subtitle', ''))}</div>
            <div class="hero-scope" role="group" aria-label="搜索分组">{scope_links}</div>
        </section>
        """,
        unsafe_allow_html=True,
    )


def render_announcement(data: dict) -> None:
    """渲染「关于我们」栏目。

    数据键沿用栏目改名前的 `announcement`：它同时被 data.json、静态版
    data.js 生成脚本和 ?ann= 深链消费，重命名会牵动多处且没有收益，
    所以只改用户可见的栏目名与文案，内部标识保持不变。
    """
    sections = data.get("announcement", {}).get("sections", [])
    if not sections:
        st.info("暂无关于我们内容")
        return

    ann_map = {s["label"]: s for s in sections}
    labels = list(ann_map.keys())

    active = st.sidebar.radio("内容导航", labels, key="ann_label")
    current = ann_map[active]
    title = escape(str(current.get("title", "关于我们")))
    intro = escape(str(current.get("intro", ""))).replace("\n", "<br/>")
    bullets = current.get("bullets", []) or []
    footer = escape(str(current.get("footer", ""))) if current.get("footer") else ""
    cta_text = escape(str(current.get("ctaText", ""))) if current.get("ctaText") else ""
    cta_url = _safe_href(str(current.get("ctaUrl", ""))) if current.get("ctaUrl") else ""

    # bullets 支持「小标题 + 说明」两项结构（参考 about-us 的分项写法），
    # 同时兼容早期纯字符串列表，历史数据升级后不会整段报错。
    bullet_lines = []
    for idx, line in enumerate(bullets, start=1):
        if isinstance(line, dict):
            label = escape(str(line.get("label", "")))
            text = escape(str(line.get("text", "")))
            body = f"<strong class='ann-label'>{label}</strong>{text}" if label else text
        else:
            body = escape(str(line))
        bullet_lines.append(
            f"<li><span class='ann-no'>{idx:02d}</span><span class='ann-line'>{body}</span></li>"
        )
    bullet_html = "".join(bullet_lines)
    footer_html = f"<div class='ann-footer'>{footer}</div>" if footer else ""
    cta_html = (
        f"<div class='ann-cta-wrap'><a class='ann-cta-btn' href='{cta_url}' target='_self' rel='noopener noreferrer'>{cta_text}</a></div>"
        if cta_text and cta_url != "#"
        else ""
    )

    # #247: 「关注作者」——CSDN 博客 / 微信公众号二维码推广卡片。
    promo_cards = []
    for item in (current.get("promos", []) or []):
        if not isinstance(item, dict):
            continue
        img_name = Path(str(item.get("image", "") or "")).name
        img_src = _embedded_asset(img_name) if img_name else ""
        if not img_src:
            continue
        badge = escape(str(item.get("badge", "") or ""))
        ptitle = escape(str(item.get("title", "") or ""))
        pdesc = escape(str(item.get("desc", "") or ""))
        phint = escape(str(item.get("hint", "") or ""))
        alt = escape(str(item.get("alt", "") or ptitle or "二维码"))
        badge_html = f'<span class="ann-promo-badge">{badge}</span>' if badge else ""
        desc_html = f'<p class="ann-promo-desc">{pdesc}</p>' if pdesc else ""
        hint_html = f'<p class="ann-promo-hint">{phint}</p>' if phint else ""
        raw_href = str(item.get("href", "") or "")
        phref = _safe_href(raw_href) if raw_href else ""
        qr_img = f'<img src="{img_src}" alt="{alt}" loading="lazy" />'
        if phref and phref != "#":
            link_label = escape(str(item.get("linkLabel", "") or "查看主页"))
            qr_html = (
                f'<a class="ann-promo-qr" href="{phref}" target="_blank" '
                f'rel="noopener noreferrer" title="{link_label}">{qr_img}</a>'
            )
            promo_link_html = (
                f'<a class="ann-promo-link" href="{phref}" target="_blank" '
                f'rel="noopener noreferrer">{link_label} ↗</a>'
            )
        else:
            qr_html = f'<div class="ann-promo-qr">{qr_img}</div>'
            promo_link_html = ""
        promo_cards.append(
            '<article class="ann-promo">'
            f"{qr_html}"
            '<div class="ann-promo-body">'
            f"{badge_html}"
            f'<h3 class="ann-promo-title">{ptitle}</h3>'
            f"{desc_html}{hint_html}{promo_link_html}"
            "</div></article>"
        )
    promos_html = f'<div class="ann-promos">{"".join(promo_cards)}</div>' if promo_cards else ""

    # #248: 作者主页链接行（CSDN 博客 / GitHub 主页）
    link_items = []
    for link in (current.get("links", []) or []):
        if not isinstance(link, dict):
            continue
        llabel = escape(str(link.get("label", "") or ""))
        raw_lhref = str(link.get("href", "") or "")
        lhref = _safe_href(raw_lhref) if raw_lhref else ""
        if not llabel or not lhref or lhref == "#":
            continue
        link_items.append(
            f'<a class="ann-link-btn" href="{lhref}" target="_blank" '
            f'rel="noopener noreferrer">{llabel} ↗</a>'
        )
    links_html = f'<div class="ann-links">{"".join(link_items)}</div>' if link_items else ""

    st.markdown(
        """
        <style>
        .ann-shell {
            position: relative;
            background: linear-gradient(155deg, #ffffff 0%, #f6fbff 55%, #eef8ff 100%);
            border: 1px solid #d5e7f4;
            border-radius: 18px;
            padding: 18px 18px 14px;
            box-shadow: 0 12px 26px rgba(24, 58, 91, 0.1);
            overflow: hidden;
            margin-top: 4px;
        }
        .ann-shell::before {
            content: "";
            position: absolute;
            inset: 0 auto auto 0;
            width: 100%;
            height: 4px;
            background: linear-gradient(90deg, #ff8a4d, #2eb1c7);
        }
        .ann-kicker {
            display: inline-block;
            font-size: 0.72rem;
            font-weight: 700;
            color: #2f6e96;
            background: #edf7ff;
            border: 1px solid #c9e2f5;
            border-radius: 999px;
            padding: 3px 10px;
            margin-bottom: 10px;
        }
        .ann-title {
            font-size: 1.28rem;
            font-weight: 800;
            color: #14263a;
            line-height: 1.28;
            margin-bottom: 8px;
        }
        .ann-intro {
            color: #33485e;
            font-size: 0.95rem;
            line-height: 1.65;
            margin-bottom: 12px;
        }
        .ann-list {
            list-style: none;
            padding: 0;
            margin: 0;
            display: grid;
            gap: 8px;
        }
        .ann-list li {
            display: flex;
            gap: 10px;
            align-items: flex-start;
            background: #ffffff;
            border: 1px solid #ddeaf6;
            border-radius: 12px;
            padding: 9px 10px;
        }
        .ann-no {
            display: inline-flex;
            align-items: center;
            justify-content: center;
            min-width: 28px;
            height: 22px;
            border-radius: 999px;
            background: #e8f5ff;
            border: 1px solid #c8e4f8;
            color: #2d6d94;
            font-weight: 800;
            font-size: 0.74rem;
            letter-spacing: 0.04em;
        }
        .ann-line {
            color: #2a3e52;
            line-height: 1.52;
            font-size: 0.9rem;
        }
        .ann-label {
            display: inline-block;
            margin-right: 8px;
            color: #2f6e96;
            font-weight: 700;
        }
        .ann-label::after {
            content: " · ";
            color: #8896a4;
            font-weight: 400;
        }
        .ann-footer {
            margin-top: 12px;
            border-radius: 10px;
            border: 1px solid #d4e7f8;
            background: #f4faff;
            color: #2b5a7b;
            padding: 9px 11px;
            font-size: 0.86rem;
            font-weight: 600;
        }
        .ann-cta-wrap {
            margin-top: 12px;
            display: flex;
        }
        .ann-cta-btn {
            display: inline-flex;
            align-items: center;
            justify-content: center;
            padding: 8px 14px;
            border-radius: 10px;
            text-decoration: none !important;
            font-size: 0.86rem;
            font-weight: 700;
            color: #ffffff !important;
            border: 1px solid #2f89ac;
            background: linear-gradient(135deg, #ff8b53 0%, #2f9ab1 100%);
            box-shadow: 0 8px 16px rgba(39, 109, 138, 0.25);
            transition: transform 0.16s ease, box-shadow 0.16s ease;
        }
        .ann-cta-btn:hover {
            transform: translateY(-1px);
            box-shadow: 0 10px 18px rgba(39, 109, 138, 0.32);
        }
        /* #247: 关注作者——二维码推广卡片（与静态端同款） */
        .ann-promos {
            display: grid;
            gap: 12px;
            margin-top: 4px;
        }
        .ann-promo {
            display: flex;
            align-items: center;
            gap: 14px;
            padding: 14px;
            border: 1px solid #ddeaf6;
            border-radius: 14px;
            background: #ffffff;
            transition: border-color .16s ease, box-shadow .16s ease, transform .16s ease;
        }
        .ann-promo:hover {
            border-color: var(--color-primary, #5961f9);
            box-shadow: 0 8px 20px -10px rgba(21, 48, 79, .28);
            transform: translateY(-1px);
        }
        .ann-promo-qr {
            flex: 0 0 auto;
            display: grid;
            place-items: center;
            width: 128px;
            height: 128px;
            padding: 8px;
            border: 1px solid #e3ebf5;
            border-radius: 12px;
            background: #ffffff;
        }
        .ann-promo-qr img {
            display: block;
            width: 100%;
            height: 100%;
            object-fit: contain;
            border-radius: 6px;
        }
        .ann-promo-body {
            min-width: 0;
            display: grid;
            gap: 6px;
            align-content: center;
        }
        .ann-promo-badge {
            display: inline-block;
            width: fit-content;
            padding: 2px 9px;
            border-radius: 999px;
            background: #eef0ff;
            color: #4b52e0;
            font-size: 0.7rem;
            font-weight: 700;
        }
        .ann-promo-title {
            margin: 0;
            font-size: 1rem;
            font-weight: 800;
            color: #14263a;
            line-height: 1.35;
        }
        .ann-promo-desc {
            margin: 0;
            font-size: 0.84rem;
            line-height: 1.55;
            color: #4b5563;
        }
        .ann-promo-hint {
            margin: 0;
            font-size: 0.76rem;
            font-weight: 600;
            color: #4b52e0;
        }
        a.ann-promo-qr { text-decoration: none; }
        .ann-promo-link {
            display: inline-block;
            width: fit-content;
            font-size: 0.78rem;
            font-weight: 700;
            color: #4b52e0 !important;
            text-decoration: none !important;
        }
        .ann-promo-link:hover { text-decoration: underline !important; }
        .ann-links {
            display: flex;
            flex-wrap: wrap;
            gap: 8px;
            margin-top: 12px;
        }
        .ann-link-btn {
            display: inline-flex;
            align-items: center;
            gap: 4px;
            padding: 7px 14px;
            border-radius: 999px;
            border: 1px solid #cfe3f5;
            background: #f4faff;
            color: #2b5a7b !important;
            font-size: 0.82rem;
            font-weight: 700;
            text-decoration: none !important;
            transition: border-color .16s ease, background .16s ease, transform .16s ease;
        }
        .ann-link-btn:hover {
            border-color: #5961f9;
            background: #eef0ff;
            color: #4b52e0 !important;
            transform: translateY(-1px);
        }
        @media (min-width: 640px) {
            .ann-promos { grid-template-columns: repeat(2, minmax(0, 1fr)); }
        }
        html[data-theme="dark"] .ann-promo {
            background: #20242a;
            border-color: #313741;
        }
        html[data-theme="dark"] .ann-promo-qr { background: #ffffff; }
        html[data-theme="dark"] .ann-promo-title { color: #e6e8ea; }
        html[data-theme="dark"] .ann-promo-desc { color: #aab6c2; }
        html[data-theme="dark"] .ann-promo-badge { background: #2d3160; color: #a9b0ff; }
        html[data-theme="dark"] .ann-promo-hint { color: #a9b0ff; }
        html[data-theme="dark"] .ann-promo-link { color: #a9b0ff !important; }
        html[data-theme="dark"] .ann-link-btn {
            background: #20242a; border-color: #313741; color: #aab6c2 !important;
        }
        html[data-theme="dark"] .ann-link-btn:hover {
            border-color: #5961f9; background: #262b3a; color: #c3c8ff !important;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )

    # #247: 用拼接字符串输出，避免 Markdown 把缩进成块的 HTML（尤其无 bullets 的推广页）
    # 当成代码块转义；也顺带让整段结构在 AppTest 里更好断言。
    bullets_block = f'<ul class="ann-list">{bullet_html}</ul>' if bullet_html else ""
    ann_html = (
        '<section class="ann-shell">'
        '<div class="ann-kicker">ABOUT US</div>'
        f'<div class="ann-title">{title}</div>'
        f'<div class="ann-intro">{intro}</div>'
        f"{bullets_block}{promos_html}{links_html}{footer_html}{cta_html}"
        "</section>"
    )
    st.markdown(ann_html, unsafe_allow_html=True)


def render_skill_hotspots(data: dict) -> None:
    seed_groups = data.get("skillHotspots", [])
    if not seed_groups:
        return
    # #192: 设置开关从侧栏底部搬进热门看板标题行右侧（与静态端一致），
    # 整块都在 fragment 内——定时刷新只重跑这段，搜索框/对比选择不受影响（#26）。
    _render_skill_hotspots_body(seed_groups=seed_groups)


@_fragment_run_every(SKILL_HOTSPOT_REFRESH_INTERVAL_SECONDS)
def _render_skill_hotspots_body(seed_groups: list[dict]) -> None:
    """Render the hotspot cards. Runs in a server-side fragment so the
    periodic re-pull never issues a full-page reload (#26)."""
    # #192: 「定时更新 / 刷新」从侧栏底部搬进看板标题行右侧，与标题同一排。
    # Streamlit 控件不能嵌进 st.markdown 的 HTML，所以用 columns：左列出标题，
    # 右列放原生控件。控件必须先读（auto_collect 决定要不要拉数据），标题
    # 等状态算完再写回左列——同一列允许重复 with，DOM 顺序仍是「先标题后卡片」。
    _head_left, _head_right = st.columns([1, 1], vertical_alignment="center")
    # 左列先放占位符：标题文案要等 fetch 完算出「自动/缓存」状态才知道，
    # 用 empty() 占住左列位置，后面再回填，才能和右列控件真正同一行。
    _title_slot = _head_left.empty()
    with _head_right:
        # 再嵌一层列把控件推到最右，贴合用户给的「标题行右侧」位置。
        _spacer, _settings = st.columns([1, 1], vertical_alignment="center")
        with _settings:
            # 开关与刷新按钮并排一行，整组与左侧标题齐平；不要上下堆叠把
            # 标题行撑成两行高（#192）。
            _toggle_col, _button_col = st.columns([2, 1], vertical_alignment="center")
            with _toggle_col:
                auto_collect = st.toggle(
                    "定时更新",
                    value=True,
                    key="skillhot_auto_collect",
                    help=f"开启后每 {SKILL_HOTSPOT_REFRESH_MINUTES} 分钟自动拉取一次热点 Skill 仓库信息。",
                )
            with _button_col:
                _refresh_help = "手动重新拉取热点 Skill 仓库信息，并更新本看板。"
                if st.button("刷新", key="skillhot_refresh", help=_refresh_help):
                    st.session_state["skillhot_nonce"] = int(st.session_state.get("skillhot_nonce", 0)) + 1

    if auto_collect:
        _bump_skillhot_nonce_if_new_window()

    nonce = int(st.session_state.get("skillhot_nonce", 0))
    nonce_applied = int(st.session_state.get("skillhot_nonce_applied", 0))
    refresh_nonce = nonce if nonce > nonce_applied else 0
    query_nonce = nonce if nonce > 0 else 0
    groups = seed_groups
    fetch_errors: list[str] = []
    if auto_collect or nonce > 0:
        if refresh_nonce:
            with st.spinner("正在刷新 Skill 热点数据..."):
                groups, fetch_errors = fetch_skill_hotspots(seed_groups=seed_groups, nonce=query_nonce)
            st.session_state["skillhot_nonce_applied"] = nonce
        else:
            groups, fetch_errors = fetch_skill_hotspots(seed_groups=seed_groups, nonce=query_nonce)
    used_stale_snapshot = STALE_SKILLHOT_SNAPSHOT_MARK in fetch_errors
    fetch_errors = [x for x in fetch_errors if x != STALE_SKILLHOT_SNAPSHOT_MARK]

    # #188: 原来这里三条 st.caption 把热门工具网格和热点看板撑开近 100px。
    # 挪进同一个板块头下的小字，两块紧贴成一个连续看板。
    if auto_collect:
        status = f"按 Star 初筛 · 收录 15.2k+ Star 仓库 · 每 {SKILL_HOTSPOT_REFRESH_MINUTES} 分钟自动更新"
    else:
        status = "按 Star 初筛 · 收录 15.2k+ Star 仓库 · 当前为静态数据"
    if used_stale_snapshot:
        status += " · 已加载本地缓存，可手动刷新"
    status_html = f"<span class='skillhot-status'>{escape(status)}</span>"
    _title_slot.markdown(
        f"<div class='skillhot-head'>高星仓库精选{status_html}</div>",
        unsafe_allow_html=True,
    )

    # #249: 分组改成并排 tab 切换，一次只渲染当前组，避免三组纵向堆叠太占屏幕。
    group_blocks: list[dict] = []
    for group in groups:
        category_raw = str(group.get("category", "热点分类") or "热点分类")
        category = escape(category_raw)
        updated_at = escape(str(group.get("updatedAt", "")))
        items = group.get("items", []) or []
        cards: list[str] = []
        for item in items:
            name = escape(str(item.get("name", "未命名 Skill")))
            star = escape(str(item.get("star", "N/A")))
            archived = bool(item.get("archived", False))
            archived_html = "<span class='skillhot-archived'>已归档</span>" if archived else ""
            desc = escape(str(item.get("summary", "暂无说明")))
            download_url = str(item.get("downloadUrl", "")).strip()
            download_href = _safe_href(download_url)
            download_cmd = escape(str(item.get("downloadCmd", "")).strip())
            fresh_at = escape(str(item.get("freshAt", "")).strip())
            download_html = (
                f"<a href='{download_href}' target='_blank' rel='noopener noreferrer'>下载地址</a>"
                if download_href != "#"
                else "下载地址待补充"
            )
            scenarios = item.get("scenarios", []) or []
            scenario_html = "".join(f"<span class='skillhot-tag'>{escape(str(x))}</span>" for x in scenarios[:5])
            cmd_html = f"<div class='skillhot-row'>命令：<code>{download_cmd}</code></div>" if download_cmd else ""
            fresh_html = f"<div class='skillhot-row'>最近提交：{fresh_at}</div>" if fresh_at else ""
            cards.append(
                "<article class='skillhot-card'>"
                "<div class='skillhot-top'>"
                f"<div class='skillhot-name'>{name}{archived_html}</div>"
                f"<span class='skillhot-star'>⭐ {star}</span>"
                "</div>"
                f"<div class='skillhot-desc'>{desc}</div>"
                f"<div class='skillhot-row'>下载：{download_html}</div>"
                f"{cmd_html}"
                f"{fresh_html}"
                f"<div class='skillhot-tags'>{scenario_html}</div>"
                "</article>"
            )
        group_blocks.append({
            "label": f"{category_raw} ({len(items)})",
            "category": category,
            "stamp": f" · 更新于 {updated_at}" if updated_at else "",
            "cards": "".join(cards),
        })

    # #249: 原生 st.tabs 样式换成站点同款胶囊分段控件（深浅色都适配）。
    if len(group_blocks) > 1:
        st.markdown(
            """<style>
            [data-testid="stTabs"] [role="tablist"],
            [data-testid="stTabs"] [data-baseweb="tab-list"] {
                gap: 6px; background: #f1f3f5; padding: 4px; border-radius: 12px;
                width: fit-content; max-width: 100%; overflow-x: auto;
                border-bottom: 0 !important; box-shadow: none !important;
            }
            [data-testid="stTabs"] [data-testid="stTab"],
            [data-testid="stTabs"] [data-baseweb="tab"] {
                height: 34px; padding: 0 14px; border-radius: 9px;
                background: transparent; font-size: 0.84rem; font-weight: 600;
                color: #5f6673; border: 0 !important;
            }
            [data-testid="stTabs"] [data-testid="stTab"]::after,
            [data-testid="stTabs"] [data-testid="stTab"]::before,
            [data-testid="stTabs"] [role="tablist"]::after,
            [data-testid="stTabs"] .react-aria-SelectionIndicator,
            [data-testid="stTabs"] [data-baseweb="tab-highlight"],
            [data-testid="stTabs"] [data-baseweb="tab-border"] { display: none !important; }
            [data-testid="stTabs"] [data-testid="stTab"] p { font-size: 0.84rem; font-weight: 600; }
            [data-testid="stTabs"] [aria-selected="true"] {
                background: #ffffff !important; color: #4b52e0 !important;
                box-shadow: 0 1px 4px rgba(21, 48, 79, .12);
            }
            html[data-theme="dark"] [data-testid="stTabs"] [role="tablist"],
            html[data-theme="dark"] [data-testid="stTabs"] [data-baseweb="tab-list"] { background: #26292e; }
            html[data-theme="dark"] [data-testid="stTabs"] [data-testid="stTab"],
            html[data-theme="dark"] [data-testid="stTabs"] [data-baseweb="tab"] { color: #9aa1a9; }
            html[data-theme="dark"] [data-testid="stTabs"] [aria-selected="true"] {
                background: #20242a !important; color: #c3c8ff !important; box-shadow: none;
            }
            </style>""",
            unsafe_allow_html=True,
        )

    def _group_markup(block: dict) -> str:
        return (
            "<section class='skillhot-shell'><section class='skillhot-group' role='tabpanel'>"
            f"<div class='skillhot-group-title'>{block['category']}{block['stamp']}</div>"
            f"<div class='skillhot-grid'>{block['cards']}</div>"
            "</section></section>"
        )

    # #192: 标题已移到上面的 columns 左列，这里只渲染当前分组的卡片网格。
    if len(group_blocks) > 1:
        tabs = st.tabs([blk["label"] for blk in group_blocks])
        for tab, blk in zip(tabs, group_blocks):
            with tab:
                st.markdown(_group_markup(blk), unsafe_allow_html=True)
    elif group_blocks:
        st.markdown(_group_markup(group_blocks[0]), unsafe_allow_html=True)
    if fetch_errors:
        st.caption(f"自动采集提示：{len(fetch_errors)} 个仓库本轮拉取失败，已自动回退缓存/静态数据。")


def _category_selector(
    label: str,
    options: list[str],
    key: str,
    sidebar: bool = False,
    format_func=None,
) -> str | None:
    """Category pills with a fallback for the declared minimum Streamlit.

    ``sidebar=True`` renders a vertical radio in the left sidebar so the
    Streamlit build mirrors ai-bot.cn's sidebar navigation (#138). The default
    stays in the main panel for the compatibility tests and special panels.

    ``format_func`` decorates the visible label (e.g. ``AI资源库 (39)``) without
    changing the widget's stored value, mirroring the static sidebar counts.

    ``st.pills`` only landed in Streamlit 1.40, and ``width=`` even later,
    while requirements.txt allows 1.37. On older releases the whole tools
    section used to crash with AttributeError, so fall back to a horizontal
    radio there. The widget state is pre-seeded in session_state under ``key``,
    which is why no ``default``/``index`` argument is passed.
    """
    if sidebar:
        kwargs = {
            "horizontal": False,
            "label_visibility": "collapsed",
        }
        if format_func is not None:
            kwargs["format_func"] = format_func
        return st.sidebar.radio(label, options, key=key, **kwargs)

    if hasattr(st, "pills"):
        kwargs = {
            "label": label,
            "options": options,
            "selection_mode": "single",
            "key": key,
            "label_visibility": "collapsed",
        }
        if format_func is not None:
            kwargs["format_func"] = format_func
        try:
            return st.pills(width="stretch", **kwargs)
        except TypeError:
            return st.pills(**kwargs)
    fallback = {
        "horizontal": True,
        "label_visibility": "collapsed",
    }
    if format_func is not None:
        fallback["format_func"] = format_func
    return st.radio(label, options, key=key, **fallback)


SECTION_PREVIEW_COUNT = 20
# #160/#168: 有分类的列表栏目统一走「一分类一板块」，与静态版 SECTION_TABS 同步。
# 技术资源库也是列表栏目（测试工具 + 学习资源共 10 个分类），「全部」必须按左侧
# 目录分组铺开；只有方案中心是独立工作台面板。
SECTION_TABS = ("AI资源库", TEST_TOOLSET_TAB)
SECTION_DEFS = (
    ("hot", "热门工具", "hot"),
)
# #147: 热门工具只给固定入口，不给「查看更多」；最新收录整块下线。
# #188: 12 个（两行）为一批，按小时轮换展示；池子仍来自 data.json 的「热门」标签。
HOT_ROW_COUNT = 12
HOT_ROTATE_SECONDS = 3600

# 分类 -> 线性图标 slug，和 scripts/generate_sidebar_icons.py 的 CATEGORY_ICONS
# 保持一致（有守卫测试比对），板块标题左边用的是同一套图标。
CATEGORY_ICON_SLUGS = {
    "全部": "all",
    # #160 栏目级图标，与 generate_sidebar_icons.py / app.js 同源
    "Prompt": "sparkle",
    "Skill": "brain",
    "MCP": "plug",
    "OpenClaw": "users",
    "技术资源库": "flask",
    "方案中心": "layers",
    "我的工作台": "folder",
    "AI资源库": "sparkle",
    # #222/#224: 技术资源库九大分类（大分类 -> 子分类两级导航）
    "测试工具": "flask",
    "开发资源": "code",
    "架构设计": "layers",
    "运维部署": "server",
    "学习资源": "book",
    "单片机与开发板": "cube",
    "EDA与电路设计": "layers",
    "RTOS实时系统": "gear",
    "硬件调试与工具链": "terminal",
    "物联网平台": "network",
    "渗透测试": "shield",
    "密码学": "badge",
    "漏洞情报": "bug",
    "安全加固": "gear",
    "合规标准": "file",
    "数据管道与编排": "network",
    "数据仓库与湖仓": "server",
    "BI与可视化": "monitor",
    "MLOps": "gear",
    "LLM应用开发": "sparkle",
    "Android开发": "phone",
    "iOS开发": "phone",
    "跨平台开发": "layers",
    "网络协议与标准": "globe",
    "抓包与诊断": "plug",
    "CDN与内容分发": "globe",
    "嵌入式与硬件": "cube",
    "安全与网络安全": "shield",
    "数据与AI工程": "network",
    "移动端与网络通信": "globe",
    "AI聊天助手": "chat",
    "AI智能体": "brain",
    "AI设计": "palette",
    "AI音频": "mic",
    "AI搜索": "globe",
    "AI内容检测": "shield",
    "AI提示指令": "sparkle",
    "AI图像": "image",
    "AI视频": "video",
    "AI写作": "pen",
    "AI编程": "code",
    "AI语音": "mic",
    "数据文档": "file",
    "本地部署": "server",
    "智能体": "brain",
    "效率工具": "bolt",
    "安全合规": "shield",
    "开发工具": "terminal",
    "设计工具": "palette",
    "AI3D": "cube",
    "AI训练模型": "network",
    "AI开发平台": "network",
    "模型社区": "network",
    "AI办公": "folder",
    "AI影音编辑": "film",
    "支付与卡": "card",
    "接口/自动化测试工具": "plug",
    "性能测试工具": "gauge",
    "安全测试工具": "shield",
    "缺陷/用例管理工具": "clipboard",
    "移动端测试工具": "phone",
    "AI测试专属工具": "flask",
    "国际化测试工具": "globe",
    "社区交流": "chat",
    "课程平台": "cap",
    "资讯知识库": "news",
    "官方文档": "file",
}

# #145: 分类板块用紧凑卡片（参考站那种「小图标 + 名称 + 一行描述」的密排格子），
# 所以单独一套标记，不复用宽卡片——宽卡片信息多但一屏放不下 6 列 × 20 个。
def _sub_labels_for(item: dict, subs: list[dict]) -> str:
    """#163: 这张卡片匹配哪些子分类标签（用 | 分隔），供前端就地筛选。
    与 _sub_items 用同一套关键词规则，保证前端显隐和服务端筛选结果一致。"""
    hay = " ".join(
        [str(item.get("name", "")), str(item.get("description", ""))]
        + [str(t) for t in item.get("tags", [])]
    ).lower()
    labels = []
    for rule in subs:
        if _sub_rule_hit(item, rule, hay):
            labels.append(str(rule.get("label", "")))
    return "|" + "|".join(labels) + "|" if labels else ""


def _mini_card_html(
    item: dict,
    link_failed: dict,
    local_icons: dict,
    name_overrides: dict,
    sub_labels: str = "",
    idx: int = 0,
    hidden: bool = False,
) -> str:
    item_name = escape(item.get("name", "未命名"))
    item_url = _safe_href(item.get("url", ""))
    forced_icon = specific_icon_override(item, local=local_icons, name_overrides=name_overrides)
    icon_primary = escape(forced_icon, quote=True) if forced_icon else escape(
        favicon_primary(item.get("url", "")), quote=True
    )
    icon_fallback_1 = escape(favicon_fallback_1(item.get("url", "")), quote=True)
    icon_fallback_2 = escape(favicon_fallback_2(item.get("url", "")), quote=True)
    item_initial = escape((item.get("name", "？")[:1] or "？"))
    item_desc = escape(item.get("description", "暂无描述"))
    # #206: 价格/许可徽标——只映射 compare 里现成的字段，不推断能力；
    # 未收录时不渲染容器，卡片上不留空标签行。
    _badges = price_license_badges(item)
    _badge_html = (
        "<span class='mini-badges'>"
        + "".join(
            f"<span class='pl-badge pl-{escape(b['tone'])}' title='价格 / 开源信息由人工整理，仅供参考，请以官网为准'>{escape(b['text'])}</span>"
            for b in _badges
        )
        + "</span>"
        if _badges
        else ""
    )
    warn = "<i class='mini-warn' title='链接异常'></i>" if _link_is_bad(item.get("url", ""), link_failed) else ""
    feedback_params = urlencode(
        {
            "template": "data-feedback.yml",
            "title": f"[纠错] {item.get('name', '')}",
            "name": item.get("name", ""),
            "url": item.get("url", ""),
        }
    )
    attrs = f" data-subs='{sub_labels}'" if sub_labels else ""
    if hidden:
        attrs += " hidden"
    cdn_icon = to_cdn_url(icon_primary)
    cdn_attr = f" data-cdn='{escape(cdn_icon, quote=True)}'" if cdn_icon else ""
    return (
        f"<div class='mini-card' data-url='{item_url}' data-idx='{int(idx)}'{attrs}>"
        f"<img class='mini-icon' src='{icon_primary}'{cdn_attr} data-fallback1='{icon_fallback_1}' data-fallback2='{icon_fallback_2}' "
        "alt='' loading='lazy' "
        "onerror=\"if(this.dataset.cdn&&!this.dataset.triedCDN){this.dataset.triedCDN='1';this.src=this.dataset.cdn;}else if(!this.dataset.tried1){this.dataset.tried1='1';this.src=this.dataset.fallback1;}else if(!this.dataset.tried2){this.dataset.tried2='1';this.src=this.dataset.fallback2;}else{this.style.visibility='hidden';}\"/>"
        f"<span class='mini-initial'>{item_initial}</span>"
        f"<span class='mini-text'><span class='mini-name'>{item_name}</span>"
        f"<span class='mini-desc'>{item_desc}</span>"
        f"{_badge_html}</span>"
        f"{warn}"
        # 整卡片可点：覆盖式链接（<a> 不能嵌套，只好用绝对定位的兄弟节点）
        f"<a class='mini-hit' href='{item_url}' target='_blank' rel='noopener noreferrer' "
        f"aria-label='打开 {item_name}' title='{item_name} · {escape(item.get('description', ''))[:60]}'></a>"
        f"<a class='mini-fix' href='https://github.com/LUCAS-LYX025/aitool-remix/issues/new?{feedback_params}' "
        "target='_blank' rel='noopener noreferrer' title='链接失效、描述失实、分类错误都可以反馈'>纠错</a>"
        + "</div>"
    )


def _category_groups(
    items: list[dict], categories: list[str] | None = None
) -> list[tuple[str, list[dict]]]:
    """Split items into per-category buckets, ordered like the sidebar (#166).

    Board order must mirror the sidebar directory order (data.json's business
    order), not size — otherwise the right-hand sections look shuffled and
    "incomplete" compared with the left menu. Categories not present in the
    directory (unexpected data) fall back to the tail, biggest first.
    """
    buckets: dict[str, list[dict]] = {}
    for it in items:
        buckets.setdefault(str(it.get("category") or "未分类"), []).append(it)
    order = {str(c): i for i, c in enumerate(categories or [])}
    tail = len(order)
    return sorted(
        buckets.items(),
        key=lambda kv: (order.get(kv[0], tail), -len(kv[1]), kv[0]),
    )


def _sub_rule_hit(item: dict, rule: dict, hay: str | None = None) -> bool:
    """#181: 一条子目录规则是否命中某个条目。

    两种写法并存：老规则按 keywords 在 name/description/tags 里模糊匹配；
    ``match_sub`` 直接比 ``subcategory``（MCP 并入 AI资源库后，子目录就是原本的
    分类值，靠关键词猜不准，也会误伤）。
    """
    needle = str(rule.get("match_sub") or "").strip()
    if needle:
        return str(item.get("subcategory") or item.get("category") or "") == needle
    keywords = rule.get("keywords") or []
    needles = [str(k).lower() for k in keywords if str(k).strip()]
    if not needles:
        return False
    if hay is None:
        hay = " ".join(
            [str(item.get("name", "")), str(item.get("description", ""))] + [str(t) for t in item.get("tags", [])]
        ).lower()
    return any(n in hay for n in needles)


def _sub_items(items: list[dict], rule: dict) -> list[dict]:
    """按一条子目录规则筛条目；规则为空返回空列表（不过滤）。"""
    if not (rule.get("match_sub") or rule.get("keywords")):
        return []
    return [it for it in items if _sub_rule_hit(it, rule)]


def _active_open_from_query() -> str:
    """哪个板块处于展开态（query 里的 open=cat:xxx）。

    展开/收起走链接 + query，不再用 st.button：这样「查看更多」能和子分类胶囊
    排在同一行（参考站版式），点完也不会跳走——链接带 #sec-<分类> 锚点。
    """
    return str(_get_query_params().get("open", "") or "")


def _active_sub_from_query() -> tuple[str, str]:
    """Which (category, sub-label) chip is currently selected, straight from the
    URL so a full-page chip navigation keeps working without session state."""
    params = _get_query_params()
    return str(params.get("subcat", "") or ""), str(params.get("sub", "") or "")


def _section_chips_html(cat: str, subs: list[dict], active: str, tab: str, selected: str, open_key: str = "") -> str:
    if not subs:
        return ""
    base = {"tab": tab}
    if selected and selected != "全部":
        base["category"] = selected
    if open_key:
        base["open"] = open_key
    frag = f"#sec-{cat}"
    chips = []
    for label in ["全部"] + [s["label"] for s in subs]:
        params = dict(base)
        params["subcat"] = cat
        if label != "全部":
            params["sub"] = label
        cls = "section-chip active" if (label == active) or (label == "全部" and not active) else "section-chip"
        chips.append(f"<a class='{cls}' href='?{urlencode(params)}{frag}'>{escape(label)}</a>")
    return f"<div class='section-chips'>{''.join(chips)}</div>"


def _tool_card_html(item: dict, link_failed: dict, local_icons: dict, name_overrides: dict) -> str:
    """Shared card markup (issue #141) so section grids reuse the exact same
    structure as the main result grid — one place for icon fallbacks, hover
    extras and the pre-filled feedback entry."""
    item_name = escape(item.get("name", "未命名"))
    item_url = _safe_href(item.get("url", ""))
    item_domain = escape(get_domain(item.get("url", "")))
    forced_icon = specific_icon_override(item, local=local_icons, name_overrides=name_overrides)
    icon_primary = escape(forced_icon, quote=True) if forced_icon else escape(
        favicon_primary(item.get("url", "")), quote=True
    )
    icon_fallback_1 = escape(favicon_fallback_1(item.get("url", "")), quote=True)
    icon_fallback_2 = escape(favicon_fallback_2(item.get("url", "")), quote=True)
    item_initial = escape((item.get("name", "？")[:1] or "？"))
    item_desc = escape(item.get("description", "暂无描述")).replace("\n", "<br/>")
    # #206: 价格/许可只读徽标（compare 现成字段，仅供参考）；空则不渲染容器。
    _badges = price_license_badges(item)
    badge_html = (
        "<div class='card-badges'>"
        + "".join(
            f"<span class='pl-badge pl-{escape(b['tone'])}' title='价格 / 开源信息由人工整理，仅供参考，请以官网为准'>{escape(b['text'])}</span>"
            for b in _badges
        )
        + "</div>"
        if _badges
        else ""
    )
    tags = "".join(f"<span class='tag'>{escape(str(t))}</span>" for t in item.get("tags", [])[:4])
    category_html = (
        f"<span class='card-category'>{escape(str(item.get('category')))}</span>" if item.get("category") else ""
    )
    link_warn_html = (
        "<span style='margin-left:6px;padding:1px 6px;border-radius:8px;background:#ffe4e4;color:#b42318;font-size:11px;'>链接异常</span>"
        if _link_is_bad(item.get("url", ""), link_failed)
        else ""
    )
    cdn_icon = to_cdn_url(icon_primary)
    cdn_attr = f" data-cdn='{escape(cdn_icon, quote=True)}'" if cdn_icon else ""
    card_html = (
        "<div class='card-cell'>"
        f"<a class='card-link' href='{item_url}' target='_blank' rel='noopener noreferrer'>"
        "<article class='card-wrap'>"
        "<div class='card-top'>"
        "<div class='card-left'>"
        f"<img class='card-icon' src='{icon_primary}'{cdn_attr} data-fallback1='{icon_fallback_1}' data-fallback2='{icon_fallback_2}' "
        "alt='' loading='lazy' "
        "onerror=\"if(this.dataset.cdn&&!this.dataset.triedCDN){this.dataset.triedCDN='1';this.src=this.dataset.cdn;}else if(!this.dataset.tried1){this.dataset.tried1='1';this.src=this.dataset.fallback1;}else if(!this.dataset.tried2){this.dataset.tried2='1';this.src=this.dataset.fallback2;}else{this.style.display='none';this.nextElementSibling.style.display='grid';}\"/>"
        f"<span class='card-icon-fallback' style='display:none'>{item_initial}</span>"
        "<div class='card-title-wrap'>"
        f"<div class='card-title' title='{item_name}'>{item_name}</div>"
        f"<div class='card-meta' title='{item_domain}'>{item_domain}</div>"
        "</div>"
        "</div>"
        f"{link_warn_html}"
        "</div>"
        f"<div class='card-desc'>{item_desc}</div>"
        "</article>"
        "</a>"
        "<div class='card-extra'>"
        f"{badge_html}"
        f"<div class='tags-wrap'>{tags}</div>"
        "<div class='card-foot'>"
        f"{category_html}"
        "<span class='go-mark'>点击跳转</span>"
        "</div>"
    )
    feedback_params = urlencode(
        {
            "template": "data-feedback.yml",
            "title": f"[纠错] {item.get('name', '')}",
            "name": item.get("name", ""),
            "url": item.get("url", ""),
        }
    )
    card_html += (
        f"<a class='card-fix' href='https://github.com/LUCAS-LYX025/aitool-remix/issues/new?{feedback_params}' "
        "target='_blank' rel='noopener noreferrer' title='链接失效、描述失实、分类错误都可以反馈'>纠错 / 建议更新</a>"
        "</div>"
        "</div>"
    )
    return card_html


def _section_items(data: dict, tab: str, kind: str) -> list[dict]:
    """Build the pool for a curated section (issue #141).

    Hot = entries explicitly tagged 热门 (fallback to the tab's front-runners);
    Latest = most recently appended entries in the source data (its natural
    collection order). Both stay within the current tab so a section never
    advertises tools from another column."""
    items, _ = section_payload(data, tab)
    if kind == "hot":
        pool = [it for it in items if "热门" in (it.get("tags") or [])]
        return pool or items[:SECTION_PREVIEW_COUNT]
    return list(reversed(items))[: max(24, SECTION_PREVIEW_COUNT * 4)]


def _render_one_section(
    key: str, title: str, icon: str, pool: list[dict], link_failed: dict, local_icons: dict, name_overrides: dict
) -> None:
    """One collapsible board: a compact grid + an in-place '查看更多' toggle."""
    if not pool:
        return
    expanded = bool(st.session_state.get(f"section_expanded_{key}", False))
    refresh_note = ""
    if key == "hot":
        # #188: 49 个热门标签条目里轮流展示 12 个；池子仍是维护在 data.json
        # 的标签，展示层按小时换一批并给出时间戳，用户不再只看到最前面那 12 个。
        visible, refreshed_at = hot_rotation_batch(
            pool, datetime.now(timezone.utc).timestamp(), window_seconds=HOT_ROTATE_SECONDS
        )
        refresh_note = f"<span class='section-rotated'>轮换更新于 {escape(refreshed_at)} · 池内 {len(pool)} 个</span>"
    else:
        visible = pool if expanded else pool[:SECTION_PREVIEW_COUNT]
    cards = "".join(_mini_card_html(it, link_failed, local_icons, name_overrides) for it in visible)
    pill_class = "section-pill hot-pill" if key == "hot" else f"section-pill section-pill--{icon}"
    st.markdown(
        f"<section class='tool-section' data-section='{key}'>"
        f"<div class='section-head'><span class='{pill_class}'>{escape(title)}</span>"
        f"<span class='section-count'>{len(visible)} 个</span>{refresh_note}</div>"
        f"<div class='mini-grid'>{cards}</div></section>",
        unsafe_allow_html=True,
    )
    if key != "hot" and len(pool) > SECTION_PREVIEW_COUNT:
        label = "收起" if expanded else "查看更多 »"
        with st.container(horizontal_alignment="right"):
            if st.button(label, key=f"section_btn_{key}"):
                st.session_state[f"section_expanded_{key}"] = not expanded
                st.rerun()


def _render_category_section(
    cat: str,
    pool: list[dict],
    subs: list[dict],
    active_sub: str,
    tab: str,
    selected: str,
    link_failed: dict,
    local_icons: dict,
    name_overrides: dict,
    open_key: str = "",
) -> None:
    """#145: 一个分类一个板块——图标 + 名称 + 子分类胶囊 + 查看更多，下面是紧凑网格。"""
    if not pool:
        return
    items = pool
    effective_sub = ""
    if active_sub:
        rule = next((s for s in subs if s.get("label") == active_sub), None)
        if rule:
            matched = _sub_items(pool, rule)
            if matched:
                items = matched
                effective_sub = active_sub
    key = f"cat:{cat}"
    expanded = open_key == key or bool(st.session_state.get(f"section_expanded_{key}", False))
    # #163: 把整个 pool 的卡片都渲染出来（带子分类标记 + 初始 hidden），
    # 前端据此就地筛选，不 rerun、不整页重建。服务端先按当前 active_sub /
    # 展开态算好初始显隐，没有 JS 时也正确；JS 接管后切子项只改 hidden。
    visible_ids = {id(it) for it in (items if expanded else items[:SECTION_PREVIEW_COUNT])}
    cards = "".join(
        _mini_card_html(
            it,
            link_failed,
            local_icons,
            name_overrides,
            sub_labels=_sub_labels_for(it, subs),
            idx=i,
            hidden=id(it) not in visible_ids,
        )
        for i, it in enumerate(pool)
    )
    chips = _section_chips_html(cat, subs, effective_sub, tab, selected, open_key if expanded else "")

    # #146 版式对齐参考站：第一行只有图标 + 分类名，第二行是「胶囊条 + 查看更多」。
    # 查看更多做成链接（带 #sec-<分类> 锚点），点完停在当前板块，不跳走。
    more = ""
    if len(items) > SECTION_PREVIEW_COUNT:
        params = {"tab": tab}
        if selected and selected != "全部":
            params["category"] = selected
        if effective_sub:
            params["subcat"] = cat
            params["sub"] = effective_sub
        if not expanded:
            params["open"] = key
        more = (
            f"<a class='section-more' href='?{urlencode(params)}#sec-{cat}'>"
            f"{'收起' if expanded else '查看更多 »'}</a>"
        )
    st.markdown(
        f"<section class='tool-section tool-section--cat' data-section='{key}' id='sec-{escape(cat)}' "
        f"data-cat='{escape(cat, quote=True)}' data-sub-current='{escape(effective_sub, quote=True)}' "
        f"data-expanded='{'1' if expanded else '0'}' data-preview='{SECTION_PREVIEW_COUNT}'>"
        f"<div class='section-head'>"
        f"<span class='side-icon section-icon' data-icon='{escape(CATEGORY_ICON_SLUGS.get(cat, 'sparkle'))}' aria-hidden='true'></span>"
        f"<span class='section-title'>{escape(cat)}</span>"
        f"<span class='section-count'>{len(items)} 个</span></div>"
        f"<div class='section-bar'>{chips}<span class='section-bar-spacer'></span>{more}</div>"
        f"<div class='mini-grid'>{cards}</div></section>",
        unsafe_allow_html=True,
    )


def render_tools(data: dict, tab: str, head: bool = True) -> None:
    items, categories = section_payload(data, tab)
    link_failed = load_link_status().get("failed", {})

    if head:
        if tab != "AI资源库":
            # #160: 次级栏目统一 L2 聚焦头；快捷分类由 category 深链驱动。
            _picked = str(st.session_state.get("category_by_tab", {}).get(tab, "全部") or "全部")
            render_spotlight(tab, len(items) or None, len(categories) or None,
                             category_list=[str(c) for c in categories], selected=_picked)

    if tab == "技术资源库":
        # #231: 九大分类后这里不再是「测试工具选型速查」，改成覆盖全部分类的中性速查提示。
        st.markdown("#### 技术资源速查")
        st.caption(
            "测试工具 / 开发资源 / 架构设计 / 运维部署 / 学习资源 / 嵌入式与硬件 / "
            "安全与网络安全 / 数据与 AI 工程 / 移动端与网络通信——"
            "九大分类按子方向筛选，左侧目录或顶部胶囊可快速切换。"
        )

    default_category = st.session_state["category_by_tab"].get(tab, "全部")
    if categories and default_category not in ["全部", *categories]:
        default_category = "全部"

    selected: str | None = None
    if categories:
        options = ["全部", *categories]
        category_key = f"category_{tab}"
        if category_key not in st.session_state or st.session_state[category_key] not in options:
            st.session_state[category_key] = default_category if default_category in options else "全部"
        # #138: 侧栏显示每个分类的条数，静态版也是按当前关键词过滤后的结果计数。
        # 用 session_state 里的搜索词预过滤——widget 随后才渲染，但值是同一份。
        counted = filter_items(items, str(st.session_state.get("search", "")), None)
        counts = {"全部": len(counted)}
        for cat in categories:
            counts[cat] = sum(1 for it in counted if it.get("category") == cat)
        selected = _category_selector(
            f"{tab} 子标签",
            options,
            category_key,
            sidebar=True,
            format_func=lambda value, c=counts: f"{value} ({c.get(value, 0)})",
        )
        if selected is None:
            selected = "全部"
        st.session_state["category_by_tab"][tab] = selected

        # #157: 子分类不再在侧栏末尾追加一组独立 radio（那样既不是「就地展开」
        # 也没有 caret）。改由 _UI_BRIDGE_JS 按 categorySubs 给每个主分类项
        # 注入右侧 caret + 可收起的子树，子项走 ?subcat=&sub= 复用板块筛选，
        # widget 顺序 / session_state / deep link 全部保持不变。

    search = st.text_input("搜索", key="search", placeholder="站内工具搜索")
    # #138: 静态版 hero 的搜索引擎/四色入口/收录量/promo/热门标签。放在搜索
    # widget 之后输出，widget 顺序和 deep link 都不变，只有视觉装饰是 HTML。
    # #152: 站内搜索 + 搜索引擎行 + 四色入口这一套属于首页 hero，其他栏目不带
    if tab == "AI资源库":
        st.markdown(_hero_after_search(data), unsafe_allow_html=True)
    filtered = filter_items(items, search, selected)
    # #138: 静态版把结果计数放在热门工具标签右侧（右对齐的 meta-row）；
    # 路径信息是 Streamlit 版独有的，缩小成次要提示，不抢视觉主线。
    st.caption(f"当前栏目：{tab} · 结果：{len(filtered)} / {len(items)}")

    # #205: 筛选态常驻提示——长列表里始终可见「我在看什么」。
    _active = []
    if search.strip():
        _active.append(f"关键词：{search.strip()}")
    if selected and selected != "全部":
        _active.append(f"分类：{selected}")
    if _active:
        st.caption("当前筛选 · " + " / ".join(_active) + " · 清空搜索框或切回「全部」可清除")

    if not filtered:
        st.warning("没有匹配项：可以试试更短的关键词、换个同义词，或把分类切回「全部」。")
        return

    # #151: 技术资源库 栏里既有工具也有学习资源，两者关注的维度不同，分开对比。
    # #222: 大分类改造后 category 是「测试工具/学习资源...」，原子分类下沉到
    # subcategory，对比池按 subcategory 判断归属。
    if tab == "技术资源库":
        _tool_cats = set(data.get("testCategories") or [])
        _site_cats = set(data.get("learningSitesCategories") or [])
        tool_items = [it for it in filtered if str(it.get("subcategory") or it.get("category") or "") in _tool_cats]
        site_items = [it for it in filtered if str(it.get("subcategory") or it.get("category") or "") in _site_cats]
        # #170: 两个面板改成一组选项切换，默认落在「测试工具对比」。
        _render_compare_hub(
            tab,
            [
                ("tool", "测试工具对比", tool_items),
                ("learning", "学习资源对比", site_items),
            ],
        )
    else:
        _render_compare_panel(tab=tab, filtered_items=filtered)

    local_icons = load_local_icon_paths()
    name_overrides = load_icon_name_overrides()

    # issue #141: curated boards at the top of the content area, mirroring the
    # reference site's 热门工具 / 最新收录 sections. Rendered as pure HTML so
    # the widget order (search + category) is untouched — deep links and the
    # existing tests rely on it.
    subs_cfg = data.get("categorySubs") or {}
    sub_cat, sub_label = _active_sub_from_query()
    # 侧栏子分类优先于 URL 里的 subcat/sub
    _side_sub_key = f"sub_{tab}_{selected}" if selected else ""
    if _side_sub_key and st.session_state.get(_side_sub_key):
        _picked = str(st.session_state.get(_side_sub_key))
        if _picked and _picked != "全部":
            sub_cat, sub_label = str(selected), _picked

    # #152: 热门工具那块只属于首页，其他栏目直接进列表。
    # #247: 热点 Skill 汇总已迁到「开源项目探索」（见 render_oss_explore_tab），
    # 首页热门看板只留热门工具。
    if tab == "AI资源库" and not search and selected in (None, "全部"):
        for key, title, icon in SECTION_DEFS:
            pool = _section_items(data, tab, key)
            _render_one_section(key, title, icon, pool, link_failed, local_icons, name_overrides)

    # #145/#160: 有分类的列表栏目统一按分类拆成多个板块（参考站版式），
    # 每个板块自带子分类胶囊和「查看更多」，与 AI资源库 基准的内容节奏一致。
    # 技术资源库/方案中心是独立面板（special），不走这条分支。
    if tab in SECTION_TABS:
        if search:
            groups = _category_groups(filtered, categories)
        elif selected in (None, "全部"):
            groups = _category_groups(filtered, categories)
        else:
            groups = [(selected, [it for it in filtered if str(it.get("category") or "未分类") == selected])]
        open_key = _active_open_from_query()
        for cat, group in groups:
            _render_category_section(
                cat,
                group,
                subs_cfg.get(cat, []),
                sub_label if sub_cat == cat else "",
                tab,
                selected or "全部",
                link_failed,
                local_icons,
                name_overrides,
                open_key,
            )
        return

    cards_html = "".join(_tool_card_html(it, link_failed, local_icons, name_overrides) for it in filtered)

    # 分类结果同样是分批展示：先 20 个，点「查看更多」就地展开该分组。
    result_key = f"result_{tab}_{selected}"
    result_expanded = bool(st.session_state.get(f"section_expanded_{result_key}", False))
    if len(filtered) > SECTION_PREVIEW_COUNT:
        result_visible = filtered if result_expanded else filtered[:SECTION_PREVIEW_COUNT]
        cards_html = "".join(_tool_card_html(it, link_failed, local_icons, name_overrides) for it in result_visible)

    # #137: 固定 3 列改成 CSS 网格，列数交给 CSS 的 auto-fill 决定——
    # st.columns() 的列数写死在 Python 里，窄屏只能靠压缩卡片宽度硬扛。
    st.markdown(f"<div class='card-grid'>{cards_html}</div>", unsafe_allow_html=True)

    if len(filtered) > SECTION_PREVIEW_COUNT:
        label = "收起" if result_expanded else "查看更多 »"
        with st.container(horizontal_alignment="right"):
            if st.button(label, key=f"section_btn_{result_key}"):
                st.session_state[f"section_expanded_{result_key}"] = not result_expanded
                st.rerun()


def _reconcile_news_options(options: list[str], prev_seen: list[str] | None, current: list[str] | None):
    """Track option-universe changes for a filter multiselect (issue #11).

    New options are auto-selected so that sources discovered by a later
    auto-refresh are not silently filtered out; vanished options are dropped;
    explicit user deselections are never resurrected. ``current=None`` means
    the widget has not been instantiated yet and ``default=`` will apply.
    """
    options = [str(x) for x in options]
    if prev_seen is None:
        return options, None
    kept_seen = [x for x in prev_seen if x in options]
    added = [x for x in options if x not in prev_seen]
    new_seen = kept_seen + added
    if current is None:
        return new_seen, None
    new_current = [x for x in current if x in options] + [x for x in added if x not in current]
    return new_seen, new_current


def _reconcile_news_multiselect(seen_key: str, widget_key: str, options: list[str]) -> None:
    prev_seen = st.session_state.get(seen_key)
    current = st.session_state.get(widget_key)
    new_seen, new_current = _reconcile_news_options(
        list(options), prev_seen, list(current) if current is not None else None
    )
    st.session_state[seen_key] = new_seen
    if new_current is not None:
        st.session_state[widget_key] = new_current


def _filter_news_events(
    events: list[dict],
    *,
    keyword: str,
    keep_seconds: int | None,
    selected_sources: list[str] | None,
    selected_regions: list[str] | None,
    now_ts: float,
) -> list[dict]:
    """Filter news events by time window, source/region selection and keyword.

    - Empty source/region selections mean "no filtering" instead of "filter
      everything out" (issue #11).
    - Entries whose publish time could not be parsed (timestamp == 0) are
      excluded from concrete time windows because their age is unverifiable;
      they remain visible under "全部" (issue #12).
    """
    key = (keyword or "").strip().lower()
    sources_sel = [str(x) for x in (selected_sources or [])]
    regions_sel = [str(x) for x in (selected_regions or [])]
    out: list[dict] = []
    for ev in events:
        ts = float(ev.get("timestamp", 0) or 0)
        if keep_seconds and (not ts or now_ts - ts > keep_seconds):
            continue
        if sources_sel and not any(str(x) in sources_sel for x in ev.get("sources", [])):
            continue
        if regions_sel and not any(str(x) in regions_sel for x in ev.get("regions", [])):
            continue
        if key:
            blob = " ".join(
                [
                    str(ev.get("title", "")),
                    str(ev.get("summary", "")),
                    str(ev.get("source", "")),
                    " ".join(str(x) for x in ev.get("sources", [])),
                    " ".join(str(x) for x in ev.get("regions", [])),
                ]
            ).lower()
            if key not in blob:
                continue
        out.append(ev)
    return out


_WEEKDAY_CN = ("周一", "周二", "周三", "周四", "周五", "周六", "周日")
_CHINA_TZ = timezone(timedelta(hours=8))


def _news_day_label(ev: dict) -> tuple[str, float]:
    """Return (日标签如 '12月11·周五', 事件时间戳). 参考 ai-bot.cn 每日快讯的日期分组."""
    ts = 0.0
    try:
        ts = float(ev.get("timestamp", 0) or 0)
    except (ValueError, TypeError):
        ts = 0.0
    dt = None
    if ts > 0:
        try:
            dt = datetime.fromtimestamp(ts, tz=_CHINA_TZ)
        except (ValueError, OSError, OverflowError):
            dt = None
    if dt is None:
        # 回退：从 published_at 'YYYY-MM-DD HH:MM' 解析
        raw = str(ev.get("published_at", "") or "")
        match = re.match(r"(\d{4})-(\d{2})-(\d{2})", raw)
        if match:
            try:
                dt = datetime(int(match.group(1)), int(match.group(2)), int(match.group(3)), tzinfo=_CHINA_TZ)
            except ValueError:
                dt = None
    if dt is None:
        return ("更早", ts)
    return (f"{dt.month}月{dt.day}·{_WEEKDAY_CN[dt.weekday()]}", ts)


def _group_news_by_day(events: list[dict]) -> list[tuple[str, list[dict]]]:
    """按中国时区日期分组，最新日期在前；组内维持调用方给的顺序(已是时间倒序)."""
    buckets: dict[str, list[dict]] = {}
    for ev in events:
        label, _ = _news_day_label(ev)
        buckets.setdefault(label, []).append(ev)
    return list(buckets.items())


def _daily_hero_html(total: int, source_count: int) -> str:
    """参考 ai-bot.cn/daily-ai-news 的头部：标题 + meta + 蓝色 NEWS 横幅 + 简介."""
    updated = datetime.now(_CHINA_TZ).strftime("%m月%d日 %H:%M")
    return (
        "<section class='daily-hero'>"
        "<div class='daily-hero-head'>"
        "<div class='daily-hero-title'>每日AI快讯热闻</div>"
        "<div class='daily-hero-meta'>"
        "<span class='daily-hero-cat'>AI快讯</span>"
        f"<span class='daily-hero-dot'>·</span><span>{escape(updated)}更新</span>"
        "<span class='daily-hero-dot'>·</span><span>AI小集</span>"
        "<span class='daily-hero-stats'>多源聚合 · 每日更新</span>"
        "</div>"
        "</div>"
        "<div class='daily-banner' role='group' aria-label='每日AI快讯'>"
        "<span class='daily-banner-paper' aria-hidden='true'>NEWS</span>"
        "<span class='daily-banner-copy'><b>每日AI快讯</b><small>AI行业资讯 · 热点 · 融资 · 产品动态</small></span>"
        # 224: 刷新按钮嵌进横幅右下角——玻璃拟态胶囊，和横幅同层；点击由
        # 桥接脚本转发到下方保留的原生 st.button（nonce+1 → fragment 刷新）。
        "<button type='button' class='daily-refresh' data-daily-refresh "
        "aria-label='立即刷新快报' title='重新抓取最新快报'>"
        "<span class='daily-refresh-spin' aria-hidden='true'>⟳</span>"
        "<span class='daily-refresh-label'>立即刷新快报</span>"
        "</button>"
        "</div>"
        "<p class='daily-intro'>实时聚合 AI 行业的最新资讯、热点、融资与产品动态，按日期归档，助你一页看全人工智能领域的最新趋势与重大事件。</p>"
        "</section>"
    )


def _news_page_state(total: int, page_size: int, state_key: str) -> tuple[int, int]:
    """Read the current page from session state (no widgets, no side effects).

    #215: the pager control is rendered *below* each board's list, but the list
    itself must be sliced with the current page before that control exists.
    Splitting state-read from render lets us slice first and draw the pager
    afterwards. Page state still survives the 30-minute fragment auto-refresh.
    """
    total_pages = max(1, (max(0, int(total)) + max(1, int(page_size)) - 1) // max(1, int(page_size)))
    current = int(st.session_state.get(state_key, 1) or 1)
    current = min(max(1, current), total_pages)
    st.session_state[state_key] = current
    return current, total_pages


def _render_news_pager(
    total: int, page_size: int, *, state_key: str, key_prefix: str
) -> None:
    """Screenshot-style pager: 共N条 ‹ 1 2 3 … 末页 › 跳至 [X] 页 [确定].

    #215: rendered below the board list. Every control uses ``on_click`` to
    write ``state_key`` *before* the next fragment run, so clicking page N
    slices the list with N in the same interaction (no double-click).
    """
    total_pages = max(1, (max(0, int(total)) + max(1, int(page_size)) - 1) // max(1, int(page_size)))
    current = int(st.session_state.get(state_key, 1) or 1)
    current = min(max(1, current), total_pages)
    window = news_page_window(current, total_pages)
    jump_key = f"{key_prefix}_jump"
    if jump_key not in st.session_state:
        st.session_state[jump_key] = current
    elif int(st.session_state.get(jump_key, 1) or 1) > total_pages:
        st.session_state[jump_key] = total_pages

    def _set_page(value: int) -> None:
        st.session_state[state_key] = min(max(1, int(value)), total_pages)

    def _step(delta: int) -> None:
        base = int(st.session_state.get(state_key, current) or current)
        st.session_state[state_key] = min(max(1, base + delta), total_pages)

    def _go() -> None:
        # number_input 的值要先于回调写入完成；用 key 直接读，避免闭包拿到旧值。
        st.session_state[state_key] = min(max(1, int(st.session_state.get(jump_key, 1) or 1)), total_pages)

    # #290: 全部控件压到一行（参考经典分页：共N条 ‹ 1 2 3 … 末 › 跳至 [X] 页 确定）。
    # 跳页输入框用很窄的列宽 + CSS 去掉步进/内边距，避免它独占半行。
    cols = st.columns(
        [1.05, 0.34]
        + [0.36] * len(window)
        + [0.34, 0.42, 0.30, 0.12, 0.55]
    )
    cols[0].markdown(
        f"<div class='pager-total'>共 <b>{int(total)}</b> 条</div>", unsafe_allow_html=True
    )
    cols[1].button(
        "‹", key=f"{key_prefix}_prev", disabled=current <= 1, help="上一页", on_click=_step, args=(-1,)
    )
    for idx, token in enumerate(window, start=2):
        if token == "…":
            cols[idx].markdown("<span class='pager-gap'>…</span>", unsafe_allow_html=True)
        else:
            cols[idx].button(
                str(token),
                key=f"{key_prefix}_p{token}",
                type="primary" if int(token) == current else "secondary",
                on_click=_set_page, args=(int(token),),
            )
    next_idx = 2 + len(window)
    cols[next_idx].button(
        "›", key=f"{key_prefix}_next", disabled=current >= total_pages, help="下一页", on_click=_step, args=(1,)
    )
    cols[next_idx + 1].markdown("<span class='pager-jump-label'>跳至</span>", unsafe_allow_html=True)
    cols[next_idx + 2].number_input(
        "页码", min_value=1, max_value=total_pages,
        label_visibility="collapsed", key=jump_key,
    )
    cols[next_idx + 3].markdown("<span class='pager-jump-label'>页</span>", unsafe_allow_html=True)
    cols[next_idx + 4].button("确定", key=f"{key_prefix}_go", on_click=_go)


@_fragment_run_every(NEWS_AUTO_REFRESH_INTERVAL_SECONDS)
def _render_news_body(data: dict | None) -> None:
    """Render the news tab content. Runs inside a 30-min server-side fragment:
    the timed pull no longer reloads the page, so filters survive."""
    _bump_news_nonce_if_new_window()

    nonce = int(st.session_state.get("news_nonce", 0))
    nonce_applied = int(st.session_state.get("news_nonce_applied", 0))
    refresh_nonce = nonce if nonce > nonce_applied else 0
    query_nonce = nonce if nonce > 0 else 0

    # #220: 刷新按钮从搜索框右侧挪到筛选标签行——搜索框独占整行，按钮退成
    # 标签行右端的小号次操作，不再是一块贴在输入框旁边的大蓝按钮。
    # 按钮仍在主图里，点击只重跑本 fragment，30 分钟自动刷新与筛选状态都不受影响。
    filter_head_col, refresh_col = st.columns([6, 1], vertical_alignment="center")
    filter_head_col.markdown(
        "<div class='news-filter-head'>关键词筛选</div>", unsafe_allow_html=True
    )
    if refresh_col.button("立即刷新快报", key="news_refresh"):
        st.session_state["news_nonce"] = int(st.session_state.get("news_nonce", 0)) + 1
    keyword = st.text_input(
        "关键词筛选", key="news_keyword", label_visibility="collapsed",
        placeholder="例如：OpenAI / Agent / 模型 / 论文",
    )
    include_community = True
    active_feeds = _active_news_feeds(include_community=include_community)
    if refresh_nonce:
        with st.spinner("正在刷新前线快报..."):
            events, errors = fetch_ai_news(
                max_per_feed=NEWS_PER_FEED, include_community=include_community, nonce=query_nonce
            )
        st.session_state["news_nonce_applied"] = nonce
    else:
        events, errors = fetch_ai_news(
            max_per_feed=NEWS_PER_FEED, include_community=include_community, nonce=query_nonce
        )
    used_stale_snapshot = STALE_NEWS_SNAPSHOT_MARK in errors
    errors = [x for x in errors if x != STALE_NEWS_SNAPSHOT_MARK]

    # 参考 ai-bot.cn 每日快讯：顶部标题 + meta + 蓝色 NEWS 横幅 + 简介。
    hero_sources = len({str(src) for ev in events for src in ev.get("sources", []) if str(src).strip()})
    st.markdown(_daily_hero_html(len(events), hero_sources), unsafe_allow_html=True)

    source_options = sorted({str(src) for ev in events for src in ev.get("sources", []) if str(src).strip()})
    _reconcile_news_multiselect("news_seen_sources", "news_sources_filter", source_options)
    selected_sources = st.multiselect(
        "来源筛选",
        source_options,
        default=source_options,
        key="news_sources_filter",
        placeholder="默认全选",
        help="留空表示不按来源筛选；自动刷新拉到的新来源会自动加入选中集。",
    )
    region_options = sorted({str(r) for ev in events for r in ev.get("regions", []) if str(r).strip()})
    _reconcile_news_multiselect("news_seen_regions", "news_regions_filter", region_options)
    selected_regions = st.multiselect(
        "区域筛选",
        region_options,
        default=region_options,
        key="news_regions_filter",
        placeholder="默认全选",
        help="留空表示不按区域筛选。",
    )
    time_window = st.selectbox("时间范围", ["全部", "24小时", "3天", "7天", "30天"], key="news_time_window")

    now_ts = datetime.now(timezone.utc).timestamp()
    window_map = {"24小时": 24 * 3600, "3天": 3 * 24 * 3600, "7天": 7 * 24 * 3600, "30天": 30 * 24 * 3600}
    keep_seconds = window_map.get(time_window)

    filtered = _filter_news_events(
        events,
        keyword=keyword,
        keep_seconds=keep_seconds,
        selected_sources=selected_sources,
        selected_regions=selected_regions,
        now_ts=now_ts,
    )

    # #213: 图片验活推迟到各板块分页之后，只验当前页的十几条，不再一次
    # 探测近千张图（_image_alive 有 24h 缓存，但首次冷启动仍会拖慢首屏）。
    if not filtered:
        st.warning("当前没有可展示的快报，请放宽筛选条件或点击“刷新快报”。")
        st.caption("提示：来源/区域筛选留空表示不筛选；选择具体「时间范围」时会排除发布时间无法解析的条目。")
        return

    filtered = sorted(filtered, key=lambda x: (float(x.get("heat_score", 0)), float(x.get("timestamp", 0))), reverse=True)
    # #213: 三个板块都保留全量事件，分页承担展示；不再用 12/10 条硬截断。
    timeline_events = sorted(filtered, key=lambda x: float(x.get("timestamp", 0)), reverse=True)
    hot_all = sorted(
        timeline_events,
        key=lambda x: (float(x.get("heat_score", 0)), float(x.get("timestamp", 0))),
        reverse=True,
    )
    agent_all = _collect_claude_codex_feature_events(filtered, limit=len(filtered))
    tail_events = timeline_events

    breaking_events = [x for x in timeline_events if bool(x.get("is_breaking")) and now_ts - float(x.get("timestamp", 0)) <= 2 * 3600]
    if not breaking_events:
        sa_recent = [x for x in timeline_events if _tier_rank(str(x.get("tier", "B"))) >= _tier_rank("A")]
        breaking_events = (sa_recent or timeline_events)[: min(8, len(sa_recent or timeline_events))]
    breaking_events = breaking_events[:8]

    source_count = len({src for ev in filtered for src in ev.get("sources", [])})
    st.caption(
        "全量模式 · 多源聚合，持续更新；含 Claude/Codex 专栏，按日期归档。"
    )
    if used_stale_snapshot:
        st.caption("已快速加载本地快照，可点击“刷新快报”立即抓取最新资讯。")
    if errors:
        with st.expander(f"抓取提示：{len(errors)} 个来源本轮拉取失败，已自动回退可用数据（点击查看明细）"):
            for line in errors:
                st.caption(str(line))

    if breaking_events:
        ticker_seed = breaking_events * 2 if len(breaking_events) > 1 else breaking_events
        ticker_html = "".join(
            (
                f"<a class='breaking-item' href='{_safe_href(str(ev.get('link', '')))}' target='_blank' rel='noopener noreferrer'>"
                + (
                    "<span class='breaking-hot'>沸点</span>"
                    if int(ev.get("heat_score", 0)) >= 1000
                    else "<span class='breaking-new'>NEW</span>"
                )
                + f"{escape(str(ev.get('title', '无标题')))}"
                f" · {escape(str(ev.get('source', '未知来源')))}"
                "</a>"
            )
            for ev in ticker_seed
        )
        st.markdown(
            (
                "<section class='breaking-wrap'>"
                "<div class='breaking-label'>实时头条</div>"
                "<div class='breaking-ticker'>"
                f"<div class='breaking-track'>{ticker_html}</div>"
                "</div>"
                "</section>"
            ),
            unsafe_allow_html=True,
        )

    upcoming_events = _build_upcoming_events(data)
    if upcoming_events:
        def _countdown_card(ev: dict) -> str:
            soon_cls = " soon" if ev.get("is_soon") else ""
            body = (
                f"<article class='countdown-card{soon_cls}'>"
                "<div class='countdown-top'>"
                f"<span class='countdown-tag'>{escape(str(ev.get('tag', '发布预告')))}</span>"
                f"<span class='countdown-left'>还剩 {escape(str(ev.get('remaining_text', '已开始')))}</span>"
                "</div>"
                f"<div class='countdown-title'>{escape(str(ev.get('title', '预告事件')))}</div>"
                f"<div class='countdown-meta'>目标时间：{escape(str(ev.get('target_text', '时间未知')))}</div>"
                f"<div class='countdown-bar'><span style='width:{int(ev.get('progress_pct', 0))}%;'></span></div>"
                f"<div class='countdown-foot'>约 {int(ev.get('remaining_minutes', 0))} 分钟</div>"
                "</article>"
            )
            url = str(ev.get("url", "")).strip()
            url_href = _safe_href(url)
            if url_href == "#":
                return body
            return (
                f"<a class='countdown-link' href='{url_href}' target='_blank' rel='noopener noreferrer'>"
                f"{body}"
                "</a>"
            )

        countdown_rows = "".join(_countdown_card(ev) for ev in upcoming_events)
        st.markdown(
            (
                "<section class='countdown-wrap'>"
                "<div class='countdown-head'>发布会/预告倒计时</div>"
                f"<div class='countdown-grid'>{countdown_rows}</div>"
                "</section>"
            ),
            unsafe_allow_html=True,
        )

    def _agent_card(ev: dict) -> str:
        topic = str(ev.get("agent_topic", "Claude/Codex"))
        topic_cls = " dual" if topic == "Claude + Codex" else (" codex" if topic == "Codex" else "")
        related = int(ev.get("related_count", 0))
        related_html = f"<div class='timeline-related'>其他{related}家媒体也报道了</div>" if related > 0 else ""
        link = _safe_href(str(ev.get("link", "")))
        return (
            f"<a class='card-link hot-card-link' href='{link}' target='_blank' rel='noopener noreferrer'>"
            f"<article class='hot-card agent-hot-card'>"
            f"<div class='hot-top'>"
            f"<div class='hot-left'>"
            f"<span class='agent-topic-tag{topic_cls}'>{escape(topic)} 功能</span>"
            f"<span class='hot-tier'>{escape(str(ev.get('tier', 'B')))}级来源</span>"
            f"</div>"
            f"<span class='news-time'>{escape(str(ev.get('relative_time', '时间未知')))}</span>"
            f"</div>"
            f"<div class='hot-title'>{escape(str(ev.get('title', '无标题')))}</div>"
            f"<div class='news-summary'>{escape(str(ev.get('summary', '核心看点：点击查看详情。')))}</div>"
            f"<div class='news-source-line'>参考来源：{escape(str(ev.get('source_line', '未知来源')))}</div>"
            f"{related_html}"
            f"<div class='hot-meta-line'>"
            f"<span class='news-time'>{escape(str(ev.get('published_at', '时间未知')))}</span>"
            f"<span class='news-time'>热度 {int(ev.get('heat_score', 0))}</span>"
            f"</div>"
            f"</article>"
            f"</a>"
        )

    agent_page, agent_total_pages = _news_page_state(
        len(agent_all), NEWS_AGENT_PAGE_SIZE, "news_agent_page"
    )
    agent_page_events = agent_all[(agent_page - 1) * NEWS_AGENT_PAGE_SIZE: agent_page * NEWS_AGENT_PAGE_SIZE]
    if agent_page_events:
        agent_rows = "".join(_agent_card(ev) for ev in agent_page_events)
    else:
        agent_rows = (
            "<article class='hot-card agent-hot-card'>"
            "<div class='hot-title'>当前筛选下暂无 Claude/Codex 功能资讯</div>"
            "<div class='news-summary'>可以放宽关键词/时间范围，或点击“刷新快报”获取新一轮聚合结果。</div>"
            "</article>"
        )
    st.markdown(
        (
            "<section class='news-shell'>"
            "<div class='news-head'>"
            "<div class='news-title-main'>Claude / Codex 最新功能资讯</div>"
            "<div class='news-meta'>聚焦版本发布、功能更新、能力升级（按时间优先）</div>"
            "</div>"
            f"<div class='hot-grid'>{agent_rows}</div>"
            "</section>"
        ),
        unsafe_allow_html=True,
    )
    # #215: 分页控件放在列表下方（符合阅读习惯：看完内容再翻页）。
    if agent_total_pages > 1:
        _render_news_pager(
            len(agent_all), NEWS_AGENT_PAGE_SIZE,
            state_key="news_agent_page", key_prefix="news_agent",
        )

    def _hot_card(idx: int, ev: dict) -> str:
        rank_cls = f" rank-{idx}" if idx <= 3 else ""
        just_tag = "<span class='hot-tag just'>刚</span>" if ev.get("is_just") else ""
        cross_tag = "<span class='hot-tag'>跨源讨论</span>" if int(ev.get("source_mentions", 1)) > 1 else ""
        related = int(ev.get("related_count", 0))
        related_html = f"<div class='timeline-related'>其他{related}家媒体也报道了</div>" if related > 0 else ""
        link = _safe_href(str(ev.get("link", "")))
        return (
            f"<a class='card-link hot-card-link' href='{link}' target='_blank' rel='noopener noreferrer'>"
            f"<article class='hot-card'>"
            f"<div class='hot-top'>"
            f"<div class='hot-left'>"
            f"<span class='rank-badge{rank_cls}'>{idx}</span>"
            f"<span class='hot-tier'>{escape(str(ev.get('tier', 'B')))}级来源</span>"
            f"</div>"
            f"<span class='hot-score'>{escape(str(ev.get('hot_emoji', '')))} 热度 {int(ev.get('heat_score', 0))}</span>"
            f"</div>"
            f"<div class='hot-body'><div class='hot-main'>"
            f"<div class='hot-title'>{escape(str(ev.get('title', '无标题')))}</div>"
            f"<div class='news-summary'>{escape(str(ev.get('summary', '核心看点：点击查看详情。')))}</div>"
            f"</div>{_news_thumb_html(str(ev.get('image', '') or ''))}</div>"
            f"<div class='hot-tags'>"
            f"<span class='hot-tag'>{escape(str(ev.get('emotion_tag', '💡 观察')))}</span>"
            f"{just_tag}{cross_tag}"
            f"</div>"
            f"<div class='news-source-line'>参考来源：{escape(str(ev.get('source_line', '未知来源')))}</div>"
            f"{related_html}"
            f"<div class='hot-meta-line'>"
            f"<span class='news-time'>{escape(str(ev.get('relative_time', '时间未知')))}</span>"
            f"<span class='news-time'>{escape(str(ev.get('published_at', '时间未知')))}</span>"
            f"</div>"
            f"</article>"
            f"</a>"
        )

    hot_page, hot_total_pages = _news_page_state(
        len(hot_all), NEWS_HOT_PAGE_SIZE, "news_hot_page"
    )
    hot_page_events = hot_all[(hot_page - 1) * NEWS_HOT_PAGE_SIZE: hot_page * NEWS_HOT_PAGE_SIZE]
    hot_page_events = _attach_verified_images(hot_page_events)
    hot_rows = "".join(
        _hot_card((hot_page - 1) * NEWS_HOT_PAGE_SIZE + idx, ev)
        for idx, ev in enumerate(hot_page_events, start=1)
    )
    st.markdown(
        (
            "<section class='news-shell'>"
            "<div class='news-head'>"
            "<div class='news-title-main'>AI 热度趋势榜</div>"
            "<div class='news-meta'>按来源权重 + 多源提及 + 时间衰减计算</div>"
            "</div>"
            f"<div class='hot-grid'>{hot_rows}</div>"
            "</section>"
        ),
        unsafe_allow_html=True,
    )
    # #215: 分页控件放在列表下方。
    if hot_total_pages > 1:
        _render_news_pager(
            len(hot_all), NEWS_HOT_PAGE_SIZE,
            state_key="news_hot_page", key_prefix="news_hot",
        )

    def _digest_entry(ev: dict) -> str:
        """参考 ai-bot.cn：18px 标题 + 摘要 + 来源，左侧时间轴圆点。"""
        link = _safe_href(str(ev.get("link", "")))
        summary = str(ev.get("summary", "") or "")
        summary = summary.replace("核心看点：", "", 1).strip()
        if not summary:
            summary = "点击标题查看完整内容。"
        source = str(ev.get("source", "未知来源") or "未知来源")
        rel = str(ev.get("relative_time", "") or "")
        title = escape(str(ev.get("title", "无标题")))
        time_html = f"<span class='digest-time'>{escape(rel)}</span>" if rel else ""
        thumb = _news_thumb_html(str(ev.get("image", "") or ""), "news-thumb digest-thumb")
        return (
            f"<article class='digest-item'>"
            f"{thumb}"
            f"<div class='digest-body'>"
            f"<h3 class='digest-title'><a href='{link}' target='_blank' rel='noopener noreferrer'>{title}</a></h3>"
            f"<p class='digest-summary'>{escape(summary)}</p>"
            f"<div class='digest-foot'>"
            f"<span class='digest-cat'>{escape(_news_category(ev))}</span>"
            f"<span class='digest-source'>来源：{escape(source)}</span>"
            f"{time_html}</div>"
            f"</div></article>"
        )

    # #199: 栏目用 st.pills 就地切换——fragment 内 rerun，页面不跳回顶部；
    # 条数为 0 的栏目直接不出现（比如某天没有开源工具类条目）。
    cat_counts: dict[str, int] = {}
    for _ev in tail_events:
        _c = _news_category(_ev)
        cat_counts[_c] = cat_counts.get(_c, 0) + 1
    visible_cats = [c for c in NEWS_CATEGORIES if c == "全部" or cat_counts.get(c, 0) > 0]
    st.markdown(
        "<div class='daily-digest-head'>每日快讯 <span>按日期归档 · 实时更新</span></div>",
        unsafe_allow_html=True,
    )
    picked_cat = st.pills(
        "快讯分类",
        visible_cats,
        key="news_digest_cat",
        label_visibility="collapsed",
    )
    active_cat = picked_cat or "全部"
    if st.session_state.get("news_digest_cat_applied", "全部") != active_cat:
        st.session_state["news_digest_page"] = 1
        st.session_state["news_digest_cat_applied"] = active_cat
    if active_cat != "全部":
        tail_events = [ev for ev in tail_events if _news_category(ev) == active_cat]

    # #215: 渲染前先读页码切片；分页控件移到列表下方（日期分组/图片只做当前页）。
    page, total_pages = _news_page_state(
        len(tail_events), NEWS_DIGEST_PAGE_SIZE, "news_digest_page"
    )
    start = (page - 1) * NEWS_DIGEST_PAGE_SIZE
    page_events = _attach_verified_images(tail_events[start : start + NEWS_DIGEST_PAGE_SIZE])
    day_groups = _group_news_by_day(page_events)
    digest_html = []
    for day_label, day_events in day_groups:
        entries = "".join(_digest_entry(ev) for ev in day_events)
        digest_html.append(
            f"<section class='digest-day'>"
            f"<h2 class='digest-day-label'><span class='digest-day-mark' aria-hidden='true'></span>{escape(day_label)}</h2>"
            f"<div class='digest-list'>{entries}</div>"
            "</section>"
        )
    st.markdown(
        "<section class='daily-digest'>" + "".join(digest_html) + "</section>",
        unsafe_allow_html=True,
    )
    # #215: 分页控件放在每日快讯列表底部。
    if total_pages > 1:
        _render_news_pager(
            len(tail_events), NEWS_DIGEST_PAGE_SIZE,
            state_key="news_digest_page", key_prefix="news_digest",
        )


# #214: 侧栏「快报设置」整块移除；刷新按钮已移到主内容区顶部（关键词筛选右侧）。
# 数量固定为推荐档，事件多时由三个板块各自分页承载。
def render_ai_news_tab(data: dict | None = None) -> None:
    _render_news_body(data)


@st.cache_data(ttl=3600, show_spinner=False)
def load_link_status() -> dict:
    """Read the weekly link-health snapshot. Missing file simply disables badges."""
    try:
        raw = json.loads(LINK_STATUS_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {"checkedAt": "", "failed": {}}
    failed = raw.get("failed", {})
    if not isinstance(failed, dict):
        failed = {}
    return {"checkedAt": str(raw.get("checkedAt", "")), "failed": failed}


def _link_is_bad(url: str, failed: dict | None = None) -> bool:
    target = str(url or "").strip()
    if not target:
        return False
    failed = failed if failed is not None else load_link_status().get("failed", {})
    return target in failed


def _all_sections(data: dict) -> list[tuple[str, list[dict]]]:
    out: list[tuple[str, list[dict]]] = []
    for tab in (data.get("tabs") or []):
        items, _ = section_payload(data, tab)
        if items:
            out.append((tab, items))
    return out


def _find_item_by_name(data: dict, name: str) -> tuple[str, dict] | None:
    wanted = str(name or "").strip()
    if not wanted:
        return None
    for section, items in _all_sections(data):
        for item in items:
            if str(item.get("name", "")).strip() == wanted:
                return section, item
    return None


def _workspace_ref(kind: str, section: str, name: str, url: str = "", tags: list[str] | None = None) -> dict:
    return {
        "key": f"{kind}:{section}:{name}",
        "kind": kind,
        "section": section,
        "name": name,
        "url": url,
        "tags": list(tags or []),
    }


def _workspace_add(ref: dict) -> bool:
    """Add a workspace entry; idempotent by key (#100). Returns False if the
    entry already existed so callers can show a「已收藏」hint."""
    state = st.session_state.setdefault("workspace_v1", {"favorites": [], "tags": []})
    favorites = state.setdefault("favorites", [])
    if any(x.get("key") == ref.get("key") for x in favorites):
        return False
    favorites.append(ref)
    return True


def _workspace_remove(key: str) -> None:
    state = st.session_state.setdefault("workspace_v1", {"favorites": [], "tags": []})
    state["favorites"] = [x for x in state.get("favorites", []) if x.get("key") != key]


def _oss_fav_callback(fav_key: str, name: str, gh: str, tags: list[str], remove: bool) -> None:
    """#OSS-FAV: 星标点击回调。动作（add / remove）在按钮渲染时随 args 固定，
    即使桥接脚本因 rerun 时序重复转发同一次点击，也只是重复执行同一个幂等动作，
    不会把「收藏」翻转成「取消收藏」——旧实现按当前 faved 取反，重复触发就会
    出现「收藏了但工作台是 0 项 / 切页后又变未收藏」。两个动作都给 toast 反馈。
    """
    if remove:
        _workspace_remove(fav_key)
        # st.toast 的 icon 只接受 emoji；"☆" 会抛 StreamlitAPIException 中断整页渲染。
        st.toast("已取消收藏", icon="↩️")
    else:
        _workspace_add(_workspace_ref("开源项目", OSS_TAB, name, gh, tags=tags))
        st.toast("已收藏至「我的工作台」", icon="⭐")


DECISION_AXES = {
    "price": "价格",
    "openSource": "开源",
    "api": "API",
    "chinese": "中文支持",
    "scenario": "场景匹配",
    "maintenance": "维护活跃度",
}
DECISION_DEFAULT_WEIGHTS = {
    "price": 3,
    "openSource": 3,
    "api": 3,
    "chinese": 3,
    "scenario": 4,
    "maintenance": 2,
}




def decision_metrics(item: dict, task: str = "") -> dict[str, float | None]:
    """Derive 0-5 scores from existing compare/tag data; never claim absent facts."""
    price = _compare_price(item)
    price_blob = price.lower()
    if not price_blob or any(x in price_blob for x in ("未知", "未核实", "不适用", "unknown")):
        price_score = None
    elif any(x in price_blob for x in ("免费", "开源", "试用", "free", "trial")):
        price_score = 5.0
    elif any(x in price_blob for x in ("付费", "订阅", "商业", "paid")):
        price_score = 3.0
    else:
        price_score = None

    open_source = _metric_from_flag(
        _compare_flag(
            item,
            keys=("openSource", "isOpenSource"),
            positive=("开源", "open source", "opensource", "github", "apache", "mit"),
            negative=("闭源", "closed source", "proprietary", "商业版"),
            compare_key="openSource",
        )
    )
    api = _metric_from_flag(
        _compare_flag(
            item,
            keys=("apiSupport", "hasApi"),
            positive=("api", "sdk", "开发者", "developer", "接口", "rest"),
            negative=("无api", "no api"),
            compare_key="api",
        )
    )
    chinese = _metric_from_flag(
        _compare_flag(
            item,
            keys=("chineseSupport", "zhSupport"),
            positive=("中文", "国产", "国内", "china", "zh"),
            negative=("english only", "仅英文", "英文", "english"),
            compare_key="chinese",
        )
    )

    blob = text_blob(item).lower()
    if any(x in blob for x in ("停止维护", "已停服", "unmaintained", "deprecated", "不再维护")):
        maintenance = 0.0
    elif any(x in blob for x in ("活跃", "持续更新", "定期更新", "actively maintained")):
        maintenance = 5.0
    else:
        maintenance = 3.0

    task_key = str(task or "").strip().lower()
    scenario = 2.0
    if task_key:
        compare = item.get("compare", {}) or {}
        scenarios = " ".join(str(x) for x in (compare.get("scenarios") or [])).lower()
        if task_key in blob or task_key in scenarios:
            scenario = 5.0

    return {
        "price": price_score,
        "openSource": open_source,
        "api": api,
        "chinese": chinese,
        "scenario": scenario,
        "maintenance": maintenance,
    }


def decision_score(item: dict, task: str, weights: dict[str, int]) -> tuple[int, dict[str, float | None]]:
    """Score only over known axes; unknown dims are excluded from both the
    numerator and the weight denominator (issue #98)."""
    metrics = decision_metrics(item, task)
    known = [k for k in DECISION_AXES if metrics.get(k) is not None]
    total_weight = sum(max(0, int(weights.get(k, 0))) for k in known)
    if total_weight <= 0:
        return 0, metrics
    weighted = sum(
        float(metrics[k]) * max(0, int(weights.get(k, 0))) for k in known
    )
    return int(round(weighted / (total_weight * 5) * 100)), metrics


def decision_unknown_dims(item: dict) -> list[str]:
    """Human-readable labels of compare dims that carry no verified value."""
    labels = {"price": "价格", "openSource": "开源", "api": "API", "chinese": "中文支持"}
    metrics = decision_metrics(item, "")
    return [label for key, label in labels.items() if metrics.get(key) is None]


def supports_private_deploy(item: dict) -> bool:
    blob = text_blob(item).lower()
    return any(x in blob for x in ("私有部署", "本地部署", "自托管", "self-host", "self host", "docker", "离线"))


# #200 平替雷达：按商业工具查开源/免费替代，逻辑复用 core.pure。
# 展示只陈述可核对的客观差异（是否开源/免费/可自部署），不编造能力事实。
_ALT_CARD_CSS = """
<style>
.alt-wrap { display:flex; flex-direction:column; gap:14px; margin:6px 0 4px; }
.alt-card { border:1px solid rgba(127,127,127,.28); border-radius:12px; padding:14px 16px;
  background:rgba(127,127,127,.05); }
.alt-head { display:flex; align-items:baseline; gap:10px; flex-wrap:wrap; margin-bottom:8px; }
.alt-target { font-size:1.06rem; font-weight:700; }
.alt-arrow { color:#e0673b; font-weight:700; }
.alt-subs { display:flex; flex-wrap:wrap; gap:8px; margin:8px 0; }
.alt-chip { display:inline-flex; align-items:center; gap:6px; padding:5px 11px; border-radius:999px;
  background:rgba(76,175,80,.14); border:1px solid rgba(76,175,80,.4); font-size:.9rem;
  text-decoration:none; }
.alt-chip:hover { background:rgba(76,175,80,.26); }
.alt-reason { font-size:.86rem; opacity:.82; line-height:1.6; margin:4px 0 0; }
.alt-empty { padding:28px; text-align:center; opacity:.7; }
</style>
"""


def render_alternatives_tab(data: dict) -> None:
    st.markdown("#### 平替雷达 · 开源 / 免费替代")
    st.caption("给商业工具找开源或免费的同类替代。仅陈述可核对的开源 / 免费 / 可自部署差异，具体能力请自行核对。")
    groups = normalized_alternatives(data)
    if not groups:
        st.info("暂无平替数据。")
        return
    cats = ["全部"] + alternative_categories(groups)
    col1, col2 = st.columns([2, 1])
    with col1:
        kw = st.text_input("搜工具名 / 场景", key="alt_keyword", placeholder="例如：ChatGPT、图像、编程")
    with col2:
        cat = st.selectbox("场景分类", cats, key="alt_category")
    filtered = filter_alternatives(groups, kw, cat)
    st.caption(f"匹配 {len(filtered)} / {len(groups)} 组平替关系")
    if not filtered:
        st.info("没有匹配的平替关系。换个关键词，或点「全部」看所有。")
        return
    st.markdown(_ALT_CARD_CSS, unsafe_allow_html=True)
    by_id = {
        t["id"]: t
        for key in ("aiTools", "aiResources", "techResources", "testTools", "learningSites")
        for t in data.get(key, [])
    }
    for g in filtered:
        target = g["target"]
        target_url = str((by_id.get(target["id"]) or {}).get("url") or "")
        target_label = (
            f"[{escape(target['name'])}]({_safe_href(target_url)})" if target_url else escape(target["name"])
        )
        chips = "".join(
            f'<a class="alt-chip" href="{_safe_href(str((by_id.get(s["id"]) or {}).get("url") or "#"))}" '
            f'target="_blank" rel="noopener">{escape(s["name"])}</a>'
            for s in g["substitutes"]
        )
        reason = escape(g["reason"])
        st.markdown(
            f'<div class="alt-card"><div class="alt-head">'
            f'<span class="alt-target">{target_label}</span>'
            f'<span class="alt-arrow">→ 开源 / 免费替代</span></div>'
            f'<div class="alt-subs">{chips}</div>'
            f'<p class="alt-reason">{reason}</p></div>',
            unsafe_allow_html=True,
        )
        # 可加入工作台：复用工作台收藏机制，来源标注「平替雷达」。
        favorite_label = f"收藏这组平替（{target['name']}）"
        if st.button(favorite_label, key=f"alt_add_{target['id']}"):
            added = _workspace_add(
                _workspace_ref(
                    "平替", "平替雷达", str(target["name"]), target_url,
                    tags=[str(s["name"]) for s in g["substitutes"]],
                )
            )
            st.success("已加入「我的工作台」。" if added else "这组平替已在工作台中。")


def _all_items_for_discovery(data: dict) -> list[dict]:
    items = []
    for key in ("aiTools", "aiResources", "techResources", "testTools", "learningSites"):
        for item in data.get(key, []) or []:
            if isinstance(item, dict) and item.get("name"):
                items.append(item)
    # #OSS-LINK: 开源项目探索是新增内容源，每日发现也应从这里抽取，
    # 否则 110 个项目永远进不了「每天发现一个」的候选池。
    for item in data.get("ossProjects", []) or []:
        if isinstance(item, dict) and item.get("name"):
            items.append(item)
    return items


def render_discover_tab(data: dict) -> None:
    """#203 每日发现：按日期确定性挑工具，同日所有人看到同一批，可分享。"""
    st.markdown("#### 每日发现")
    china_tz = timezone(timedelta(hours=8))
    today = datetime.now(china_tz).strftime("%Y-%m-%d")
    st.caption(f"今天的发现（{today}）——按日期从全站条目里稳定挑选，刷新不变，可分享给同事。")

    items = _all_items_for_discovery(data)
    picks = daily_picks(items, today, count=3)
    if not picks:
        st.info("暂无可发现的条目。")
        return
    # #216: 对齐静态站 discover-card——三列网格 + 黄左边框 + 标题/标签徽章/描述。
    cols = st.columns(3)
    for idx, item in enumerate(picks):
        name = str(item.get("name", ""))
        url = _safe_href(str(item.get("url", "")))
        desc = str(item.get("description", "") or "")
        tags = [str(t) for t in (item.get("tags", []) or [])[:6]]
        badge_html = "".join(f"<span class='rc-badge'>{escape(t)}</span>" for t in tags)
        with cols[idx % 3]:
            with st.container(border=True):
                st.markdown(
                    f"<div class='rc-discover'><div class='rc-head'>"
                    f"<div class='rc-title'>{escape(name)}</div>"
                    f"<div class='rc-badges'>{badge_html}</div></div>"
                    f"<div class='rc-desc'>{escape(_truncate(desc, 120))}</div></div>",
                    unsafe_allow_html=True,
                )
                if url:
                    st.link_button("打开工具 ↗", url)
                if st.button("收藏", key=f"discover_fav_{item.get('id', name)}"):
                    added = _workspace_add(
                        _workspace_ref("每日发现", "每日发现", name, url, tags=tags)
                    )
                    st.success("已加入「我的工作台」。" if added else "已在工作台中。")

    # 换一批：换日期种子，仍确定性。
    if st.button("看看昨天的发现", key="discover_prev_day"):
        yesterday = (datetime.now(china_tz) - timedelta(days=1)).strftime("%Y-%m-%d")
        st.caption(f"昨天（{yesterday}）的发现：")
        for item in daily_picks(items, yesterday, count=3):
            st.markdown(f"- [{escape(str(item.get('name','')))}]({_safe_href(str(item.get('url','')))})")


def render_paths_tab(data: dict) -> None:
    """#203 学习路径：用真实条目把学习网站 / 工具 / 配方串成可跟做的路线。"""
    st.markdown("#### 学习路径")
    st.caption("把学习网站、工具与场景配方按先后顺序串成一条路线，照着走就能从入门到落地。节点链接全部复用全站真实条目。")
    paths = normalized_learning_paths(data)
    if not paths:
        st.info("暂无学习路径。")
        return
    failed = load_link_status().get("failed", {})
    # #216: 对齐静态站 path-card——卡片网格 + 绿左边框 + 编号步骤列表。
    cols = st.columns(2)
    for idx, path in enumerate(paths):
        roles = " / ".join(escape(str(r)) for r in path["roles"])
        step_rows = []
        for step in path["steps"]:
            name = step["name"] or step["label"]
            if step["url"]:
                url = _safe_href(step["url"])
                bad = _link_is_bad(step["url"], failed)
                node = f"<a href='{url}' target='_blank' rel='noopener noreferrer'>{escape(name)}</a>"
                if bad:
                    node += " <span class='mini-warn'>⚠️ 链接异常</span>"
            else:
                node = escape(name)
            step_rows.append(
                f"<li><span class='rc-step-kind'>{escape(str(step['kind']))}</span> {node}"
                f"<div class='rc-step-label'>{escape(step['label'])}</div></li>"
            )
        steps_html = "".join(step_rows)
        summary = escape(path["summary"]) if path["summary"] else ""
        with cols[idx % 2]:
            with st.container(border=True):
                st.markdown(
                    f"<div class='rc-head'><div class='rc-title'>{escape(path['title'])}</div>"
                    f"<div class='rc-badges'><span class='rc-badge'>{roles}</span></div></div>"
                    f"<div class='rc-desc'>{summary}</div>"
                    f"<ol class='rc-steps'>{steps_html}</ol>",
                    unsafe_allow_html=True,
                )
                if st.button("收藏此路径", key=f"path_fav_{path['id']}"):
                    added = _workspace_add(
                        _workspace_ref("学习路径", "学习路径", path["title"], tags=path["roles"])
                    )
                    st.success("已加入「我的工作台」。" if added else "已在工作台中。")


# #OSS: 开源项目探索——图文卡片，按 GitHub 仓库创建时间排序。
_OSS_CAT_COLORS = [
    "#f0a202", "#5961f9", "#12b886", "#e8590c", "#7048e8", "#0ca678", "#e64980",
    "#1c7ed6", "#f76707", "#ae3ec9", "#495057", "#2b8a3e", "#c2255c", "#087f5b",
]


def _oss_cat_color(categories: list[str], cat: str) -> str:
    try:
        idx = categories.index(cat)
    except ValueError:
        idx = 0
    return _OSS_CAT_COLORS[idx % len(_OSS_CAT_COLORS)]


def _oss_card_html(item: dict, categories: list[str], faved: bool = False) -> str:
    """单张开源项目卡片：封面 + 标题 + 简介 + 徽章 + 元信息 + 双入口。

    #231 去重：GitHub social preview 封面自带仓库名/描述/Stars，
    有封面时正文不再重复显示标题与 stars（仅保留创建时间、中文解读等增量信息），
    封面 alt 设为项目名以兼顾屏幕阅读器；无封面（降级首字块）时保留标题与 stars。
    """
    name = escape(str(item.get("name", "")))
    desc = escape(_truncate(str(item.get("description", "") or ""), 96))
    cat = str(item.get("category", ""))
    color = _oss_cat_color(categories, cat)
    created = str(item.get("createdAt", "") or "")
    stars = int(item.get("stars", 0) or 0)
    stars_txt = f"★ {stars / 1000:.1f}k" if stars >= 1000 else (f"★ {stars}" if stars else "")
    # #OSS-COVER: 封面优先用仓库内置 WebP（静态资源快且不受 opengraph 图床限流），
    # 没有本地图时才回退到外链。localCover 形如 "oss-covers/xxx.webp"。
    # 用 /app/static/ 本地路径：本地预览直接命中，Cloud 下由桥接脚本
    # applyCdnFallback 自动镜像到 CDN（与图标/CSS 同一套降级机制）；
    # 不能在 Python 端直接 to_cdn_url——那样本地预览也会强制走 CDN tag，而新封面
    # 尚未进入已发布 tag 会 404。
    local_cover = str(item.get("localCover", "") or "")
    cover = STATIC_BASE + local_cover if local_cover else str(item.get("cover", "") or "")
    initial = escape((str(item.get("name", ""))[:1] or "开").upper())
    # 封面：先显示分类色块 + 首字占位，GitHub social preview 加载成功后再覆盖。
    # 旧逻辑只在 onerror 时显示占位：弱网/本地预览下图片长时间 pending 会留白。
    if cover:
        cover_html = (
            f"<div class='oss-cover' style='--oss-accent:{color}'>"
            f"<img src='{escape(cover)}' alt='{name}' loading='lazy' "
            f"onload=\"this.nextElementSibling.style.display='none'\" "
            f"onerror=\"this.style.display='none'\">"
            f"<div class='oss-cover-fallback' style='display:flex'>{initial}</div>"
            f"</div>"
        )
    else:
        cover_html = (
            f"<div class='oss-cover' style='--oss-accent:{color}'>"
            f"<div class='oss-cover-fallback' style='display:flex'>{initial}</div></div>"
        )
    # 有封面时标题与 stars 已在封面中出现，正文省略以免重复；无封面时保留以标识项目
    title_html = "" if cover else f"<h3 class='oss-title'>{name}</h3>"
    card_class = "oss-card oss-card--covered" if cover else "oss-card"
    is_new = "<span class='oss-new'>NEW</span>" if item.get("isNew") else ""
    meta_bits = []
    if created:
        meta_bits.append(f"<span class='oss-date'>创建于 {escape(created)}</span>")
    if stars_txt and not cover:
        meta_bits.append(f"<span class='oss-stars'>{escape(stars_txt)}</span>")
    meta_html = f"<div class='oss-meta'>{''.join(meta_bits)}</div>" if meta_bits else ""
    tags = [str(t) for t in (item.get("tags", []) or [])[:3]]
    badge_html = "".join(f"<span class='oss-badge'>{escape(t)}</span>" for t in tags)
    # 同一仓库的第二篇中文解读：去重后合并到这里，用一个不占按钮行的轻量
    # 角标链接呈现，既不重复出卡片，也不丢文章入口。
    csdn2 = str(item.get("csdn2Url", "") or "")
    if csdn2:
        badge_html += (
            f"<a class='oss-badge oss-badge-link' href='{_safe_href(csdn2)}' "
            f"target='_blank' rel='noopener noreferrer'>解读 ② ↗</a>"
        )
    gh = str(item.get("githubUrl", "") or "")
    gh2 = str(item.get("secondUrl", "") or "")
    csdn = str(item.get("csdnUrl", "") or "")
    links = []
    if gh:
        links.append(
            f"<a class='oss-btn primary' href='{_safe_href(gh)}' target='_blank' "
            f"rel='noopener noreferrer'>GitHub ↗</a>"
        )
    # 一个条目关联两个仓库时（如 OpenSpec + Superpowers）并列出第二个入口。
    if gh2:
        links.append(
            f"<a class='oss-btn' href='{_safe_href(gh2)}' target='_blank' "
            f"rel='noopener noreferrer'>GitHub ② ↗</a>"
        )
    if csdn:
        links.append(
            f"<a class='oss-btn' href='{_safe_href(csdn)}' target='_blank' "
            f"rel='noopener noreferrer'>中文解读 ↗</a>"
        )
    # #OSS-STAR: 收藏星标放在按钮行、与 GitHub / 中文解读并排（oss-btn flex:1
    # 平分，星标固定宽度），点一下收藏、再点取消。事件由桥接脚本转发到
    # 每个卡片对应的隐藏 st.button（toggle 写 session_state）。
    star_label = "取消收藏" if faved else "收藏到工作台"
    oid = escape(str(item.get("id", "") or name))
    star_html = (
        f"<button type='button' class='oss-star{' faved' if faved else ''}' "
        f"data-oss-fav='{oid}' aria-pressed='{str(faved).lower()}' "
        f"title='{star_label}' aria-label='{star_label}'>{'★' if faved else '☆'}</button>"
    )
    links.append(star_html)  # 星标始终是按钮行的最后一项
    links_html = f"<div class='oss-links'>{''.join(links)}</div>"
    return (
        f"<article class='{card_class}' style='--oss-accent:{color}'>{cover_html}"
        f"<div class='oss-body'>"
        f"<div class='oss-cat'>{escape(cat)}{is_new}</div>"
        f"{title_html}"
        f"<p class='oss-desc'>{desc}</p>"
        f"{f'<div class={chr(39)}oss-badges{chr(39)}>{badge_html}</div>' if badge_html else ''}"
        f"{meta_html}{links_html}</div></article>"
    )


def _oss_categories_sidebar(data: dict) -> None:
    """#OSS-SIDEBAR: 把开源分类渲染到左侧栏（与其它栏目筛选交互一致）。

    侧栏 radio 的值写进 session_state["oss_category"]，由 render_oss_explore_tab
    读取做筛选；这个值同时是 tab 分支生成侧栏 DOM 的副作用来源，品牌 overlay
    得以挂载。选项前移到此处统一 seed，避免会话里残留非法值让 radio 报错。
    """
    projects = data.get("ossProjects", []) or []
    categories = [str(c) for c in (data.get("ossCategories") or [])]
    options = ["全部"] + categories
    if st.session_state.get("oss_category") not in options:
        st.session_state["oss_category"] = "全部"
    # 侧栏每项带条数，与技术资源库侧栏及静态端一致。
    counts = {"全部": len(projects)}
    for cat in categories:
        counts[cat] = sum(1 for p in projects if str(p.get("category", "")) == cat)
    st.sidebar.radio(
        "开源分类", options, key="oss_category",
        format_func=lambda value, c=counts: f"{value} ({c.get(value, 0)})",
    )


def render_oss_explore_tab(data: dict) -> None:
    """#OSS: 开源项目探索——CSDN 14 类、115 项目，图文卡片，按仓库创建时间倒序。"""
    projects = data.get("ossProjects", []) or []
    categories = data.get("ossCategories", []) or []
    if not projects:
        render_spotlight(OSS_TAB)
        st.info("暂无开源项目条目。")
        return
    render_spotlight(OSS_TAB, len(projects), len(categories))
    # #OSS-SEARCH: 站内搜索 + 分类就地筛选叠加生效；搜索框放在醒目位置补上顶部留白。
    query = st.text_input(
        "搜索开源项目",
        placeholder="搜索项目名称、简介、标签或分类…",
        key="oss_search",
    )
    # #OSS-SIDEBAR: 分类筛选已移到左侧栏（_oss_categories_sidebar 渲染），
    # 这里只读取侧栏 radio 写入的 session_state，主区不再重复一排胶囊。
    picked = str(st.session_state.get("oss_category", "全部") or "全部")
    shown = projects if picked == "全部" else [p for p in projects if str(p.get("category", "")) == picked]
    needle = str(query or "").strip().lower()
    if needle:
        def _oss_match(p: dict) -> bool:
            hay = " ".join(
                [str(p.get("name", "")), str(p.get("description", "")),
                 str(p.get("category", "")), str(p.get("articleTitle", "")),
                 str(p.get("ghDesc", "")), str(p.get("url", "")),
                 str(p.get("githubUrl", "")), str(p.get("secondUrl", "")),
                 str(p.get("csdnUrl", ""))]
                + [str(t) for t in (p.get("tags", []) or [])]
            ).lower()
            return needle in hay
        shown = [p for p in shown if _oss_match(p)]
    # #247: 高星 Skill 仓库迁到开源项目探索：它本质是高星 GitHub 仓库榜单，
    # 归到开源项目更顺；只在默认视图（全部 + 无搜索词）展示，筛选/搜索时让位给项目结果。
    if picked == "全部" and not needle:
        render_skill_hotspots(data)
    st.caption(f"找到 {len(shown)} / {len(projects)} 个开源项目")
    # 三列网格；数据已按 createdAt 降序（无 GitHub 置底）
    cols = st.columns(3)
    slots: list[list[dict]] = [[], [], []]
    for idx, item in enumerate(shown):
        slots[idx % 3].append(item)
    for col, items in zip(cols, slots):
        with col:
            for item in items:
                name = str(item.get("name", ""))
                gh = str(item.get("githubUrl", "") or item.get("url", "") or "")
                fav_key = f"开源项目:{OSS_TAB}:{name}"
                faved = any(
                    x.get("key") == fav_key
                    for x in st.session_state.get("workspace_v1", {}).get("favorites", [])
                )
                st.markdown(_oss_card_html(item, categories, faved), unsafe_allow_html=True)
                # #OSS-FAV: 视觉上星标嵌在卡片里（桥接脚本转发点击），这里保留
                # 一个原生 st.button 承载 toggle 逻辑；用 CSS 隐藏，避免露出文字按钮。
                # 动作由 on_click 的 args 固定（add / remove 幂等），不在回调里按
                # 当前 faved 取反，避免 rerun 时序导致重复转发时把收藏翻回去。
                st.button(
                    "收藏切换", key=f"oss_fav_{item.get('id', name)}",
                    on_click=_oss_fav_callback,
                    args=(fav_key, name, gh,
                          [str(t) for t in (item.get("tags", []) or [])[:6]], faved),
                    help="收藏 / 取消收藏该开源项目",
                )


def render_recipe_tab(data: dict) -> None:
    recipes = data.get("recipes", []) or []
    failed = load_link_status().get("failed", {})
    st.markdown("#### 场景配方库")
    st.caption(
        "按角色和场景把工具、步骤、Prompt 与验收清单串成一套可直接复用的方案。"
        "工具链接直接复用全站数据，不会在配方里留死链副本。"
    )

    search = st.text_input("搜索配方", key="recipe_search", placeholder="搜索场景、痛点、标签或工具名")
    categories = ["全部", *sorted({str(r.get("category", "")) for r in recipes if r.get("category")})]
    category = st.selectbox("配方分类", categories, key="recipe_category")
    # #202: 角色筛选 + 进度概览——按适用角色快速定位，并汇总已勾选的验收清单。
    roles = ["全部", *recipe_roles(recipes)]
    role = st.selectbox("适用角色", roles, key="recipe_role")
    keyword = search.strip().lower()
    shown = filter_recipes(recipes, keyword=keyword, category=category, role=role)

    # 全站配方进度（验收清单勾选状态由 st.checkbox 的 key 存在 session_state）。
    progress_marks = {}
    for r in recipes:
        ident = str(r.get("id", ""))
        marks = {}
        for i in range(len(r.get("checklist", []) or [])):
            marks[str(i)] = bool(st.session_state.get(f"recipe_check_{ident}_{i}", False))
        progress_marks[ident] = marks
    total_items = sum(len(r.get("checklist", []) or []) for r in recipes)
    done_items = sum(recipe_progress(r, progress_marks)["done"] for r in recipes)
    st.caption(f"当前展示 {len(shown)} / {len(recipes)} 个配方 · 验收进度 {done_items}/{total_items} 项")

    active_filters = []
    if category != "全部":
        active_filters.append(f"分类：{category}")
    if role != "全部":
        active_filters.append(f"角色：{role}")
    if keyword:
        active_filters.append(f"关键词：{search.strip()}")
    if active_filters:
        st.caption("当前筛选 · " + " / ".join(active_filters) + " · 下方下拉切回「全部」可清除")
    if not shown:
        st.info("没有匹配配方，换个关键词或分类试试。")
        return

    for recipe in shown:
        ident = str(recipe.get("id", "recipe"))
        with st.expander(f"{recipe.get('scene', '未命名场景')} · {recipe.get('category', '未分类')}", expanded=False):
            st.markdown(f"**适用角色**：{' / '.join(str(x) for x in recipe.get('roles', []))}")
            st.markdown(f"**解决什么**：{recipe.get('pain', '')}")
            st.markdown("**推荐工具链**")
            tool_lines = []
            for tool_name in recipe.get("tools", []):
                found = _find_item_by_name(data, str(tool_name))
                if found:
                    _, item = found
                    url = _safe_href(item.get("url", ""))
                    badge = " ⚠️ 链接异常" if _link_is_bad(item.get("url", ""), failed) else ""
                    tool_lines.append(f"- [{escape(str(tool_name))}]({url}){badge} — {escape(str(item.get('description', '')))}")
                else:
                    tool_lines.append(f"- {escape(str(tool_name))}（索引中暂无详情页）")
            st.markdown("\n".join(tool_lines))
            st.markdown("**执行步骤**")
            st.markdown("\n".join(f"{i}. {escape(str(step))}" for i, step in enumerate(recipe.get("steps", []), 1)))
            st.markdown("**可直接复制的 Prompt**")
            prompt_text = str(recipe.get("prompt", ""))
            st.code(prompt_text, language="text")
            st.download_button(
                f"下载 Prompt · {ident}",
                data=prompt_text,
                file_name=f"{ident}-prompt.txt",
                mime="text/plain",
                key=f"recipe_prompt_{ident}",
            )
            st.markdown("**验收清单**（勾选即记录执行进度）")
            for i, item_text in enumerate(recipe.get("checklist", [])):
                st.checkbox(str(item_text), key=f"recipe_check_{ident}_{i}")
            _prog = recipe_progress(recipe, progress_marks)
            if _prog["total"]:
                st.progress(_prog["percent"] / 100, text=f"已完成 {_prog['done']}/{_prog['total']} 项（{_prog['percent']}%）")
            if st.button("收藏此配方到工作台", key=f"recipe_fav_{ident}"):
                added = _workspace_add(
                    _workspace_ref("配方", "场景配方", str(recipe.get("scene", ident)), tags=recipe.get("tags", []))
                )
                st.success("已加入「我的工作台」。" if added else "该配方已在工作台中，无需重复收藏。")

            # Issue #100: one click saves the whole toolchain + prompt +
            # checklist as a single workspace entry; idempotent by key.
            if st.button("整套加入工作台（工具链 + Prompt + 验收清单）", key=f"recipe_chain_{ident}"):
                chain = _workspace_ref(
                    "配方链", "场景配方", str(recipe.get("scene", ident)), tags=recipe.get("tags", [])
                )
                chain["tools"] = []
                for tool_name in recipe.get("tools", []):
                    found = _find_item_by_name(data, str(tool_name))
                    chain["tools"].append(
                        {"name": str(tool_name), "url": str(found[1].get("url", "")) if found else ""}
                    )
                chain["prompt"] = str(recipe.get("prompt", ""))
                chain["checklist"] = [str(x) for x in recipe.get("checklist", [])]
                added = _workspace_add(chain)
                st.success("整套方案已加入「我的工作台」。" if added else "整套方案已在工作台中，无需重复添加。")


def render_decision_tab(data: dict) -> None:
    st.markdown("#### 选型决策器")
    st.caption(
        "先设硬约束，再按你的权重给候选工具打分。未知/未核实的维度不计入总分并在结果中标注「数据不足」，"
        "不会编造中间分；维护活跃度与私有部署由描述、标签推断。"
    )

    sections = ["全部", *[s for s, _ in _all_sections(data)]]
    section = st.selectbox("候选范围", sections, key="decision_section")
    task = st.text_input("我要解决的问题（用于场景匹配）", key="decision_task", placeholder="例如：接口自动化测试")

    c1, c2 = st.columns(2)
    with c1:
        require_open = st.checkbox("必须开源", key="decision_req_open")
        require_api = st.checkbox("必须有 API / SDK", key="decision_req_api")
    with c2:
        require_chinese = st.checkbox("必须中文友好", key="decision_req_chinese")
        free_only = st.checkbox("只看免费 / 试用", key="decision_req_free")
    require_private = st.checkbox("必须支持私有部署 / 本地运行", key="decision_req_private")

    st.markdown("**权重（0 = 不考虑，5 = 最重要）**")
    cols = st.columns(3)
    weights: dict[str, int] = {}
    for idx, (key, label) in enumerate(DECISION_AXES.items()):
        with cols[idx % 3]:
            weights[key] = st.slider(label, 0, 5, DECISION_DEFAULT_WEIGHTS[key], key=f"decision_weight_{key}")

    candidates: list[tuple[str, dict]] = []
    for sec, items in _all_sections(data):
        if section != "全部" and sec != section:
            continue
        candidates.extend((sec, item) for item in items)

    metrics_by_name: dict[str, dict[str, float | None]] = {}
    scored: list[tuple[str, dict, int, dict[str, float | None]]] = []
    for sec, item in candidates:
        metrics = decision_metrics(item, task)
        # Hard constraints need a known positive; unknown dims cannot
        # silently satisfy a requirement (issue #98).
        if require_open and not (metrics["openSource"] is not None and metrics["openSource"] > 1.0):
            continue
        if require_api and not (metrics["api"] is not None and metrics["api"] > 1.0):
            continue
        if require_chinese and not (metrics["chinese"] is not None and metrics["chinese"] > 1.0):
            continue
        if free_only and metrics["price"] != 5.0:
            continue
        if require_private and not supports_private_deploy(item):
            continue
        score, _ = decision_score(item, task, weights)
        name = str(item.get("name", "未命名"))
        metrics_by_name[name] = metrics
        scored.append((sec, item, score, metrics))

    scored.sort(key=lambda row: row[2], reverse=True)
    scored = scored[:8]
    st.caption(f"满足硬约束的候选：{len(scored)} 个（最多展示 8 个）")
    if not scored:
        st.warning("没有满足硬约束的候选，试着放宽条件。")
        return

    rows = [
        "| 工具 | 栏目 | 得分 | 结论 | 关键维度 |",
        "| --- | --- | ---: | --- | --- |",
    ]
    for sec, item, score, metrics in scored:
        name = str(item.get("name", "未命名"))
        dims = " / ".join(
            f"{label} {int(metrics[k])}"
            for k, label in DECISION_AXES.items()
            if weights.get(k, 0) > 0 and metrics.get(k) is not None
        )
        unknown = [k for k in DECISION_AXES if weights.get(k, 0) > 0 and metrics.get(k) is None]
        warn = f"（{len(unknown)} 个维度数据不足）" if unknown else ""
        rows.append(
            f"| {escape(name)} | {escape(sec)} | {score}{warn} | {_verdict(score)} | {escape(dims)} |"
        )
    st.markdown("\n".join(rows))

    top = scored[:5]
    constraints = [x for x, ok in (
        ("开源", require_open), ("API/SDK", require_api), ("中文友好", require_chinese),
        ("免费/试用", free_only), ("私有部署", require_private),
    ) if ok] or ["无硬约束"]
    prompt_lines = [
        f"我要做：{task.strip() or '（未填写场景）'}",
        f"硬约束：{'、'.join(constraints)}",
        "权重：" + "、".join(f"{label}={weights[k]}" for k, label in DECISION_AXES.items()),
        "候选与本站评分：",
    ]
    for sec, item, score, _ in top:
        prompt_lines.append(f"- {item.get('name')}（{sec}，{score} 分，{_verdict(score)}）")
    prompt_lines.extend([
        "",
        "请你作为独立技术选型顾问：",
        "1. 给出最终推荐及理由，不要照抄本站排序；",
        "2. 指出每个候选的适用边界与不适合谁；",
        "3. 列出 3 条落地风险与对应的验证方式；",
        "4. 如果我遗漏了关键约束，请先追问。",
    ])
    prompt_text = "\n".join(prompt_lines)
    st.markdown("**一键生成选型 Prompt**")
    st.code(prompt_text, language="text")
    st.download_button(
        "下载选型 Prompt",
        data=prompt_text,
        file_name="aitool-remix-selection-prompt.txt",
        mime="text/plain",
        key="decision_prompt_download",
    )
    if st.button("把首选方案加入工作台", key="decision_fav"):
        sec, item, _, _ = top[0]
        added = _workspace_add(
            _workspace_ref(
                "选型", sec, str(item.get("name", "未命名")), str(item.get("url", "")),
                tags=[task.strip()] if task.strip() else [],
            )
        )
        st.success("已加入「我的工作台」。" if added else "该首选方案已在工作台中。")

    # Issue #101 + #204: persist the whole decision — constraints, weights,
    # ranking and verdict — so the judgment is reusable and comparable.
    plan_name = st.text_input("给这份方案起个名字（便于回放对比）", key="decision_plan_name",
                              placeholder="例如：优先开源 / 只看免费")
    if st.button("保存决策记录（约束 / 权重 / 排名）", key="decision_save_record"):
        stamp = datetime.now().strftime("%Y-%m-%d %H:%M")
        custom = plan_name.strip()
        name_text = f"决策：{custom or (task.strip() or '未命名场景')} · {stamp}"
        record = _workspace_ref(
            "决策记录", "选型决策器", name_text, tags=[task.strip()] if task.strip() else []
        )
        record["decision"] = {
            "section": section,
            "task": task,
            "open": bool(require_open),
            "api": bool(require_api),
            "chinese": bool(require_chinese),
            "free": bool(free_only),
            "private": bool(require_private),
            "weights": {k: int(weights[k]) for k in DECISION_AXES},
            "ranking": [
                {
                    "name": str(it.get("name", "")),
                    "tab": sec_name,
                    "score": sc,
                    "verdict": _verdict(sc),
                }
                for sec_name, it, sc, _ in scored[:5]
            ],
        }
        added = _workspace_add(record)
        st.success("决策记录已保存到「我的工作台」，可随时复用配置。" if added else "同名决策记录已存在。")

    # #204 方案回放对比：把工作台里所有决策记录并列成一张表。
    ws_state = st.session_state.get("workspace_v1", {})
    saved_records = [r for r in ws_state.get("favorites", []) if r.get("kind") == "决策记录"]
    if len(saved_records) >= 2:
        st.markdown("**方案回放对比**（工作台里已保存的决策记录）")
        with st.expander(f"并列对比 {len(saved_records)} 份方案", expanded=False):
            names = [str(r.get("name", "未命名")) for r in saved_records]
            picked = st.multiselect("选择要对比的方案（≥2）", names, default=names[:2], key="decision_replay_pick")
            chosen_records = [r for r in saved_records if str(r.get("name", "")) in set(picked)]
            replay_md = decision_replay_table(chosen_records)
            if replay_md:
                st.markdown(replay_md)
            else:
                st.caption("请至少勾选 2 份方案。")
    elif len(saved_records) == 1:
        st.caption("方案回放：再保存一份不同配置的决策记录，即可并列对比。")


def _workspace_markdown(state: dict) -> str:
    lines = ["# 我的 aitool-remix 工作台", ""]
    for ref in state.get("favorites", []):
        name = str(ref.get("name", "未命名"))
        url = str(ref.get("url", ""))
        title = f"[{name}]({url})" if url else name
        tags = " / ".join(str(t) for t in ref.get("tags", []))
        lines.append(f"- **{title}** · {ref.get('section', '')} · {ref.get('kind', '')}" + (f" · {tags}" if tags else ""))
        # #100/#101: chains and decision records export their payload.
        if ref.get("kind") == "配方链" and ref.get("tools"):
            for tool in ref["tools"]:
                tool_url = str(tool.get("url", ""))
                tool_name = str(tool.get("name", ""))
                lines.append(f"  - [{tool_name}]({tool_url})" if tool_url else f"  - {tool_name}")
            if ref.get("prompt"):
                lines.append("  - Prompt:")
                for line in str(ref["prompt"]).split("\n"):
                    lines.append(f"    > {line}")
            if ref.get("checklist"):
                lines.append("  - 验收清单:")
                for item in ref["checklist"]:
                    lines.append(f"    - [ ] {item}")
        if ref.get("kind") == "决策记录" and isinstance(ref.get("decision"), dict):
            d = ref["decision"]
            constraints = "、".join(
                label
                for flag, label in (
                    (d.get("open"), "开源"), (d.get("api"), "API/SDK"), (d.get("chinese"), "中文友好"),
                    (d.get("free"), "免费/试用"), (d.get("private"), "私有部署"),
                )
                if flag
            )
            lines.append(f"  - 约束：{constraints or '无硬约束'} · 任务：{d.get('task') or '未填写'}")
            lines.append("  - 权重：" + "、".join(f"{k}={v}" for k, v in (d.get("weights") or {}).items()))
            for i, row in enumerate(d.get("ranking", []), 1):
                lines.append(f"  - {i}. {row.get('name')}（{row.get('tab')}，{row.get('score')} 分，{row.get('verdict')}）")
    return "\n".join(lines)


def _workspace_sidebar() -> str:
    """#237: 工作台独立 tab 的侧栏——按收藏类型筛选，顺带让左上角品牌区
    有 st.sidebar.* 可挂载（无侧栏调用时品牌 overlay 会留白）。"""
    state = st.session_state.setdefault("workspace_v1", {"favorites": [], "tags": []})
    favs = state.get("favorites", [])
    counts: dict[str, int] = {}
    for ref in favs:
        kind = str(ref.get("kind") or "其他")
        if kind not in WORKSPACE_KINDS:
            kind = "其他"
        counts[kind] = counts.get(kind, 0) + 1

    def _fmt(kind: str) -> str:
        if kind == "全部":
            return f"全部 ({len(favs)})"
        return f"{kind} ({counts[kind]})" if counts.get(kind) else kind

    picked = st.sidebar.radio("收藏类型", ["全部", *WORKSPACE_KINDS], format_func=_fmt,
                              key="workspace_filter")
    st.sidebar.caption("收藏保存在当前会话；可用导出 / 导入 JSON 在设备间迁移。")
    return str(picked or "全部")


def render_workspace_tab(data: dict, filter_kind: str = "全部") -> None:
    state = st.session_state.setdefault("workspace_v1", {"favorites": [], "tags": []})
    state.setdefault("favorites", [])
    state.setdefault("tags", [])
    favorites_all = state["favorites"]
    # #237 页面设计：顶部三格概览，一眼看到收藏规模、覆盖栏目与自定义标签数。
    sections = {str(r.get("section") or "其他") for r in favorites_all}
    st.markdown(
        "<div class='ws-stats'>"
        f"<div class='ws-stat'><span class='ws-stat-num'>{len(favorites_all)}</span>"
        "<span class='ws-stat-label'>已收藏条目</span></div>"
        f"<div class='ws-stat'><span class='ws-stat-num'>{len(sections)}</span>"
        "<span class='ws-stat-label'>覆盖栏目</span></div>"
        f"<div class='ws-stat'><span class='ws-stat-num'>{len(state['tags'])}</span>"
        "<span class='ws-stat-label'>自定义标签</span></div>"
        "</div>",
        unsafe_allow_html=True,
    )

    add_col, tag_col = st.columns([3, 2])
    with add_col:
        keyword = st.text_input("全站搜索并收藏", key="workspace_search", placeholder="输入工具名或关键词")
        matches = []
        key = keyword.strip().lower()
        for sec, items in _all_sections(data):
            for item in items:
                if key and key not in text_blob(item):
                    continue
                matches.append((sec, item))
        # #OSS-LINK: 开源项目是独立数据源，不在 section_payload 里，单独纳入全站搜索。
        for item in data.get("ossProjects", []) or []:
            if key and key not in text_blob(item):
                continue
            matches.append((OSS_TAB, item))
        labels = [f"{sec} · {item.get('name')}" for sec, item in matches[:30]]
        choice = st.selectbox("选择条目", labels if labels else ["（无匹配）"], key="workspace_choice")
        if st.button("加入收藏", key="workspace_add") and matches and choice != "（无匹配）":
            idx = labels.index(choice)
            sec, item = matches[idx]
            _workspace_add(_workspace_ref("工具", sec, str(item.get("name", "")), str(item.get("url", ""))))
            st.success(f"已收藏 {item.get('name')}")
    with tag_col:
        new_tag = st.text_input("新增自定义标签", key="workspace_new_tag", placeholder="例如：本季度选型")
        if st.button("添加标签", key="workspace_add_tag") and new_tag.strip():
            tag = new_tag.strip()
            if tag not in state["tags"]:
                state["tags"].append(tag)
            st.success(f"已添加标签 {tag}")

    # #237: 侧栏按收藏类型筛选；用完整列表的下标做 widget key，筛选后不串位。
    def _kind_of(ref: dict) -> str:
        k = str(ref.get("kind") or "其他")
        return k if k in WORKSPACE_KINDS else "其他"

    shown = [(idx, ref) for idx, ref in enumerate(state["favorites"])
             if filter_kind == "全部" or _kind_of(ref) == filter_kind]
    st.markdown(f"**已收藏 {len(shown)} 项**" + (f" · {filter_kind}" if filter_kind != "全部" else ""))
    if not shown:
        if not state["favorites"]:
            st.info("还没有收藏。可在上方搜索并加入，或去「开源项目探索」点卡片里的星标收藏。")
            st.markdown(
                "<a class='ws-empty-link' href='?tab=%E5%BC%80%E6%BA%90%E9%A1%B9%E7%9B%AE%E6%8E%A2%E7%B4%A2'>"
                "去开源项目探索逛逛 →</a>", unsafe_allow_html=True,
            )
        else:
            st.info(f"「{filter_kind}」下还没有收藏，试试左侧其它类型。")
    else:
        tag_options = sorted(set(state["tags"]) | {t for _idx, ref in shown for t in ref.get("tags", [])})
        for idx, ref in shown:
            cols = st.columns([3, 2, 1])
            with cols[0]:
                name = str(ref.get("name", "未命名"))
                url = str(ref.get("url", ""))
                if url:
                    st.markdown(f"**[{escape(name)}]({_safe_href(url)})**")
                else:
                    st.markdown(f"**{escape(name)}**")
                st.caption(f"{ref.get('section', '')} · {ref.get('kind', '')}")
                # #100/#101: show the payload of chain / decision records.
                if ref.get("kind") == "配方链" and ref.get("tools"):
                    st.caption("工具链：" + " → ".join(str(t.get("name", "")) for t in ref["tools"]))
                if ref.get("kind") == "决策记录" and isinstance(ref.get("decision"), dict):
                    d = ref["decision"]
                    ranking = "；".join(
                        f"{i + 1}. {r.get('name')}（{r.get('score')} 分，{r.get('verdict')}）"
                        for i, r in enumerate(d.get("ranking", []))
                    )
                    st.caption(f"任务：{d.get('task') or '未填写'} · 排名：{ranking or '（空）'}")
            with cols[1]:
                # #101: load a saved decision back into the decision maker.
                if ref.get("kind") == "决策记录" and isinstance(ref.get("decision"), dict):
                    if st.button("复用配置到决策器", key=f"ws_reuse_{idx}"):
                        d = ref["decision"]
                        st.session_state["decision_section"] = str(d.get("section", "全部"))
                        st.session_state["decision_task"] = str(d.get("task", ""))
                        st.session_state["decision_req_open"] = bool(d.get("open"))
                        st.session_state["decision_req_api"] = bool(d.get("api"))
                        st.session_state["decision_req_chinese"] = bool(d.get("chinese"))
                        st.session_state["decision_req_free"] = bool(d.get("free"))
                        st.session_state["decision_req_private"] = bool(d.get("private"))
                        for axis, value in (d.get("weights") or {}).items():
                            key_name = f"decision_weight_{axis}"
                            if key_name in st.session_state or axis in DECISION_AXES:
                                st.session_state[key_name] = int(value)
                        st.session_state["active_tab"] = WORKBENCH_TAB
                        st.rerun()
                selected = st.multiselect(
                    "标签", tag_options, default=ref.get("tags", []), key=f"ws_tag_{idx}", label_visibility="collapsed"
                )
                if selected != ref.get("tags", []):
                    ref["tags"] = selected
            with cols[2]:
                if st.button("移除", key=f"ws_remove_{idx}"):
                    _workspace_remove(str(ref.get("key", "")))
                    st.rerun()

    export_col, import_col = st.columns(2)
    with export_col:
        st.download_button(
            "导出 JSON",
            data=json.dumps(state, ensure_ascii=False, indent=2),
            file_name="aitool-remix-workspace.json",
            mime="application/json",
            key="workspace_export_json",
        )
        st.download_button(
            "导出 Markdown",
            data=_workspace_markdown(state),
            file_name="aitool-remix-workspace.md",
            mime="text/markdown",
            key="workspace_export_md",
        )
    with import_col:
        uploaded = st.file_uploader("导入 JSON", type="json", key="workspace_import")
        if uploaded is not None:
            try:
                imported = json.loads(uploaded.read().decode("utf-8"))
                if isinstance(imported, dict) and isinstance(imported.get("favorites"), list):
                    st.session_state["workspace_v1"] = {
                        "favorites": imported["favorites"],
                        "tags": imported.get("tags", []),
                    }
                    st.success("导入成功。")
                else:
                    st.error("文件格式不正确：需要 favorites 列表。")
            except Exception as exc:
                st.error(f"导入失败：{exc}")


def main() -> None:
    st.set_page_config(page_title="AI资源库 · Lucas 的网站与工具导航", page_icon="🧭", layout="wide")
    data = load_data()
    ensure_state(data)

    render_header(data.get("siteMeta", {}), data)
    render_ui_bridge()

    tabs = data.get("tabs", [])
    if not tabs:
        st.error("数据缺失：tabs")
        return

    # 方案B（静态优先 / P2）：快报专页模式。静态门面把「前线快报」外链到这里
    # （?tab=快报&standalone=1）。此时 Streamlit 只服务实时快报/热点：栏目栏
    # 收窄为单选并隐藏，顶部给出「返回静态主站」。仍绑定同一个 radio key，
    # 避免与 _hydrate_state_from_query 的深链写入冲突。
    standalone = is_standalone_news() and AI_NEWS_TAB in tabs
    if standalone:
        st.session_state["active_tab"] = AI_NEWS_TAB
        st.markdown(
            '<style>'
            'div[data-testid="stRadio"]{display:none!important}'
            '.news-standalone-bar{display:flex;align-items:center;justify-content:space-between;'
            'gap:12px;max-width:1000px;margin:2px auto 14px;padding:8px 14px;'
            'border:1px solid #dce4f0;border-radius:10px;background:#f7faff}'
            '.news-back-link{font-size:14px;font-weight:600;color:#22407e;text-decoration:none}'
            '.news-back-link:hover{text-decoration:underline}'
            '.news-standalone-tag{font-size:11px;font-weight:700;color:#2f5fd0;'
            'background:rgba(47,95,208,.12);padding:3px 9px;border-radius:999px}'
            '</style>'
            '<div class="news-standalone-bar">'
            '<a href="' + _static_site_url(data) + '" class="news-back-link">'
            '← 返回资源主站</a>'
            '<span class="news-standalone-tag">实时快报</span></div>',
            unsafe_allow_html=True,
        )
        radio_tabs = [AI_NEWS_TAB]
    else:
        radio_tabs = tabs

    # Bind the radio to the same key that the URL hydration writes, otherwise a
    # ?tab= deep link is silently overwritten by the first radio option.
    active_tab = st.radio(
        "栏目", radio_tabs, key="active_tab", horizontal=True, label_visibility="collapsed"
    )

    # #177: 地址栏的 ?tab= 之前只在首次加载读一次，之后切栏目就停在旧值——
    # 用户在 AI资源库 点侧栏入口跳到 Prompt，再用顶栏切回 AI资源库，URL 还写着
    # Prompt，刷新/分享就回到错的栏目。这里把 ?tab= 与当前栏目对齐（只有不一致
    # 时才写，避免无谓的 rerun）。
    try:
        _qp = _get_query_params()
        if _qp.get("tab") != active_tab:
            _next = {k: v for k, v in _qp.items() if k not in ("tab", "subcat", "sub", "open")}
            _next["tab"] = active_tab
            st.query_params.from_dict(_next)
    except Exception:
        pass

    # Issue #93: switching tabs keeps the search keyword — users often want to
    # hunt the same term across columns. Only a fresh ?q= deep link seeds it.
    st.session_state["_last_rendered_tab"] = active_tab
    # No st.session_state["active_tab"] = ... here: the radio owns that key now,
    # and writing to it after widget instantiation raises
    # StreamlitWidgetAlreadyInstantiatedError on recent versions.
    # Auto-refresh is now server-side fragments (news + skill hotspots); no
    # JS timer scope sync / full-page reload is needed anymore.

    if active_tab == "关于我们":
        # #211: 与静态端一致，关于我们也走统一的 L2 聚焦头。
        render_spotlight("关于我们")
        render_announcement(data)
    elif active_tab == AI_NEWS_TAB:
        render_ai_news_tab(data)
    elif active_tab == TEST_TOOLSET_TAB:
        # #OSS: 姊妹项目介绍卡已下线——QA Toolkit 等现已收进「开源项目探索」栏，
        # 这里只保留九大分类的工具/文档列表，避免同一项目在两栏重复展示。
        _items, _cats = section_payload(data, active_tab)
        _picked = str(st.session_state.get("category_by_tab", {}).get(active_tab, "全部") or "全部")
        render_spotlight(active_tab, len(_items) or None, len(_cats) or None,
                         category_list=[str(c) for c in _cats], selected=_picked)
        render_tools(data, active_tab, head=False)
    elif active_tab == OSS_TAB:
        # #OSS: 开源项目探索——独立图文卡片 tab，按 GitHub 创建时间排序。
        # #OSS-SIDEBAR: 分类从主区横排胶囊移到左侧栏，与其它栏目筛选交互一致，
        # 首屏不再被 13 个分类挤占；同时 st.sidebar.* 让侧栏 DOM 生成，品牌
        # overlay 有处可挂（左上角 logo + 标题不再留白）。
        _oss_categories_sidebar(data)
        render_oss_explore_tab(data)
    elif active_tab == WORKBENCH_TAB:
        # #149: 三个视图放在侧栏切换，主区一次只渲染一个，页面不再拉得很长
        view = st.sidebar.radio("视图", WORKBENCH_VIEWS, key="workbench_view", horizontal=False)
        render_page_cover(WORKBENCH_TAB, view=view)
        if view == RECIPE_TAB:
            render_recipe_tab(data)
        elif view == ALTERNATIVES_TAB:
            render_alternatives_tab(data)
        elif view == DECISION_TAB:
            render_decision_tab(data)
        elif view == DISCOVER_TAB:
            render_discover_tab(data)
        elif view == PATHS_TAB:
            render_paths_tab(data)
        else:
            render_workspace_tab(data)
    elif active_tab == ALTERNATIVES_TAB:
        render_alternatives_tab(data)
    elif active_tab == RECIPE_TAB:
        render_recipe_tab(data)
    elif active_tab == DECISION_TAB:
        render_decision_tab(data)
    elif active_tab == WORKSPACE_TAB:
        # #237: 我的工作台独立 tab——统一 L2 聚焦头 + 侧栏按收藏类型筛选。
        render_spotlight(WORKSPACE_TAB)
        render_workspace_tab(data, _workspace_sidebar())
    else:
        render_tools(data, active_tab)


if __name__ == "__main__":
    main()
