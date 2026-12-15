"""Pure, Streamlit-free helpers extracted from app.py (architecture #A-1).

These functions have no UI side effects (no ``st.*`` calls) and depend only on
the standard library, so they live here independent of the Streamlit view layer.
app.py re-imports every name to keep its public surface unchanged.
"""
from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from html import escape, unescape
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

HOT_BATCH_SIZE = 12
HOT_ROTATE_SECONDS = 3600
_HOT_LABEL_TZ = timezone(timedelta(hours=8))


def hot_rotation_batch(
    items: list, now_ts: float, size: int = HOT_BATCH_SIZE, window_seconds: int = HOT_ROTATE_SECONDS
) -> tuple[list, str]:
    """#188: pick a time-boxed slice of the hot pool plus its refresh label.

    The pool stays curated (data.json 热门 tags); only the visible 12 rotate,
    so the board looks alive without a backend. Both builds call this with
    ``time.time()`` / ``Date.now()/1000`` and get the same window because the
    bucket is derived from the Unix epoch, not a local midnight.
    """
    pool = list(items or [])
    if not pool:
        return [], ""
    span = max(1, int(window_seconds))
    bucket = int(now_ts // span)
    start = (bucket * max(1, int(size))) % len(pool)
    count = min(max(1, int(size)), len(pool))
    batch = [pool[(start + i) % len(pool)] for i in range(count)]
    window_start = datetime.fromtimestamp(bucket * span, _HOT_LABEL_TZ)
    return batch, window_start.strftime("%Y-%m-%d %H:%M")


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

def section_payload(data: dict, tab: str) -> tuple[list[dict], list[str]]:
    # #118: derive from the shared tabSources map instead of a hardcoded table.
    # Keeps the Streamlit renderer in lockstep with the static getTabPayload.
    source = (data.get("tabSources") or {}).get(tab, {})
    items_key = source.get("items")
    categories_key = source.get("categories")
    items = list(data.get(items_key, [])) if items_key else []
    categories = list(data.get(categories_key, [])) if categories_key else []
    # #222: 主 items 也可整体下沉到一个大分类（技术资源库的 testTools -> 测试工具），
    # 原来的 category 变成 subcategory，供 categorySubs 的 match_sub 精确匹配。
    # 没有 as_category 的栏目（如 AI资源库）行为完全不变。
    primary_group = str(source.get("as_category") or "").strip()
    if primary_group:
        items = [
            dict(it, subcategory=str(it.get("category") or ""), category=primary_group)
            for it in items
        ]
    # #148: 一个栏目可以吃多份数据源（「技术资源库」= 测试工具 + 学习网站 + 开发资源）
    # #181: extra 支持 as_category——把另一份数据整体并入一个新分类
    # （MCP 并入 AI资源库，作为与 AI图像 同级的一个分类，原来的分类名下沉成子目录）。
    for extra in source.get("extra") or []:
        extra_items = extra.get("items")
        extra_categories = extra.get("categories")
        group = str(extra.get("as_category") or "").strip()
        if extra_items:
            for it in data.get(extra_items, []) or []:
                if not group:
                    items.append(it)
                    continue
                merged = dict(it)
                merged["subcategory"] = str(it.get("category") or "")
                merged["category"] = group
                items.append(merged)
        if group and group not in categories:
            categories.append(group)
        for cat in data.get(extra_categories, []) if extra_categories else []:
            if cat not in categories:
                categories.append(cat)
    return items, categories

def _first_query_value(value: object) -> str:
    if isinstance(value, list):
        return str(value[0]).strip() if value else ""
    if isinstance(value, tuple):
        return str(value[0]).strip() if value else ""
    return str(value or "").strip()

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


_NEWS_TRACKING_PARAMS = {
    "utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content",
    "fbclid", "gclid", "gbraid", "wbraid", "spm", "from", "ref", "share_token",
}


def normalize_news_url(url: str) -> str:
    """Normalize an article URL for cross-source dedupe.

    Drops tracking params, ``www.`` and trailing slashes so the same article
    coming from RSS and from qa-news-hub subscriptions is counted once.
    """
    raw = (url or "").strip()
    if not raw:
        return ""
    try:
        parts = urlparse(raw)
    except ValueError:
        return raw.lower()
    if parts.scheme not in {"http", "https"} or not parts.netloc:
        return raw.lower()
    host = parts.netloc.lower()
    if host.startswith("www."):
        host = host[4:]
    path = (parts.path or "").rstrip("/") or "/"
    query = [
        (k, v)
        for k, v in parse_qsl(parts.query, keep_blank_values=True)
        if k.lower() not in _NEWS_TRACKING_PARAMS
    ]
    query.sort()
    return urlunparse((parts.scheme, host, path, "", urlencode(query), ""))


def qa_news_hub_items(
    articles: list[dict],
    *,
    limit: int = 60,
    source_weight: int = 480,
    region: str = "CN",
) -> list[dict]:
    """Convert qa-news-hub subscription articles into news raw items.

    qa-news-hub stores full article bodies (its data.json is ~180 MB), so only
    the fields needed by the digest are copied here: title, link, summary,
    cover, source and timestamps. Pure function: no network, no Streamlit.
    """
    out: list[dict] = []
    seen: set[str] = set()
    for article in articles or []:
        if not isinstance(article, dict):
            continue
        title = _strip_html(str(article.get("title") or "")).strip()
        link = str(article.get("source_url") or "").strip()
        if not title or not link:
            continue
        key = normalize_news_url(link)
        if not key or key in seen:
            continue
        seen.add(key)
        raw_time = str(article.get("published_at") or article.get("created_at") or "")
        dt = _parse_news_time(raw_time)
        source = str(article.get("source_name") or "QA资讯库").strip()
        out.append(
            {
                "title": title,
                "link": link,
                "image": str(article.get("cover_image") or "").strip(),
                "source": source,
                "tier": "A",
                "source_weight": int(source_weight),
                "region": region.upper(),
                "published_at": _format_news_time(dt),
                "summary": _truncate(_strip_html(str(article.get("summary") or "")), 300),
                "timestamp": dt.timestamp() if dt else 0.0,
                "source_type": "subscription",
            }
        )
        if len(out) >= max(1, int(limit)):
            break
    return out


NEWS_CATEGORIES = ["全部", "大模型", "产品功能", "行业动态", "研究论文", "开源工具"]
_NEWS_CAT_RULES = (
    ("大模型", ("大模型", "模型发布", "gpt", "claude", "gemini", "llama", "qwen", "deepseek", "kimi",
                "参数", "上下文", "多模态", "推理模型", "foundation model", "llm")),
    ("研究论文", ("论文", "研究", "arxiv", "benchmark", "实验", "abstract", "数据集", "paper", "study")),
    ("开源工具", ("开源", "github", "框架", "sdk", "代码库", "工具链", "open source", "cli")),
    ("产品功能", ("上线", "功能", "更新", "新版", "推出", "支持", "集成", "升级", "插件")),
    ("行业动态", ("融资", "收购", "合作", "财报", "市场", "投资", "估值", "裁员", "政策", "营收", "股价")),
)


def news_category(ev: dict) -> str:
    """Classify one news event into a digest column; defaults to 行业动态."""
    blob = f"{ev.get('title', '')} {ev.get('summary', '')}".lower()
    for name, keywords in _NEWS_CAT_RULES:
        if any(k in blob for k in keywords):
            return name
    return "行业动态"


def news_page_window(current: int, total_pages: int, edge: int = 2) -> list[int | str]:
    """Page numbers around ``current`` with a single ellipsis for long ranges.

    Always keeps the first and last page reachable, e.g. for page 1 of 3438:
    ``[1, 2, 3, 4, 5, '…', 3438]``. Pure and deterministic so both the UI and
    unit tests agree on the pager shape.
    """
    total = max(1, int(total_pages))
    cur = min(max(1, int(current)), total)
    if total <= 7:
        return list(range(1, total + 1))
    pages = {1, total, cur}
    pages.update(range(max(1, cur - edge), min(total, cur + edge) + 1))
    if cur <= edge + 1:
        pages.update(range(1, edge + 4))
    if cur >= total - edge:
        pages.update(range(max(1, total - edge - 2), total + 1))
    ordered = sorted(pages)
    out: list[int | str] = []
    prev = 0
    for page in ordered:
        if prev and page - prev > 1:
            out.append("…")
        out.append(page)
        prev = page
    return out


def news_quota_select(articles: list[dict], per_column: int, classify) -> list[dict]:
    """Seed-time balanced pick: at most ``per_column`` items per news column.

    Round-robin over the input (already newest-first) so every column gets
    fresh items instead of one column eating the whole quota. Deterministic
    and side-effect free, so the CI export and unit tests agree.
    """
    limit = max(0, int(per_column))
    buckets: dict[str, list[dict]] = {}
    for article in articles or []:
        if not isinstance(article, dict):
            continue
        col = str(classify(article))
        buckets.setdefault(col, []).append(article)
    picked: list[dict] = []
    for col in sorted(buckets):
        picked.extend(buckets[col][:limit])
    return picked


def dedupe_news_items(items: list[dict]) -> list[dict]:
    """Drop cross-source duplicates by normalized URL, then by compact title."""
    out: list[dict] = []
    seen_urls: set[str] = set()
    seen_titles: set[str] = set()
    for item in items or []:
        if not isinstance(item, dict):
            continue
        url_key = normalize_news_url(str(item.get("link") or ""))
        title_key = re.sub(r"[^\w\u4e00-\u9fff]+", "", str(item.get("title") or "").lower())
        if url_key and url_key in seen_urls:
            continue
        if title_key and title_key in seen_titles:
            continue
        if url_key:
            seen_urls.add(url_key)
        if title_key:
            seen_titles.add(title_key)
        out.append(item)
    return out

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

def _jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    inter = len(a & b)
    union = len(a | b)
    return inter / union if union else 0.0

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

def _verdict(score: int) -> str:
    if score >= 78:
        return "推荐"
    if score >= 60:
        return "备选"
    return "不推荐"



# --- 平替雷达（alternatives radar）------------------------------------
# curated 平替关系：每条 target 指向若干开源/免费 substitutes。
# 纯函数供 Streamlit 与静态端共用同一套过滤口径；静态端在 app.js 里
# 有同构实现，测试用共享断言锁住两端一致性。

def normalized_alternatives(data: dict) -> list[dict]:
    """Return well-formed alternative groups, tolerating missing/legacy data."""
    groups = []
    for alt in data.get("alternatives", []) or []:
        if not isinstance(alt, dict):
            continue
        target = alt.get("target")
        subs = alt.get("substitutes")
        if not isinstance(target, dict) or not str(target.get("name") or "").strip():
            continue
        if not isinstance(subs, list) or not subs:
            continue
        clean_subs = [
            {"id": str(s.get("id") or ""), "name": str(s.get("name") or ""),
             "category": str(s.get("category") or "")}
            for s in subs if isinstance(s, dict) and str(s.get("name") or "").strip()
        ]
        if not clean_subs:
            continue
        groups.append({
            "target": {
                "id": str(target.get("id") or ""),
                "name": str(target.get("name") or ""),
                "category": str(target.get("category") or ""),
            },
            "category": str(alt.get("category") or ""),
            "substitutes": clean_subs,
            "reason": str(alt.get("reason") or ""),
        })
    return groups


def _alternative_blob(group: dict) -> str:
    parts = [group["target"]["name"], group["target"]["category"], group["category"], group["reason"]]
    parts.extend(s["name"] for s in group["substitutes"])
    parts.extend(s["category"] for s in group["substitutes"])
    return " ".join(parts).lower()


def filter_alternatives(groups: list[dict], keyword: str = "", category: str = "") -> list[dict]:
    """Filter groups by keyword (matches target OR substitute) and category."""
    kw = str(keyword or "").strip().lower()
    cat = str(category or "").strip()
    out = []
    for g in groups:
        if cat and cat != "全部" and g["category"] != cat and g["target"]["category"] != cat:
            continue
        if kw and kw not in _alternative_blob(g) and not any(contains_term(s["name"], kw) for s in g["substitutes"]):
            continue
        out.append(g)
    return out


def alternative_categories(groups: list[dict]) -> list[str]:
    """Stable category list in first-seen order for the filter chips."""
    seen: list[str] = []
    for g in groups:
        cat = g["category"]
        if cat and cat not in seen:
            seen.append(cat)
    return seen


def reverse_alternatives(groups: list[dict], tool_name: str) -> list[dict]:
    """Given a tool name, return groups where it is a recommended substitute."""
    name = str(tool_name or "").strip().lower()
    if not name:
        return []
    return [g for g in groups if any(s["name"].lower() == name for s in g["substitutes"])]


# --- 导出：对比表 Markdown（双端同构）------------------------------------
# 用户勾选横向对比后经常要「发给同事 / 留档」，但对比表只能看不能带走。
# 这个函数把渲染用的表格数据转成可复制的 Markdown，纯字符串处理，
# Streamlit 端用 st.download_button、静态端用 downloadText 复用同一口径。

def _md_cell(value) -> str:
    """Escape a cell value for a GFM table cell."""
    text = str(value if value is not None else "").strip()
    # Escape backslashes first, otherwise escaping pipes would itself be
    # ambiguous for values that already contain a backslash.
    text = text.replace("\\", "\\\\").replace("|", "\\|")
    text = text.replace("\r\n", " ").replace("\n", " ").replace("\r", " ")
    return text or "待补充"


def comparison_markdown(headers: list, rows: list, title: str = "工具横向对比", note: str = "") -> str:
    """Build a GFM Markdown table from comparison data.

    headers: column titles after the first (dimension) column, e.g. tool names.
    rows: list of rows, each row is [dimension_name, value_for_header_0, ...].
    """
    headers = [str(h or "").strip() or f"项{i + 1}" for i, h in enumerate(headers or [])]
    lines = [f"# {title}", ""]
    if note:
        lines.extend([note, ""])
    if not headers or not rows:
        lines.append("（暂无对比数据）")
        return "\n".join(lines) + "\n"
    head = "| 对比维度 | " + " | ".join(_md_cell(h) for h in headers) + " |"
    sep = "| --- | " + " | ".join("---" for _ in headers) + " |"
    lines.extend([head, sep])
    for row in rows:
        if not isinstance(row, (list, tuple)):
            continue
        dim = _md_cell(row[0] if row else "")
        cells = [_md_cell(row[i + 1] if i + 1 < len(row) else "") for i in range(len(headers))]
        lines.append("| " + dim + " | " + " | ".join(cells) + " |")
    lines.extend([
        "",
        "---",
        "数据来源：aitool-remix（https://github.com/LUCAS-LYX025/aitool-remix）。",
        "对比字段由人工整理、仅供参考，实际能力请以各产品官网为准。",
    ])
    return "\n".join(lines) + "\n"


def snapshot_date_text(checked_at: str) -> str:
    """Turn an ISO timestamp into a display date (YYYY-MM-DD); '' if invalid."""
    text = str(checked_at or "").strip()
    if not text:
        return ""
    # ISO 8601: 2026-12-08T08:47:46Z -> 2026-12-08
    head = text.split("T", 1)[0].split(" ", 1)[0]
    parts = head.split("-")
    if len(parts) == 3 and all(p.isdigit() for p in parts):
        return f"{parts[0]}-{parts[1]}-{parts[2]}"
    return ""


# --- 场景配方：角色筛选 + 执行进度（双端同构）-----------------------------
# 配方的验收清单本质上是「可勾选的执行进度」，但此前两端都只是静态展示，
# 用户无法跟着做完、也无法按角色快速定位。以下纯函数把过滤与进度口径
# 收敛到一处：Python 端 AppTest 可直接断言，静态端在 app.js 写同构实现。

def recipe_roles(recipes: list[dict]) -> list[str]:
    """Stable, de-duplicated role list in first-seen order for filter chips."""
    seen: list[str] = []
    for recipe in recipes or []:
        if not isinstance(recipe, dict):
            continue
        for role in recipe.get("roles", []) or []:
            role = str(role).strip()
            if role and role not in seen:
                seen.append(role)
    return seen


def filter_recipes(
    recipes: list[dict], keyword: str = "", category: str = "", role: str = ""
) -> list[dict]:
    """Filter recipes by keyword (scene/pain/tags/tools/roles), category and role."""
    kw = str(keyword or "").strip().lower()
    cat = str(category or "").strip()
    wanted_role = str(role or "").strip()
    out = []
    for recipe in recipes or []:
        if not isinstance(recipe, dict):
            continue
        if cat and cat != "全部" and str(recipe.get("category", "")) != cat:
            continue
        roles = [str(x) for x in (recipe.get("roles", []) or [])]
        if wanted_role and wanted_role != "全部" and wanted_role not in roles:
            continue
        if kw:
            blob = " ".join(
                [str(recipe.get("scene", "")), str(recipe.get("pain", "")),
                 str(recipe.get("category", "")), " ".join(map(str, recipe.get("tags", []) or [])),
                 " ".join(map(str, recipe.get("tools", []) or [])), " ".join(roles)]
            ).lower()
            if kw not in blob:
                continue
        out.append(recipe)
    return out


def recipe_progress(recipe: dict, done: object) -> dict:
    """Summarize checklist completion. `done` maps id -> {index: bool} (or list of bool).

    Returns {'done': int, 'total': int, 'percent': int 0-100}. Robust to
    legacy/missing state so a stale localStorage entry never breaks rendering.
    """
    checklist = (recipe or {}).get("checklist", []) or []
    total = len(checklist)
    ident = str((recipe or {}).get("id", ""))
    marks = (done or {}).get(ident, {}) if isinstance(done, dict) else {}
    completed = 0
    for i in range(total):
        if isinstance(marks, dict):
            value = marks.get(str(i), marks.get(i, False))
        elif isinstance(marks, list):
            value = i < len(marks) and marks[i]
        else:
            value = False
        if value:
            completed += 1
    percent = int(completed * 100 / total) if total else 0
    return {"done": completed, "total": total, "percent": percent}


# --- 每日发现 + 学习路径（双端同构）----------------------------------------
# 每日发现用日期字符串作种子做确定性挑选：同一天所有人看到同一批结果，
# 可分享、可复现；不依赖后端，也不读取实时状态。

def daily_picks(items: list[dict], date_str: str, count: int = 3) -> list[dict]:
    """Deterministically pick `count` items from `items` keyed by a date string.

    Same (items, date, count) always yields the same picks, so a "today's
    discovery" is shareable and stable across reloads. Robust to empty input.
    """
    valid = [it for it in (items or []) if isinstance(it, dict) and it.get("name")]
    if not valid or count <= 0:
        return []
    seed = 0
    for ch in str(date_str or ""):
        seed = (seed * 31 + ord(ch)) & 0xFFFFFFFF
    n = min(count, len(valid))
    if n == len(valid):
        return list(valid[:n])
    # 用种子做步长，线性同余取模映射，保证不重复且确定。
    step = (seed % (len(valid) - 1)) + 1
    start = seed % len(valid)
    picked = []
    seen = set()
    i = start
    while len(picked) < n and len(seen) < len(valid):
        if i not in seen:
            seen.add(i)
            picked.append(valid[i])
        i = (i + step) % len(valid)
    return picked


def normalized_learning_paths(data: dict) -> list[dict]:
    """Return well-formed learning paths, tolerating missing/legacy data."""
    out = []
    for path in data.get("learningPaths", []) or []:
        if not isinstance(path, dict):
            continue
        title = str(path.get("title") or "").strip()
        steps = path.get("steps")
        if not title or not isinstance(steps, list) or not steps:
            continue
        clean_steps = []
        for step in steps:
            if not isinstance(step, dict):
                continue
            label = str(step.get("label") or "").strip()
            name = str(step.get("name") or "").strip()
            if not (label or name):
                continue
            clean_steps.append({
                "label": label or name,
                "name": name,
                "id": str(step.get("id") or ""),
                "url": str(step.get("url") or ""),
                "kind": str(step.get("kind") or "tool"),
            })
        if not clean_steps:
            continue
        roles = path.get("roles", []) or []
        out.append({
            "id": str(path.get("id") or ""),
            "title": title,
            "roles": [str(r) for r in roles] if isinstance(roles, list) else [str(roles)],
            "summary": str(path.get("desc") or path.get("summary") or ""),
            "steps": clean_steps,
        })
    return out


# --- 决策方案对比回放（双端同构）--------------------------------------------
# 工作台里可能存了多份「决策记录」（约束/权重/排名各不同）。用户想并列看
# 「这几份方案到底选了谁、权重怎么设的」，而不是逐个点开。以下纯函数把
# 多条记录转成一张对比表，缺字段容错，双端共用口径。

_DECISION_AXIS_LABELS = {
    "price": "价格", "openSource": "开源", "api": "API/SDK",
    "chinese": "中文", "scenario": "场景", "maintenance": "维护",
}


def decision_replay_table(records: list[dict]) -> str:
    """Build a GFM table comparing saved decision records side by side.

    Each record: {'name': str, 'decision': {...}}. Returns '' when fewer than
    two usable records, so the caller can hide the section entirely.
    """
    usable = []
    for rec in records or []:
        if not isinstance(rec, dict):
            continue
        decision = rec.get("decision")
        if not isinstance(decision, dict):
            continue
        usable.append((str(rec.get("name") or "未命名方案"), decision))
    if len(usable) < 2:
        return ""

    def top_line(dec: dict) -> str:
        ranking = dec.get("ranking", []) or []
        if not ranking or not isinstance(ranking, list):
            return "（无排名）"
        first = ranking[0]
        if not isinstance(first, dict):
            return "（无排名）"
        name = str(first.get("name") or "")
        score = first.get("score")
        return f"{name}（{score} 分）" if score is not None else name

    def constraint_line(dec: dict) -> str:
        labels = [("open", "开源"), ("api", "API/SDK"), ("chinese", "中文"),
                  ("free", "免费"), ("private", "私有部署")]
        active = [label for key, label in labels if dec.get(key)]
        return "、".join(active) if active else "无"

    def weight_line(dec: dict) -> str:
        weights = dec.get("weights", {}) or {}
        parts = []
        for key, label in _DECISION_AXIS_LABELS.items():
            if key in weights:
                parts.append(f"{label}{weights[key]}")
        return "、".join(parts) if parts else "未设置"

    headers = [name for name, _ in usable]
    lines = [
        "| 对比项 | " + " | ".join(_md_cell(h) for h in headers) + " |",
        "| --- | " + " | ".join("---" for _ in headers) + " |",
    ]
    dims = [
        ("解决场景", lambda d: str(d.get("task") or "").strip() or "（未填写）"),
        ("硬约束", constraint_line),
        ("权重设置", weight_line),
        ("首选方案", top_line),
    ]
    for label, fn in dims:
        cells = [_md_cell(fn(d)) for _, d in usable]
        lines.append("| " + label + " | " + " | ".join(cells) + " |")
    return "\n".join(lines) + "\n"


# --- 价格 / 许可徽标（双端同构）---------------------------------------------
# compare.price / compare.openSource 是人工整理且「仅供参考」的字段；这里只
# 把它们原样映射成可展示的只读徽标，不做任何能力推断，也不编造免费额度。

# 价格字段的口语写法归一成短标签：
# - 「免费+付费」是 Freemium，独立成「免费增值」（单独配色，不误导成全免费）；
# - 「免费/开源」把开源语义让给 openSource 徽标，避免出现「免费/开源」+「开源」双重表达。
_PRICE_LABELS = {"免费+付费": "免费增值", "免费/开源": "免费"}
_PRICE_UNKNOWN = ("未知", "未核实", "不适用")


def price_license_badges(item: dict) -> list[dict]:
    """Return read-only price/license badges from compare fields.

    Each badge: {'text': str, 'tone': 'free'|'mix'|'paid'|'open'|'closed'|'na'}.
    Unknown/missing values produce **no badge at all**: 未收录不是一条信息，
    不该在每张卡上占一个灰标签。绝不推断或编造免费额度。
    """
    compare = (item or {}).get("compare", {}) or {}
    if not isinstance(compare, dict):
        compare = {}
    badges: list[dict] = []
    price = str(compare.get("price") or "").strip()
    if price and not any(x in price for x in _PRICE_UNKNOWN):
        label = _PRICE_LABELS.get(price, price)
        if label == "免费增值":
            tone = "mix"
        elif "免费" in label:
            tone = "free"
        elif "付费" in label or "订阅" in label:
            tone = "paid"
        else:
            tone = "na"
        badges.append({"text": label, "tone": tone})
    opensource = str(compare.get("openSource") or "").strip()
    if opensource and not any(x in opensource for x in _PRICE_UNKNOWN):
        if opensource == "是":
            badges.append({"text": "开源", "tone": "open"})
        elif opensource == "部分":
            badges.append({"text": "部分开源", "tone": "open"})
        elif opensource == "否":
            badges.append({"text": "闭源", "tone": "closed"})
    return badges
