#!/usr/bin/env python3
"""Export qa-news-hub subscription articles as a compact news seed.

qa-news-hub (https://github.com/LUCAS-LYX025/qa-news-hub) keeps its full text
in a ~180 MB data.json. This script only pulls the newest articles collected
by its subscriptions through the local API and stores the small fields the
前线快报 needs. The output is committed as ``qa_news_hub_seed.json`` so
Streamlit Cloud can enrich the digest without reaching a developer's laptop.

Two modes share one file:
  * bootstrap --: ``--per-column 180`` picks a balanced starter set (about
    150-200 items in each of the five news columns).
  * daily top-up: the default merges the newest API page into the existing
    seed, de-duplicated by normalized URL, so items accumulate instead of
    being overwritten by the last run.

Usage:
    python3 scripts/fetch_qa_news_hub.py --per-column 180 --limit 3000
    python3 scripts/fetch_qa_news_hub.py --limit 400
    python3 scripts/fetch_qa_news_hub.py --base-url http://localhost:5173/api/v1/qa-news --limit 80
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core.pure import news_category, news_quota_select, normalize_news_url  # noqa: E402

DEFAULT_API = "http://localhost:5173/api/v1/qa-news"
PAGE_SIZE = 200
_KEEP_FIELDS = (
    "id", "title", "source_url", "source_name", "published_at",
    "created_at", "summary", "cover_image", "via_subscription", "quality_score",
)


def compact_article(item: dict) -> dict:
    """Keep only digest fields; qa-news-hub articles carry full HTML bodies."""
    out = {key: item.get(key) for key in _KEEP_FIELDS}
    summary = str(out.get("summary") or "")
    if len(summary) > 360:
        out["summary"] = summary[:359].rstrip() + "…"
    return out


def fetch_articles(base_url: str, limit: int, timeout: float) -> list[dict]:
    """Fetch newest articles that came from a qa-news-hub subscription."""
    articles: list[dict] = []
    page = 1
    while len(articles) < limit and page <= 20:
        url = f"{base_url.rstrip('/')}/articles?" + urlencode(
            {"page": page, "page_size": PAGE_SIZE, "sort": "latest"}
        )
        req = Request(url, headers={"User-Agent": "Mozilla/5.0"})
        try:
            with urlopen(req, timeout=timeout) as resp:
                payload = json.loads(resp.read().decode("utf-8", errors="ignore"))
        except Exception as exc:  # noqa: BLE001 - soft failure, keep what we have
            print(f"fetch page {page} failed: {type(exc).__name__}", file=sys.stderr)
            break
        entity = payload.get("entity") if isinstance(payload, dict) else None
        items = entity.get("items") if isinstance(entity, dict) else None
        if not isinstance(items, list) or not items:
            break
        articles.extend(
            compact_article(item) for item in items
            if isinstance(item, dict) and str(item.get("via_subscription") or "").strip()
        )
        if len(items) < PAGE_SIZE:
            break
        page += 1
    return articles[:limit]


def merge_articles(existing: list[dict], fresh: list[dict]) -> list[dict]:
    """Accumulate top-up items over the existing seed, de-duplicated by URL.

    Fresh articles come first so a title/cover correction in qa-news-hub wins;
    anything already in the seed is kept once by its normalized URL.
    """
    out: list[dict] = []
    seen: set[str] = set()
    for article in list(fresh) + list(existing):
        if not isinstance(article, dict):
            continue
        url_key = normalize_news_url(str(article.get("source_url") or ""))
        if not url_key or url_key in seen:
            continue
        seen.add(url_key)
        out.append(article)
    return out


def read_existing(path: Path) -> list[dict]:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    articles = raw.get("articles") if isinstance(raw, dict) else raw
    return [x for x in articles if isinstance(x, dict)] if isinstance(articles, list) else []


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--base-url", default=os.environ.get("QA_NEWS_HUB_API_URL") or DEFAULT_API)
    ap.add_argument("--out", default="qa_news_hub_seed.json")
    ap.add_argument("--limit", type=int, default=600)
    ap.add_argument("--timeout", type=float, default=8.0)
    ap.add_argument("--per-column", type=int, default=0,
                    help="Bootstrap mode: cap items per news column (0 = unlimited).")
    ap.add_argument("--no-accumulate", action="store_true",
                    help="Ignore the existing seed file (default: merge into it).")
    args = ap.parse_args()

    out = ROOT / args.out
    fresh = fetch_articles(args.base_url, args.limit, args.timeout)
    if args.per_column > 0:
        articles = news_quota_select(fresh, args.per_column, news_category)
    elif args.no_accumulate:
        articles = fresh
    else:
        articles = merge_articles(read_existing(out), fresh)
    payload = {
        "updated_ts": int(datetime.now(timezone.utc).timestamp()),
        "source": args.base_url,
        "articles": articles,
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {out.relative_to(ROOT)}: {len(articles)} subscription articles")
    return 0 if articles else 1


if __name__ == "__main__":
    raise SystemExit(main())
