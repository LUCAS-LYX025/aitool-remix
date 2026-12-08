from __future__ import annotations

import base64
import json
import re
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from html import escape, unescape
from pathlib import Path
from urllib.parse import quote, urlencode, urljoin, urlparse
from urllib.request import Request, urlopen

import streamlit as st

BASE_DIR = Path(__file__).resolve().parent
DATA_PATH = BASE_DIR / "data.json"
ICON_DIR = BASE_DIR / "icons"
ICON_NAME_MAP_PATH = ICON_DIR / "name_overrides.json"
TEST_TOOLSET_TAB = "测试工程师常用工具集"
TEST_TOOLSET_URL = "https://lucas-testtool-online.streamlit.app/"
AI_NEWS_TAB = "🚀 前线快报"
RECIPE_TAB = "场景配方"
DECISION_TAB = "选型决策器"
WORKSPACE_TAB = "我的工作台"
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
    """#114: keep only a lightweight stem -> path index in memory.

    The previous version base64-encoded every icon up front, pinning ~14MB of
    data URIs in RAM for 878 icons (scales linearly with the icon count). This
    index is a few dozen KB; actual data URIs are produced on demand by
    ``icon_data_uri`` for only the icons a rendered page needs.
    """
    mapping: dict[str, Path] = {}
    if not ICON_DIR.exists():
        return mapping
    for path in ICON_DIR.iterdir():
        if path.is_file() and path.suffix.lower() in _ICON_EXTS:
            mapping.setdefault(path.stem.lower(), path)
    return mapping


@st.cache_data(show_spinner=False)
def icon_data_uri(stem: str) -> str:
    """Convert a single icon to a data URI, cached per stem (#114)."""
    path = load_local_icon_paths().get(str(stem).lower())
    if path is None:
        return ""
    raw = path.read_bytes()
    return f"data:{_icon_mime(path)};base64," + base64.b64encode(raw).decode("ascii")


def load_local_icon_data_uri() -> dict[str, str]:
    """Back-compat helper: only used where a full map is explicitly required.

    Callers on hot render paths should prefer ``load_local_icon_paths`` +
    ``icon_data_uri`` so only the icons actually shown get encoded.
    """
    return {stem: icon_data_uri(stem) for stem in load_local_icon_paths()}


@st.cache_resource(show_spinner=False)
def load_toolset_logo_data_uri() -> str:
    """本地 QA Toolkit 徽标的 data URI（webp），避免依赖外链图片。"""
    path = ICON_DIR / "qa_toolkit_logo.webp"
    if not path.exists():
        return ""
    raw = path.read_bytes()
    return "data:image/webp;base64," + base64.b64encode(raw).decode("ascii")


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


def get_domain(url: str) -> str:
    try:
        return urlparse(url).netloc.replace("www.", "") or url
    except Exception:
        return url


def get_hostname(url: str) -> str:
    try:
        host = urlparse(url).hostname
        return host or ""
    except Exception:
        return ""


def _is_safe_http_url(url: str) -> bool:
    raw = str(url or "").strip()
    if not raw:
        return False
    try:
        parsed = urlparse(raw)
    except Exception:
        return False
    return parsed.scheme.lower() in {"http", "https"} and bool(parsed.netloc)


def _safe_href(url: str, fallback: str = "#") -> str:
    raw = str(url or "").strip()
    if _is_safe_http_url(raw):
        return escape(raw, quote=True)
    return escape(fallback, quote=True)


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


def text_blob(item: dict) -> str:
    # aliases are search-only synonyms (former brand names etc.) and are not
    # rendered on the card, but must be findable (#42 follow-up).
    return " ".join(
        [
            str(item.get("name", "")),
            str(item.get("description", "")),
            " ".join(str(x) for x in (item.get("tags", []) or [])),
            " ".join(str(x) for x in (item.get("aliases", []) or [])),
            # scenarios are the vocabulary users search by (压测/回归/漏洞扫描…)
            # and must stay searchable (#50).
            " ".join(str(x) for x in ((item.get("compare", {}) or {}).get("scenarios", []) or [])),
            str(item.get("category", "")),
        ]
    ).lower()


def contains_term(blob: str, term: str) -> bool:
    """Match a keyword inside a lowercase blob.

    CJK terms are substrings, but latin terms must match on word boundaries:
    a plain ``\"pro\" in blob`` test also fires on prompt / product / professional
    and made the price fallback report "付费" for unrelated tools.
    """
    if not term:
        return False
    if re.search(r"[一-鿿]", term):
        return term in blob
    return re.search(r"(?<![a-z0-9])" + re.escape(term) + r"(?![a-z0-9])", blob) is not None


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


def section_payload(data: dict, tab: str) -> tuple[list[dict], list[str]]:
    # #118: derive from the shared tabSources map instead of a hardcoded table.
    # Keeps the Streamlit renderer in lockstep with the static getTabPayload.
    source = (data.get("tabSources") or {}).get(tab, {})
    items_key = source.get("items")
    categories_key = source.get("categories")
    return (
        list(data.get(items_key, [])) if items_key else [],
        list(data.get(categories_key, [])) if categories_key else [],
    )


def _first_query_value(value: object) -> str:
    if isinstance(value, list):
        return str(value[0]).strip() if value else ""
    if isinstance(value, tuple):
        return str(value[0]).strip() if value else ""
    return str(value or "").strip()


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


def _hydrate_state_from_query(data: dict) -> None:
    params = _get_query_params()
    if not params:
        return

    tabs = [str(x) for x in (data.get("tabs") or [])]
    requested_tab = params.get("tab", "").strip()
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


def _compare_scenarios(item: dict) -> str:
    compare = item.get("compare", {})
    if isinstance(compare, dict):
        compare_scenarios = compare.get("scenarios")
        if isinstance(compare_scenarios, list):
            values = [str(x).strip() for x in compare_scenarios if str(x).strip()]
            if values:
                return " / ".join(values[:3])
        text = str(compare_scenarios or "").strip()
        if text:
            return text
        alt_text = str(compare.get("scenario", "")).strip()
        if alt_text:
            return alt_text

    for key in ("bestFor", "scenario", "scenarios", "useCases"):
        value = item.get(key)
        if isinstance(value, list):
            lines = [str(x).strip() for x in value if str(x).strip()]
            if lines:
                return " / ".join(lines[:3])
        text = str(value or "").strip()
        if text:
            return text

    tags = item.get("tags", []) or []
    if isinstance(tags, list):
        skip = {"ai", "工具", "tool", "对话", "模型", "平台"}
        picked: list[str] = []
        for tag in tags:
            text = str(tag).strip()
            if not text:
                continue
            if text.lower() in skip:
                continue
            picked.append(text)
            if len(picked) >= 3:
                break
        if picked:
            return " / ".join(picked)
    return "待补充"


def _render_compare_panel(tab: str, filtered_items: list[dict]) -> None:
    # The Prompt section holds communities, docs and evaluation platforms, not
    # "tools"; a neutral subject keeps the copy honest in every section (#22).
    subject = {
        "AI工具": "工具",
        "Prompt": "提示词资源",
        "Skill": "Skill 资源",
        "MCP": "MCP 资源",
        "OpenClaw": "OpenClaw 资源",
        "软件测试工具": "测试工具",
        "软件测试学习网站": "学习资源",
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

    compare_key = f"compare_selection_{tab}"
    existing = st.session_state.get(compare_key, [])
    if not isinstance(existing, list):
        existing = []
    st.session_state[compare_key] = [x for x in existing if x in option_labels][:3]

    def _clear_compare_selection() -> None:
        st.session_state[compare_key] = []

    with st.expander(f"{subject}对比（Beta）", expanded=False):
        st.caption(f"勾选 2-3 个{subject}后，按价格 / 开源 / API / 中文支持 / 适用场景做横向对比。")
        multiselect_kwargs = {
            "label": f"选择待对比{subject}",
            "options": option_labels,
            "key": compare_key,
            "placeholder": "可多选，建议 2-3 个",
            "help": f"最多可选择 3 个{subject}进行横向对比。",
        }
        try:
            selected_labels = st.multiselect(max_selections=3, **multiselect_kwargs)
        except TypeError:
            # Backward compatibility for older Streamlit versions.
            selected_labels = st.multiselect(**multiselect_kwargs)
            if len(selected_labels) > 3:
                keep = selected_labels[:3]
                selected_labels = keep
                st.warning(f"最多对比 3 个{subject}，已保留前 3 个。")

        selected_count = len(selected_labels)
        st.caption(f"已选择 {selected_count}/3")
        if selected_count > 0:
            st.button(
                "清空对比选择",
                key=f"{compare_key}_clear",
                on_click=_clear_compare_selection,
            )

        chosen = [(label, label_to_item[label]) for label in selected_labels if label in label_to_item]
        if 0 < len(chosen) < 2:
            st.info(f"至少选择 2 个{subject}后显示对比结果。")
            return
        if len(chosen) < 2:
            return

        metric_rows: list[tuple[str, dict[str, str]]] = []
        hidden_metrics: list[str] = []
        strict_metrics = {"价格", "开源", "API", "中文支持"}
        metrics = ("价格", "开源", "API", "中文支持", "适用场景", "官网")

        def _is_unknown(value: str) -> bool:
            text = str(value or "").strip()
            return text in {"", "待补充", "未知", "N/A", "-"}

        for metric in metrics:
            row: dict[str, str] = {}
            for label, item in chosen:
                if metric == "价格":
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


def _strip_html(text: str) -> str:
    raw = unescape(text or "")
    return re.sub(r"<[^>]+>", "", raw).strip()


def _parse_news_time(raw: str) -> datetime | None:
    text = (raw or "").strip()
    if not text:
        return None
    try:
        dt = parsedate_to_datetime(text)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except Exception:
        pass
    try:
        iso = text.replace("Z", "+00:00")
        dt = datetime.fromisoformat(iso)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except Exception:
        return None


def _format_news_time(dt: datetime | None) -> str:
    if dt is None:
        return "时间未知"
    china_tz = timezone(timedelta(hours=8))
    return dt.astimezone(china_tz).strftime("%Y-%m-%d %H:%M")


def _truncate(text: str, limit: int = 120) -> str:
    t = (text or "").strip()
    if len(t) <= limit:
        return t
    return t[: max(0, limit - 1)].rstrip() + "…"


def _parse_countdown_time(raw: str) -> datetime | None:
    text = (raw or "").strip()
    if not text:
        return None
    try:
        dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except Exception:
        dt = None
    if dt is None:
        for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
            try:
                dt = datetime.strptime(text, fmt)
                break
            except Exception:
                continue
    if dt is None:
        return None
    if dt.tzinfo is None:
        china_tz = timezone(timedelta(hours=8))
        dt = dt.replace(tzinfo=china_tz)
    return dt.astimezone(timezone.utc)


def _countdown_text(seconds: int) -> str:
    sec = max(0, int(seconds))
    if sec <= 0:
        return "已开始"
    if sec < 60:
        return "不足1分钟"
    if sec < 3600:
        return f"{sec // 60}分钟"
    if sec < 86400:
        h = sec // 3600
        m = (sec % 3600) // 60
        return f"{h}小时{m}分钟"
    d = sec // 86400
    h = (sec % 86400) // 3600
    return f"{d}天{h}小时"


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


def _parse_github_repo(url: str) -> tuple[str, str] | None:
    raw = (url or "").strip()
    if not raw:
        return None
    try:
        parsed = urlparse(raw)
        host = (parsed.hostname or "").lower()
        if host not in {"github.com", "www.github.com"}:
            return None
        parts = [x for x in parsed.path.split("/") if x]
        if len(parts) < 2:
            return None
        owner = parts[0].strip()
        repo = parts[1].strip()
        if not owner or not repo:
            return None
        repo = repo.removesuffix(".git")
        return owner, repo
    except Exception:
        return None


def _extract_skill_repo_key(item: dict) -> str:
    for key in ("downloadUrl", "url"):
        repo = _parse_github_repo(str(item.get(key, "")).strip())
        if repo:
            return f"{repo[0]}/{repo[1]}"
    return ""


def _format_compact_count(value: int) -> str:
    n = max(0, int(value))
    if n >= 1_000_000:
        text = f"{n / 1_000_000:.1f}M"
    elif n >= 1_000:
        text = f"{n / 1_000:.1f}k"
    else:
        text = str(n)
    return text.replace(".0", "")


def _skill_star_score(raw: object) -> float:
    if isinstance(raw, (int, float)):
        return float(raw)
    text = str(raw or "").strip().lower().replace(",", "")
    match = re.search(r"(\d+(?:\.\d+)?)\s*([mk]?)", text)
    if not match:
        return 0.0
    number = float(match.group(1))
    unit = match.group(2)
    if unit == "m":
        return number * 1_000_000.0
    if unit == "k":
        return number * 1_000.0
    return number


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


def _relative_news_time(ts: float) -> str:
    if not ts:
        return "时间未知"
    now = datetime.now(timezone.utc).timestamp()
    # Feed timestamps in the future (usually a timezone-parsing bug) are not
    # real news: showing "刚刚" would wrongly game recency signals.
    if ts > now + 300:
        return "时间未知"
    delta = max(0, int(now - ts))
    if delta < 60:
        return "刚刚"
    if delta < 3600:
        return f"{delta // 60} 分钟前"
    if delta < 86400:
        return f"{delta // 3600} 小时前"
    return f"{delta // 86400} 天前"


def _tier_rank(tier: str) -> int:
    return {"S": 3, "A": 2, "B": 1}.get((tier or "B").upper(), 1)


def _emotion_tag(text: str) -> str:
    t = (text or "").lower()
    if any(k in t for k in ["辟谣", "rumor", "澄清", "fake", "misinfo"]):
        return "🚨 辟谣"
    if any(k in t for k in ["争议", "监管", "起诉", "lawsuit", "ban", "风险"]):
        return "🤔 争议"
    if any(k in t for k in ["教程", "guide", "论文", "paper", "benchmark", "开源"]):
        return "💡 干货"
    if any(k in t for k in ["发布", "release", "launch", "上线", "融资", "增长", "突破", "升级"]):
        return "📈 利好"
    return "💡 观察"


def _event_blob(ev: dict) -> str:
    return " ".join(
        [
            str(ev.get("title", "")),
            str(ev.get("summary", "")),
            str(ev.get("source", "")),
            str(ev.get("source_line", "")),
            " ".join(str(x) for x in ev.get("sources", [])),
        ]
    ).lower()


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


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    inter = len(a & b)
    union = len(a | b)
    return inter / union if union else 0.0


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
            summary = _truncate(_strip_html(desc_raw), 140)
            if title and link and link not in seen_links:
                seen_links.add(link)
                items.append(
                    {
                        "title": title,
                        "link": link,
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
        summary = _truncate(_strip_html(desc_raw), 140)
        if title and link and link not in seen_links:
            seen_links.add(link)
            items.append(
                {
                    "title": title,
                    "link": urljoin(source_url, link),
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


def _read_news_snapshot(
    include_community: bool,
    max_age_seconds: int = NEWS_SNAPSHOT_TTL_SECONDS,
    max_per_feed: int | None = None,
) -> list[dict] | None:
    try:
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
def fetch_ai_news(max_per_feed: int, include_community: bool = False, nonce: int = 0) -> tuple[list[dict], list[str]]:
    _ = nonce  # cache-buster by refresh button
    all_items: list[dict] = []
    errors: list[str] = []

    # Fast path: reuse fresh local snapshot when user did not force refresh.
    if nonce == 0:
        snapshot_events = _read_news_snapshot(
            include_community=include_community,
            max_age_seconds=NEWS_SNAPSHOT_TTL_SECONDS,
            max_per_feed=max_per_feed,
        )
        if snapshot_events:
            return snapshot_events, []
        stale_snapshot_events = _read_news_snapshot(
            include_community=include_community,
            max_age_seconds=NEWS_STALE_SNAPSHOT_MAX_AGE_SECONDS,
        )
        if stale_snapshot_events:
            return stale_snapshot_events, [STALE_NEWS_SNAPSHOT_MARK]

    feeds = _active_news_feeds(include_community=include_community)
    if not feeds:
        return [], []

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
    events = _build_news_events(all_items)
    if events:
        _write_news_snapshot(include_community=include_community, events=events, max_per_feed=max_per_feed)
        return events, errors

    # Fallback: if all sources fail, return latest snapshot (even stale).
    fallback_events = _read_news_snapshot(
        include_community=include_community,
        max_age_seconds=NEWS_STALE_SNAPSHOT_MAX_AGE_SECONDS,
    )
    if fallback_events:
        return fallback_events, errors
    return events, errors


def ensure_state(data: dict) -> None:
    st.session_state.setdefault("active_tab", (data.get("tabs") or [AI_NEWS_TAB])[0])
    st.session_state.setdefault("search", "")
    st.session_state.setdefault("category_by_tab", {})
    st.session_state.setdefault("news_nonce", 0)
    st.session_state.setdefault("news_nonce_applied", 0)
    st.session_state.setdefault("skillhot_nonce", 0)
    st.session_state.setdefault("skillhot_nonce_applied", 0)
    st.session_state.setdefault("url_state_initialized", False)

    tabs = data.get("tabs", [])
    if st.session_state["active_tab"] not in tabs and tabs:
        st.session_state["active_tab"] = tabs[0]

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
        /* #111: no external webfont @import — it is render-blocking and timed
           out at ~30s on CN networks. System fonts render with zero network
           cost, matching the static build's font stack. */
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

        .card-wrap {
            position: relative;
            background: #ffffff;
            border: 1px solid #d8e4ef;
            border-radius: 16px;
            padding: 14px 14px 12px;
            margin-bottom: 12px;
            box-shadow: 0 10px 20px rgba(20, 48, 80, 0.07);
            transition: transform 0.18s ease, box-shadow 0.18s ease, border-color 0.18s ease;
            overflow: hidden;
        }

        .card-wrap::before {
            content: "";
            position: absolute;
            inset: 0 auto auto 0;
            width: 100%;
            height: 4px;
            background: linear-gradient(90deg, #ff8b53, #4eb7c7);
            opacity: 0.9;
        }

        .card-link:hover .card-wrap {
            transform: translateY(-3px);
            border-color: #95bad9;
            box-shadow: 0 16px 26px rgba(20, 48, 80, 0.14);
        }

        .card-top {
            display: flex;
            justify-content: space-between;
            align-items: flex-start;
            gap: 8px;
            margin-bottom: 6px;
        }

        .card-left {
            display: flex;
            align-items: flex-start;
            gap: 10px;
            min-width: 0;
            flex: 1;
        }

        .card-title-wrap {
            min-width: 0;
        }

        .card-icon {
            width: 36px;
            height: 36px;
            border-radius: 10px;
            border: 1px solid #d5e3f1;
            background: #ffffff;
            object-fit: contain;
            padding: 2px;
            flex: 0 0 36px;
        }

        .card-icon-fallback {
            width: 36px;
            height: 36px;
            border-radius: 10px;
            border: 1px solid #d5e3f1;
            background: linear-gradient(135deg, #eaf4ff, #f9fbff);
            color: #35566f;
            font-weight: 700;
            display: grid;
            place-items: center;
            flex: 0 0 36px;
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
        }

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
            color: #324456;
            font-size: 0.9rem;
            line-height: 1.5;
            min-height: 62px;
            margin-top: 8px;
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
        }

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

        .news-shell {
            border: 1px solid #d8e4ef;
            border-radius: 16px;
            background: #ffffff;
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
            font-size: 1.02rem;
            font-weight: 800;
            color: #1b2e42;
        }

        .news-meta {
            font-size: 0.8rem;
            color: #597086;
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
            background: #ff4c4c;
            color: #fff;
            font-size: 0.66rem;
            font-weight: 800;
            letter-spacing: 0.03em;
        }

        @keyframes breaking-scroll {
            0% { transform: translateX(0); }
            100% { transform: translateX(-50%); }
        }

        .hot-grid {
            display: grid;
            gap: 10px;
            padding: 12px;
            background: #f7fbff;
        }

        .hot-card {
            display: grid;
            gap: 8px;
            border: 1px solid #deebf7;
            border-radius: 12px;
            background: #ffffff;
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

        .news-summary {
            color: #4b6177;
            font-size: 0.86rem;
            line-height: 1.48;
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

        .countdown-top {
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 8px;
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
        }

        .countdown-title {
            font-size: 0.94rem;
            font-weight: 700;
            color: #1d3349;
            line-height: 1.38;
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

        .hot-title {
            font-size: 0.95rem;
            font-weight: 700;
            color: #1e3247;
            line-height: 1.4;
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

        @media (max-width: 768px) {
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
        </style>
"""

def render_header(meta: dict) -> None:
    st.markdown(
        _HEADER_CSS,
        unsafe_allow_html=True,
    )
    st.markdown(
        f"""
        <section class="hero-shell">
            <div class="hero-kicker">AI & Testing Resource Hub</div>
            <div class="main-title">{escape(meta.get('title', '资源导航'))}</div>
            <div class="subtitle">{escape(meta.get('subtitle', ''))}</div>
        </section>
        """,
        unsafe_allow_html=True,
    )


def render_announcement(data: dict) -> None:
    sections = data.get("announcement", {}).get("sections", [])
    if not sections:
        st.info("暂无公告内容")
        return

    ann_map = {s["label"]: s for s in sections}
    labels = list(ann_map.keys())

    active = st.sidebar.radio("公告菜单", labels, key="ann_label")
    current = ann_map[active]
    title = escape(str(current.get("title", "公告")))
    intro = escape(str(current.get("intro", ""))).replace("\n", "<br/>")
    bullets = current.get("bullets", []) or []
    footer = escape(str(current.get("footer", ""))) if current.get("footer") else ""
    cta_text = escape(str(current.get("ctaText", ""))) if current.get("ctaText") else ""
    cta_url = _safe_href(str(current.get("ctaUrl", ""))) if current.get("ctaUrl") else ""

    bullet_html = "".join(
        f"<li><span class='ann-no'>{idx:02d}</span><span class='ann-line'>{escape(str(line))}</span></li>"
        for idx, line in enumerate(bullets, start=1)
    )
    footer_html = f"<div class='ann-footer'>{footer}</div>" if footer else ""
    cta_html = (
        f"<div class='ann-cta-wrap'><a class='ann-cta-btn' href='{cta_url}' target='_self' rel='noopener noreferrer'>{cta_text}</a></div>"
        if cta_text and cta_url != "#"
        else ""
    )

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
        </style>
        """,
        unsafe_allow_html=True,
    )

    st.markdown(
        f"""
        <section class="ann-shell">
            <div class="ann-kicker">站点说明</div>
            <div class="ann-title">{title}</div>
            <div class="ann-intro">{intro}</div>
            <ul class="ann-list">{bullet_html}</ul>
            {footer_html}
            {cta_html}
        </section>
        """,
        unsafe_allow_html=True,
    )


def render_skill_hotspots(data: dict) -> None:
    seed_groups = data.get("skillHotspots", [])
    if not seed_groups:
        return

    # Settings stay OUTSIDE the fragment (like the news tab): a timed refresh
    # re-runs only the data/hosting area below, never the whole page, so the
    # search box / compare selections on this tab survive (#26).
    with st.sidebar:
        st.markdown("### Skill 热点设置")
        auto_collect = st.toggle(
            "定时收集更新",
            value=True,
            key="skillhot_auto_collect",
            help=f"开启后每 {SKILL_HOTSPOT_REFRESH_MINUTES} 分钟自动拉取一次热点 Skill 仓库信息。",
        )
        if st.button("刷新热点 Skill", key="skillhot_refresh"):
            st.session_state["skillhot_nonce"] = int(st.session_state.get("skillhot_nonce", 0)) + 1

    _render_skill_hotspots_body(seed_groups=seed_groups, auto_collect=auto_collect)


@_fragment_run_every(SKILL_HOTSPOT_REFRESH_INTERVAL_SECONDS)
def _render_skill_hotspots_body(seed_groups: list[dict], auto_collect: bool) -> None:
    """Render the hotspot cards. Runs in a server-side fragment so the
    periodic re-pull never issues a full-page reload (#26)."""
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

    if auto_collect:
        st.caption(f"自动收集间隔：每 {SKILL_HOTSPOT_REFRESH_MINUTES} 分钟（局部刷新，不打断当前操作；支持手动刷新）")
    else:
        st.caption("当前使用静态热点 Skill 数据（已关闭定时收集）")
    if used_stale_snapshot:
        st.caption("已快速加载本地热点缓存，可点击“刷新热点 Skill”立即拉取最新仓库信息。")

    group_html: list[str] = []
    for group in groups:
        category = escape(str(group.get("category", "热点分类")))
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
        group_html.append(
            "<section class='skillhot-group'>"
            f"<div class='skillhot-group-title'>{category}{f' · 更新于 {updated_at}' if updated_at else ''}</div>"
            f"<div class='skillhot-grid'>{''.join(cards)}</div>"
            "</section>"
        )

    st.markdown(
        (
            "<section class='skillhot-shell'>"
            "<div class='skillhot-head'>热点 Skill 分类汇总（按 Star 初筛，自动更新）</div>"
            f"{''.join(group_html)}"
            "</section>"
        ),
        unsafe_allow_html=True,
    )
    if fetch_errors:
        st.caption(f"自动采集提示：{len(fetch_errors)} 个仓库本轮拉取失败，已自动回退缓存/静态数据。")


def _category_selector(label: str, options: list[str], key: str) -> str | None:
    """Category pills with a fallback for the declared minimum Streamlit.

    ``st.pills`` only landed in Streamlit 1.40, and ``width=`` even later,
    while requirements.txt allows 1.37. On older releases the whole tools
    section used to crash with AttributeError, so fall back to a horizontal
    radio there. The widget state is pre-seeded in session_state under ``key``,
    which is why no ``default``/``index`` argument is passed.
    """
    if hasattr(st, "pills"):
        kwargs = {
            "label": label,
            "options": options,
            "selection_mode": "single",
            "key": key,
            "label_visibility": "collapsed",
        }
        try:
            return st.pills(width="stretch", **kwargs)
        except TypeError:
            return st.pills(**kwargs)
    return st.radio(
        label,
        options,
        key=key,
        horizontal=True,
        label_visibility="collapsed",
    )


def render_tools(data: dict, tab: str) -> None:
    items, categories = section_payload(data, tab)
    link_failed = load_link_status().get("failed", {})

    if tab == "Skill":
        # The hotspot cards above are a dynamic Star leaderboard; this list is
        # the full searchable index. Make the distinction explicit (#28).
        st.markdown("#### Skill 全量索引")
        st.caption("上方热点是自动更新的高星榜单；这里是可搜索、可分类的完整 Skill 索引。")

    if tab == "OpenClaw":
        # Naming history drives real search traffic: tutorials still say
        # Clawdbot/Moltbot, so surface the lineage and a starter path (#42).
        st.markdown("#### OpenClaw 生态资源")
        st.caption(
            "命名沿革：Clawdbot → Moltbot → **OpenClaw**（2026-01-29 定名），搜旧名也能命中。"
            "快速上手路径：官方文档 → 中文文档 → 技能市场（ClawHub）→ 技能总清单（awesome-openclaw-skills）。"
        )

    if tab == "软件测试工具":
        # 40+ cards is a lot to scan; give a one-line selection shortcut per
        # category so first-time visitors converge fast (#53).
        st.markdown("#### 测试工具选型速查")
        st.caption(
            "接口测试首选 Postman / Apifox / HttpRunner；性能压测首选 JMeter / k6 / Gatling；"
            "安全测试首选 ZAP / Burp Suite / Nuclei；用例管理首选 禅道 / TestRail；"
            "移动端首选 Appium / Maestro / uiautomator2；AI 测试首选 Testim / Qodo / Applitools。"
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
        selected = _category_selector(f"{tab} 子标签", options, category_key)
        if selected is None:
            selected = "全部"
        st.session_state["category_by_tab"][tab] = selected

    search = st.text_input("搜索", key="search", placeholder=f"在「{tab}」下搜索名称、描述、标签")
    filtered = filter_items(items, search, selected)
    path = f"{tab} / {selected}" if selected else tab
    st.caption(f"当前路径：{path} · 结果：{len(filtered)} / {len(items)}")

    if not filtered:
        st.warning("没有匹配项，试试更短关键词或切换分类。")
        return

    _render_compare_panel(tab=tab, filtered_items=filtered)

    local_icons = load_local_icon_paths()
    name_overrides = load_icon_name_overrides()
    col_html = ["", "", ""]
    for i, item in enumerate(filtered):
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
        tags = "".join(f"<span class='tag'>{escape(str(t))}</span>" for t in item.get("tags", [])[:4])
        category_html = (
            f"<span class='card-category'>{escape(str(item.get('category')))}</span>" if item.get("category") else ""
        )
        link_warn_html = (
            "<span style='margin-left:6px;padding:1px 6px;border-radius:8px;background:#ffe4e4;color:#b42318;font-size:11px;'>链接异常</span>"
            if _link_is_bad(item.get("url", ""), link_failed)
            else ""
        )
        card_html = (
            f"<a class='card-link' href='{item_url}' target='_blank' rel='noopener noreferrer'>"
            "<article class='card-wrap'>"
            "<div class='card-top'>"
            "<div class='card-left'>"
            f"<img class='card-icon' src='{icon_primary}' data-fallback1='{icon_fallback_1}' data-fallback2='{icon_fallback_2}' "
            "alt='' loading='lazy' "
            "onerror=\"if(!this.dataset.tried1){this.dataset.tried1='1';this.src=this.dataset.fallback1;}else if(!this.dataset.tried2){this.dataset.tried2='1';this.src=this.dataset.fallback2;}else{this.style.display='none';this.nextElementSibling.style.display='grid';}\"/>"
            f"<span class='card-icon-fallback' style='display:none'>{item_initial}</span>"
            "<div class='card-title-wrap'>"
            f"<div class='card-title' title='{item_name}'>{item_name}</div>"
            f"<div class='card-meta' title='{item_domain}'>{item_domain}</div>"
            "</div>"
            "</div>"
            f"{category_html}{link_warn_html}"
            "</div>"
            f"<div class='card-desc'>{item_desc}</div>"
            "<div class='card-foot'>"
            f"<div class='tags-wrap'>{tags}</div>"
            "<span class='go-mark'>点击跳转</span>"
            "</div>"
            "</article>"
            "</a>"
        )
        # Issue #103: card-level feedback entry. Rendered as a SIBLING of the
        # card anchor (never nested — browsers auto-close nested <a> and the
        # card would fall apart) with the entry name + URL pre-filled.
        feedback_params = urlencode(
            {
                "template": "data-feedback.yml",
                "title": f"[纠错] {item.get('name', '')}",
                "name": item.get("name", ""),
                "url": item.get("url", ""),
            }
        )
        card_html += (
            "<div class='card-fix-row'>"
            f"<a class='card-fix' href='https://github.com/LUCAS-LYX025/aitool-remix/issues/new?{feedback_params}' "
            "target='_blank' rel='noopener noreferrer' title='链接失效、描述失实、分类错误都可以反馈'>纠错 / 建议更新</a>"
            "</div>"
        )
        col_html[i % 3] += card_html

    cols = st.columns(3)
    for idx, col in enumerate(cols):
        with col:
            if col_html[idx]:
                # Wrap in a block-level <div>: st.markdown routes content through
                # markdown-it, and a column that starts with an inline <a> gets
                # split into an (empty) <p><a></a></p> plus unwrapped content,
                # breaking the link on the FIRST card of every column (#19).
                # A leading <div> makes markdown-it treat it as a raw HTML block.
                st.markdown(f"<div class='card-col'>{col_html[idx]}</div>", unsafe_allow_html=True)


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


@_fragment_run_every(NEWS_AUTO_REFRESH_INTERVAL_SECONDS)
def _render_news_body(
    data: dict | None,
    *,
    max_per_feed: int,
    quick_mode: bool,
    max_total: int,
    hot_count: int,
    agent_focus_count: int,
) -> None:
    """Render the news tab content. Runs inside a 30-min server-side fragment:
    the timed pull no longer reloads the page, so filters/settings survive."""
    _bump_news_nonce_if_new_window()

    st.subheader(AI_NEWS_TAB)
    st.caption("实时滚动头条 + 热度趋势榜 + 长尾时间流，聚合多源 AI 资讯并自动去重（每30分钟自动刷新并拉取）。")

    nonce = int(st.session_state.get("news_nonce", 0))
    nonce_applied = int(st.session_state.get("news_nonce_applied", 0))
    refresh_nonce = nonce if nonce > nonce_applied else 0
    query_nonce = nonce if nonce > 0 else 0

    keyword = st.text_input("关键词筛选", key="news_keyword", placeholder="例如：OpenAI / Agent / 模型 / 论文")
    include_community = not bool(quick_mode)
    active_feeds = _active_news_feeds(include_community=include_community)
    if refresh_nonce:
        with st.spinner("正在刷新前线快报..."):
            events, errors = fetch_ai_news(max_per_feed=max_per_feed, include_community=include_community, nonce=query_nonce)
        st.session_state["news_nonce_applied"] = nonce
    else:
        events, errors = fetch_ai_news(max_per_feed=max_per_feed, include_community=include_community, nonce=query_nonce)
    used_stale_snapshot = STALE_NEWS_SNAPSHOT_MARK in errors
    errors = [x for x in errors if x != STALE_NEWS_SNAPSHOT_MARK]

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

    if not filtered:
        st.warning("当前没有可展示的快报，请放宽筛选条件或点击“刷新快报”。")
        st.caption("提示：来源/区域筛选留空表示不筛选；选择具体「时间范围」时会排除发布时间无法解析的条目。")
        return

    filtered = sorted(filtered, key=lambda x: (float(x.get("heat_score", 0)), float(x.get("timestamp", 0))), reverse=True)
    timeline_events = sorted(filtered, key=lambda x: float(x.get("timestamp", 0)), reverse=True)[:max_total]
    # 热榜同样受「页面最多展示事件」约束（issue #13）：先按时效截断，再按热度取前 N。
    hot_events = sorted(
        timeline_events,
        key=lambda x: (float(x.get("heat_score", 0)), float(x.get("timestamp", 0))),
        reverse=True,
    )[: min(hot_count, len(timeline_events))]
    hot_ids = {str(x.get("id", "")) for x in hot_events}
    tail_events = [x for x in timeline_events if str(x.get("id", "")) not in hot_ids]
    if len(tail_events) < 8:
        tail_events = timeline_events
    agent_events = _collect_claude_codex_feature_events(filtered, limit=agent_focus_count)

    breaking_events = [x for x in timeline_events if bool(x.get("is_breaking")) and now_ts - float(x.get("timestamp", 0)) <= 2 * 3600]
    if not breaking_events:
        sa_recent = [x for x in timeline_events if _tier_rank(str(x.get("tier", "B"))) >= _tier_rank("A")]
        breaking_events = (sa_recent or timeline_events)[: min(8, len(sa_recent or timeline_events))]
    breaking_events = breaking_events[:8]

    source_count = len({src for ev in filtered for src in ev.get("sources", [])})
    mode_text = "极速模式" if quick_mode else "全量模式"
    st.caption(
        f"{mode_text} · 覆盖来源：{source_count} / {len(active_feeds)} · 聚合事件：{len(filtered)} · Claude/Codex 专栏：{len(agent_events)}"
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

    if agent_events:
        agent_rows = "".join(_agent_card(ev) for ev in agent_events)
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
            f"<div class='hot-title'>{escape(str(ev.get('title', '无标题')))}</div>"
            f"<div class='news-summary'>{escape(str(ev.get('summary', '核心看点：点击查看详情。')))}</div>"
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

    hot_rows = "".join(_hot_card(idx, ev) for idx, ev in enumerate(hot_events, start=1))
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

    def _timeline_item(ev: dict) -> str:
        related = int(ev.get("related_count", 0))
        related_html = f"<div class='timeline-related'>其他{related}家媒体也报道了</div>" if related > 0 else ""
        link = _safe_href(str(ev.get("link", "")))
        return (
            f"<article class='timeline-item'>"
            f"<div class='hot-meta-line'>"
            f"<span class='hot-tier'>{escape(str(ev.get('source', '未知来源')))}</span>"
            f"<span class='news-time'>{escape(str(ev.get('relative_time', '时间未知')))}</span>"
            f"</div>"
            f"<a class='news-link' href='{link}' target='_blank' rel='noopener noreferrer'>"
            f"{escape(str(ev.get('title', '无标题')))}</a>"
            f"<div class='news-summary'>{escape(str(ev.get('summary', '核心看点：点击查看详情。')))}</div>"
            f"<div class='news-source-line'>参考来源：{escape(str(ev.get('source_line', '未知来源')))}</div>"
            f"{related_html}"
            f"</article>"
        )

    timeline_rows = "".join(_timeline_item(ev) for ev in tail_events)
    st.markdown(
        (
            "<section class='timeline-wrap'>"
            "<div class='timeline-head'>普通时间流</div>"
            f"<div class='timeline-list'>{timeline_rows}</div>"
            "</section>"
        ),
        unsafe_allow_html=True,
    )


def render_ai_news_tab(data: dict | None = None) -> None:
    # Sidebar settings live OUTSIDE the auto-refresh fragment: the timed pull
    # re-renders only _render_news_body, so keyword/sources/regions/sliders
    # keep their state instead of being wiped by a full-page reload (#10).
    with st.sidebar:
        st.markdown("### 快报设置")
        max_per_feed = st.slider("每个来源抓取条数", min_value=4, max_value=30, value=8, key="news_per_feed")
        quick_mode = st.toggle(
            "极速模式（推荐）",
            value=True,
            key="news_quick_mode",
            help="开启后仅抓取官方与媒体源，页面加载更快。",
        )
        max_total = st.slider("页面最多展示事件", min_value=20, max_value=140, value=70, key="news_max_total")
        hot_count = st.slider("热榜展示条数", min_value=6, max_value=25, value=12, key="news_hot_count")
        agent_focus_count = st.slider(
            "Claude/Codex 专区条数",
            min_value=4,
            max_value=24,
            value=10,
            key="news_agent_focus_count",
        )
        if st.button("刷新快报", key="news_refresh"):
            st.session_state["news_nonce"] = int(st.session_state.get("news_nonce", 0)) + 1
    _render_news_body(
        data,
        max_per_feed=max_per_feed,
        quick_mode=quick_mode,
        max_total=max_total,
        hot_count=hot_count,
        agent_focus_count=agent_focus_count,
    )


def render_test_toolset_tab() -> None:
    st.subheader("测试工程师常用工具集")

    logo = load_toolset_logo_data_uri()
    logo_fallback = (
        "https://raw.githubusercontent.com/LUCAS-LYX025/qa-toolkit/master/"
        "assets/images/qa_toolkit_logo_skills.webp"
    )
    logo_src = logo or logo_fallback
    app_href = _safe_href(TEST_TOOLSET_URL)
    repo_href = _safe_href("https://github.com/LUCAS-LYX025/qa-toolkit")

    intro_html = (
        "<div class='toolset-intro'>"
        "<div class='toolset-top'>"
        f"<img class='toolset-logo' src='{logo_src}' alt='QA Toolkit 徽标' "
        f"onerror=\"this.src='{escape(logo_fallback, quote=True)}'\"/>"
        "<div>"
        "<div class='toolset-title'>QA Toolkit · 测试工程师常用工具集</div>"
        "<div class='toolset-subtitle'>17 个测试工具，装进一个应用</div>"
        "</div>"
        "</div>"
        "<p class='toolset-desc'>"
        "这是同作者的姊妹项目：把造数、写用例、接口自动化、性能压测、安全基线、日志分析等日常测试活儿，"
        "收进一个可本地运行、也能部署到云端的 Streamlit 应用。左侧选工具、右侧干活，结果统一导出 CSV / Excel / JSON / HTML；"
        "界面自带简中 / 繁中 / English / 한국어 四种语言，首访自动定位。"
        "更完整的操作手册、部署指南与更新记录都在项目仓库里。"
        "</p>"
        "<div class='toolset-points'>"
        "<span class='toolset-point'>17 个工具开箱即用</span>"
        "<span class='toolset-point'>本地运行 · 云端可部署</span>"
        "<span class='toolset-point'>四种界面语言</span>"
        "<span class='toolset-point'>结果一键导出</span>"
        "<span class='toolset-point'>自带文档与运行记录</span>"
        "</div>"
        "<div class='toolset-actions'>"
        f"<a class='toolset-btn toolset-btn-primary' href='{app_href}' target='_blank' "
        "rel='noopener noreferrer'>在线体验 ↗</a>"
        f"<a class='toolset-btn toolset-btn-secondary' href='{repo_href}' target='_blank' "
        "rel='noopener noreferrer'>查看源码与文档 ↗</a>"
        "</div>"
        "</div>"
    )
    st.markdown(intro_html, unsafe_allow_html=True)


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


def _metric_from_flag(value: str) -> float | None:
    """Issue #98: unknown/unverified values return None — the scorer must
    exclude the axis instead of silently granting a mid-band guess score."""
    text = str(value or "").strip()
    if text == "是":
        return 5.0
    if text == "部分":
        return 3.0
    if text == "否":
        return 1.0
    return None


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


def _verdict(score: int) -> str:
    if score >= 78:
        return "推荐"
    if score >= 60:
        return "备选"
    return "不推荐"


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
    keyword = search.strip().lower()
    shown = []
    for recipe in recipes:
        blob = " ".join(
            [str(recipe.get("scene", "")), str(recipe.get("pain", "")), " ".join(map(str, recipe.get("tags", []))),
             " ".join(map(str, recipe.get("tools", []))), " ".join(map(str, recipe.get("roles", [])))]
        ).lower()
        if keyword and keyword not in blob:
            continue
        if category != "全部" and recipe.get("category") != category:
            continue
        shown.append(recipe)

    st.caption(f"当前展示 {len(shown)} / {len(recipes)} 个配方")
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
            st.markdown("**验收清单**")
            for i, item_text in enumerate(recipe.get("checklist", [])):
                st.checkbox(str(item_text), key=f"recipe_check_{ident}_{i}")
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

    # Issue #101: persist the whole decision — constraints, weights, ranking
    # and verdict — so the judgment is reusable instead of one-shot.
    if st.button("保存决策记录（约束 / 权重 / 排名）", key="decision_save_record"):
        stamp = datetime.now().strftime("%Y-%m-%d %H:%M")
        name_text = f"决策：{task.strip() or '未命名场景'} · {stamp}"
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


def render_workspace_tab(data: dict) -> None:
    st.markdown("#### 我的工作台")
    st.caption(
        "收藏、打标签、导出清单——不登录、不上传。Streamlit 版保存在当前会话，"
        "用导出 / 导入 JSON 在设备间迁移；静态版保存在浏览器 localStorage。"
    )
    state = st.session_state.setdefault("workspace_v1", {"favorites": [], "tags": []})
    state.setdefault("favorites", [])
    state.setdefault("tags", [])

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

    favorites = state["favorites"]
    st.markdown(f"**已收藏 {len(favorites)} 项**")
    if not favorites:
        st.info("还没有收藏。先在上方搜索并加入，或在场景配方 / 选型决策器里点收藏。")
    else:
        tag_options = sorted(set(state["tags"]) | {t for ref in favorites for t in ref.get("tags", [])})
        for idx, ref in enumerate(list(favorites)):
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
                        st.session_state["active_tab"] = DECISION_TAB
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
    st.set_page_config(page_title="Lucas 常用网站与工具导航", page_icon="🧭", layout="wide")
    data = load_data()
    ensure_state(data)

    render_header(data.get("siteMeta", {}))

    tabs = data.get("tabs", [])
    if not tabs:
        st.error("数据缺失：tabs")
        return

    # Bind the radio to the same key that the URL hydration writes, otherwise a
    # ?tab= deep link is silently overwritten by the first radio option.
    active_tab = st.radio(
        "栏目", tabs, key="active_tab", horizontal=True, label_visibility="collapsed"
    )

    # Issue #93: switching tabs keeps the search keyword — users often want to
    # hunt the same term across columns. Only a fresh ?q= deep link seeds it.
    st.session_state["_last_rendered_tab"] = active_tab
    # No st.session_state["active_tab"] = ... here: the radio owns that key now,
    # and writing to it after widget instantiation raises
    # StreamlitWidgetAlreadyInstantiatedError on recent versions.
    # Auto-refresh is now server-side fragments (news + skill hotspots); no
    # JS timer scope sync / full-page reload is needed anymore.

    if active_tab == "公告":
        render_announcement(data)
    elif active_tab == AI_NEWS_TAB:
        render_ai_news_tab(data)
    elif active_tab == TEST_TOOLSET_TAB:
        render_test_toolset_tab()
    elif active_tab == RECIPE_TAB:
        render_recipe_tab(data)
    elif active_tab == DECISION_TAB:
        render_decision_tab(data)
    elif active_tab == WORKSPACE_TAB:
        render_workspace_tab(data)
    elif active_tab == "Skill":
        render_skill_hotspots(data)
        render_tools(data, active_tab)
    else:
        render_tools(data, active_tab)


if __name__ == "__main__":
    main()
