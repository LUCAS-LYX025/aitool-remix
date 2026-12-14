#!/usr/bin/env python3
"""Discover candidate tools from public sources without touching data.json.

Every candidate is deduplicated against the current catalogue, verified with
the same liveness probe used by check_links.py, and written to
docs/candidates/YYYY-MM-DD.{md,json}. Optionally a GitHub Issue is opened so a
human can review it. Nothing in this script mutates data.json — automated
discovery must never silently change the shipped catalogue.

Usage:
    python3 scripts/discover_tools.py                 # probe sources, write candidate files
    python3 scripts/discover_tools.py --dry-run       # print the report only
    python3 scripts/discover_tools.py --source github # one source
    python3 scripts/discover_tools.py --create-issue  # also open a GitHub Issue

Requires only the standard library. Set GITHUB_TOKEN in Actions to raise the
GitHub Search API rate limit; without it the public (60 req/h) limit applies.
"""
from __future__ import annotations

import argparse
import html
import json
import os
import re
import sys
import urllib.parse
import urllib.request
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import check_links  # noqa: E402

DATA = ROOT / "data.json"
OUT_DIR = ROOT / "docs" / "candidates"
UA_JSON = dict(check_links.UA, Accept="application/vnd.github+json")
TRACKING = {"utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content", "ref", "gclid", "fbclid"}

# Keyword hints are advisory only: a suggested category never fills the real
# `category` field, it only helps the reviewer triage faster.
CATEGORY_HINTS = (
    (("写作", "文案", "writing", "copy"), "AI写作"),
    (("图像", "绘画", "生图", "image", "diffusion"), "AI图像"),
    (("视频", "video", "剪辑"), "AI视频"),
    (("编程", "代码", "code", "developer", "ide"), "AI编程"),
    (("智能体", "agent", "workflow", "自动化"), "AI智能体"),
    (("搜索", "search", "research"), "AI搜索"),
    (("设计", "design", "ui", "figma"), "AI设计"),
    (("音频", "语音", "audio", "voice", "tts"), "AI音频"),
)


def normalize_name(raw: str) -> str:
    """Fold a product name for duplicate detection (not for display)."""
    text = html.unescape(str(raw or "")).strip().lower()
    text = re.sub(r"[^0-9a-z\u4e00-\u9fff]+", "", text)
    return text


def normalize_url(raw: str) -> str:
    """Strip scheme, www, tracking params and fragment for duplicate detection."""
    text = str(raw or "").strip()
    if not text:
        return ""
    if "://" not in text:
        text = "https://" + text
    try:
        u = urllib.parse.urlparse(text)
    except ValueError:
        return ""
    host = u.netloc.lower().split(":")[0]
    if host.startswith("www."):
        host = host[4:]
    path = re.sub(r"/+$", "", u.path)
    query = urllib.parse.parse_qsl(u.query, keep_blank_values=False)
    query = sorted((k, v) for k, v in query if k.lower() not in TRACKING)
    suffix = "?" + urllib.parse.urlencode(query) if query else ""
    return f"{host}{path}{suffix}"


def existing_index(data: dict) -> tuple[set[str], set[str]]:
    """Names (incl. aliases) and URLs already in the catalogue."""
    names: set[str] = set()
    urls: set[str] = set()
    legacy = ("prompts", "skills", "mcps", "openClaw")
    for key in [*check_links.SECTIONS, "aiResources", "techResources", *legacy]:
        for item in data.get(key) or []:
            if not isinstance(item, dict):
                continue
            for value in [item.get("name"), *(item.get("aliases") or [])]:
                folded = normalize_name(value)
                if folded:
                    names.add(folded)
            folded_url = normalize_url(item.get("url"))
            if folded_url:
                urls.add(folded_url)
    return names, urls


def is_duplicate(candidate: dict, names: set[str], urls: set[str]) -> bool:
    return bool(normalize_name(candidate.get("name")) in names
                or normalize_url(candidate.get("url")) in urls)


def suggest_category(text: str) -> str:
    blob = text.lower()
    for keywords, category in CATEGORY_HINTS:
        if any(k in blob for k in keywords):
            return category
    return ""


def _fetch(url: str, *, json_response: bool = False, timeout: float = 12.0, headers: dict | None = None):
    default_headers = UA_JSON if json_response else check_links.UA
    req = urllib.request.Request(url, headers=headers if headers is not None else default_headers)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read(2_000_000)
    return json.loads(raw) if json_response else raw.decode("utf-8", "ignore")


def github_candidates(limit: int = 15, token: str = "") -> list[dict]:
    """Recently created, fast-growing AI repositories with a homepage."""
    since = (datetime.now(timezone.utc) - timedelta(days=45)).strftime("%Y-%m-%d")
    query = urllib.parse.urlencode({
        "q": f"created:>{since} topic:ai stars:>300",
        "sort": "stars", "order": "desc", "per_page": min(limit, 50),
    })
    headers = dict(UA_JSON)
    if token:
        headers["Authorization"] = f"Bearer {token}"
    repos = _fetch("https://api.github.com/search/repositories?" + query,
                   json_response=True, headers=headers).get("items") or []
    out = []
    for repo in repos:
        homepage = str(repo.get("homepage") or "").strip()
        url = homepage if homepage.startswith(("http://", "https://")) else repo.get("html_url") or ""
        if not url:
            continue
        out.append({
            "name": repo.get("full_name") or repo.get("name") or "",
            "url": url,
            "description": (repo.get("description") or "").strip()[:220],
            "source": "GitHub",
            "source_url": repo.get("html_url") or "",
            "evidence": f"⭐ {repo.get('stargazers_count', 0)} · 新建于 {str(repo.get('created_at', ''))[:10]}",
        })
    return out


def huggingface_candidates(limit: int = 15) -> list[dict]:
    query = urllib.parse.urlencode({"sort": "likes", "direction": "-1", "limit": min(limit, 50)})
    spaces = _fetch("https://huggingface.co/api/spaces?" + query, json_response=True)
    out = []
    for space in spaces if isinstance(spaces, list) else []:
        sid = str(space.get("id") or "")
        if not sid:
            continue
        out.append({
            "name": sid.split("/")[-1],
            "url": f"https://huggingface.co/spaces/{sid}",
            "description": (space.get("cardData") or {}).get("short_description", "")[:220]
                           if isinstance(space.get("cardData"), dict) else "",
            "source": "Hugging Face Spaces",
            "source_url": f"https://huggingface.co/spaces/{sid}",
            "evidence": f"👍 {space.get('likes', 0)}",
        })
    return out


def producthunt_candidates(limit: int = 15) -> list[dict]:
    """Public feed (Atom today, RSS before) — callers treat failures as soft."""
    text = _fetch("https://www.producthunt.com/feed", timeout=12.0)
    blocks = re.findall(r"<(?:entry|item)>(.*?)</(?:entry|item)>", text, re.S | re.I)[:limit]
    out = []
    for block in blocks:
        def value(tag: str) -> str:
            m = re.search(rf"<{tag}[^>]*>(.*?)</{tag}>", block, re.S | re.I)
            return re.sub(r"<[^>]+>", "", html.unescape(m.group(1))).strip() if m else ""

        url = value("link")
        if not url.startswith(("http://", "https://")):
            # Atom uses <link rel="alternate" href="..."/> instead of <link>url</link>.
            m = re.search(r'<link[^>]*rel="alternate"[^>]*href="([^"]+)"', block, re.I)
            if not m:
                m = re.search(r'<link[^>]*href="([^"]+)"[^>]*rel="alternate"', block, re.I)
            url = html.unescape(m.group(1)) if m else ""
        if not url.startswith(("http://", "https://")):
            continue
        out.append({
            "name": value("title"), "url": url,
            "description": (value("description") or value("content") or value("summary"))[:220],
            "source": "Product Hunt", "source_url": url, "evidence": "feed 新收录",
        })
    return out


SOURCE_FUNCS = {
    "github": github_candidates,
    "huggingface": huggingface_candidates,
    "producthunt": producthunt_candidates,
}


def collect(sources: list[str], limit: int, token: str) -> tuple[list[dict], list[str]]:
    candidates: list[dict] = []
    failures: list[str] = []
    for source in sources:
        func = SOURCE_FUNCS.get(source)
        if not func:
            failures.append(f"{source}: 未支持的来源")
            continue
        try:
            items = func(limit=limit, token=token) if source == "github" else func(limit=limit)
            candidates.extend(items)
        except Exception as exc:  # noqa: BLE001 — one dead source must not kill the run
            failures.append(f"{source}: {type(exc).__name__}: {exc}")
    return candidates, failures


def verify(items: list[dict], workers: int = 8, timeout: float = 6.0) -> list[dict]:
    """Attach a liveness status; soft failures stay candidate-worthy."""
    def one(item: dict) -> dict:
        try:
            status, _ = check_links.probe(item["url"], timeout)
        except Exception as exc:  # noqa: BLE001
            status = f"unreachable:{type(exc).__name__}"
        return {**item, "status": status}
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(one, item) for item in items]
        return [f.result() for f in as_completed(futures)]


def render_report(candidates: list[dict], failures: list[str], stats: dict) -> str:
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    lines = [
        f"# 候选工具 · {today}", "",
        "自动生成，仅作人工复核入口；**不会直接写入 `data.json`**。",
        "确认后按 [CONTRIBUTING.md](../CONTRIBUTING.md) 的流程收录：改数据 → 补图标 → 验链接 → 重生成 → 校验。", "",
        "## 拉取摘要", "",
        f"- 拉取 {stats['raw']} 条，去重剔除 {stats['duplicates']} 条，验活异常 {stats['unhealthy']} 条，最终候选 {len(candidates)} 条",
        f"- 来源：{', '.join(stats['sources'])}",
    ]
    if failures:
        lines += ["", "## 失败来源", ""] + [f"- {f}" for f in failures]
    lines += ["", "## 候选清单", "", "| 名称 | 链接 | 描述 | 来源 | 建议分类 | 验活 |", "| --- | --- | --- | --- | --- | --- |"]
    for c in candidates:
        name = str(c.get("name") or "").replace("|", "\\|")[:60]
        url = str(c.get("url") or "").replace("|", "\\|")
        desc = str(c.get("description") or "").replace("|", "\\|").replace("\n", " ")[:110]
        status = str(c.get("status") or "")
        lines.append(f"| {name} | {url} | {desc} | {c.get('source', '')} | {suggest_category(desc)} | {status} |")
    if not candidates:
        lines += ["", "_本轮没有新增候选。_"]
    lines += ["", "## 复核要点", "",
              "- 验活为 `redirect:*` 的条目先确认是不是产品改名，别直接按新域名收录。",
              "- `soft` / `unreachable:*` 可能只是反爬，别据此判定站点已死。",
              "- 建议分类只是关键词提示，最终分类必须在对应 `*Categories` 列表里。",
              "- 描述请用官网原文核对后再写，脚本不生成未经证实的字段。", ""]
    return "\n".join(lines)


def write_outputs(report: str, candidates: list[dict]) -> tuple[Path, Path]:
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    md, js = OUT_DIR / f"{today}.md", OUT_DIR / f"{today}.json"
    md.write_text(report, encoding="utf-8")
    js.write_text(json.dumps(candidates, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return md, js


def create_issue(report: str, repo: str, token: str) -> str:
    """Open a review Issue; returns the HTML URL or a skip reason."""
    if not token:
        return "skipped: GITHUB_TOKEN 未设置"
    if not repo:
        return "skipped: GITHUB_REPOSITORY 未设置"
    title = f"候选工具补充（{datetime.now(timezone.utc).strftime('%Y-%m-%d')}）"
    body = json.dumps({"title": title, "body": report[:60000], "labels": ["data-feedback"]}).encode("utf-8")
    req = urllib.request.Request(
        f"https://api.github.com/repos/{repo}/issues", data=body, method="POST",
        headers=dict(UA_JSON, Authorization=f"Bearer {token}"),
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        return str(json.loads(resp.read()).get("html_url") or "created")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--source", action="append", choices=sorted(SOURCE_FUNCS), help="repeatable; default: all")
    ap.add_argument("--limit", type=int, default=15, help="max candidates per source")
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--dry-run", action="store_true", help="print the report without writing files")
    ap.add_argument("--create-issue", action="store_true")
    args = ap.parse_args()

    sources = args.source or sorted(SOURCE_FUNCS)
    token = os.environ.get("GITHUB_TOKEN", "")
    raw, failures = collect(sources, args.limit, token)
    data = json.loads(DATA.read_text(encoding="utf-8"))
    names, urls = existing_index(data)
    unique = OrderedDict()
    for item in raw:
        if not str(item.get("name") or "").strip() or not str(item.get("url") or "").strip():
            continue
        if is_duplicate(item, names, urls):
            continue
        key = normalize_url(item["url"]) or normalize_name(item["name"])
        if key and key not in unique:
            unique[key] = item
    deduped = list(unique.values())
    checked = verify(deduped, workers=args.workers)
    healthy = [c for c in checked if not str(c.get("status", "")).startswith(("dead:", "hijacked:"))]
    healthy.sort(key=lambda c: (str(c.get("source", "")), str(c.get("name", "")).lower()))
    stats = {
        "raw": len(raw), "duplicates": len(raw) - len(deduped),
        "unhealthy": len(checked) - len(healthy), "sources": sources,
    }
    report = render_report(healthy, failures, stats)
    if args.dry_run:
        print(report)
        return 0
    md, js = write_outputs(report, healthy)
    print(f"Wrote {md} ({len(healthy)} candidates) and {js.name}")
    if args.create_issue:
        print("Issue:", create_issue(report, os.environ.get("GITHUB_REPOSITORY", ""), token))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
