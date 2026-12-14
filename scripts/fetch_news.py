#!/usr/bin/env python3
"""Fetch AI news once in CI and seed the Streamlit news page.

方案 B 下静态站是门面、快报由 Streamlit 专页提供。此脚本复用 app.py 自己的
feed 定义与解析/聚类函数，并把 qa-news-hub 订阅源导出的 `qa_news_hub_seed.json`
合并进同一批事件，每天生成根目录的 `news_seed.json`，让 Cloud 冷启动首屏
不必等十几路 RSS；放在 static/ 之外是为了不破坏 CDN 版本门禁锁定的静态树。
在线时仍按原有 30 分钟节奏实时刷新。

Usage:
    python3 scripts/fetch_news.py
    python3 scripts/fetch_news.py --out path/to/seed.json
"""
from __future__ import annotations

import argparse
import json
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import app  # noqa: E402 — uses the Streamlit module only as a pure-function library


def collect(max_per_feed: int, include_community: bool, timeout: float) -> tuple[list[dict], list[str]]:
    feeds = app._active_news_feeds(include_community)
    items: list[dict] = []
    errors: list[str] = []
    with ThreadPoolExecutor(max_workers=min(app.NEWS_FETCH_MAX_WORKERS, len(feeds))) as pool:
        futures = {pool.submit(app._parse_feed_items, feed, max_per_feed, timeout): feed for feed in feeds}
        for future in as_completed(futures):
            name = str(futures[future].get("name", "未知来源"))
            try:
                items.extend(future.result())
            except Exception as exc:  # noqa: BLE001
                errors.append(f"{name}: {type(exc).__name__}")
    try:
        items.extend(app.load_qa_news_hub_items())
    except Exception as exc:  # noqa: BLE001 - hub seed is optional enrichment
        errors.append(f"qa-news-hub: {type(exc).__name__}")
    items = app.dedupe_news_items(
        sorted(items, key=lambda x: float(x.get("timestamp", 0) or 0), reverse=True)
    )
    return app._build_news_events(items), errors


def render_snapshot(buckets: dict[str, list[dict]], max_per_feed: int = 8) -> dict:
    now = int(datetime.now(timezone.utc).timestamp())
    return {
        key: {"updated_ts": now, "meta": {"max_per_feed": max_per_feed}, "events": events}
        for key, events in buckets.items()
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", default="news_seed.json")
    ap.add_argument("--max-per-feed", type=int, default=8)
    ap.add_argument("--timeout", type=float, default=8.0)
    args = ap.parse_args()

    buckets: dict[str, list[dict]] = {}
    errors: list[str] = []
    for include_community in (False, True):
        events, errs = collect(args.max_per_feed, include_community, args.timeout)
        bucket = "full" if include_community else "quick"
        buckets[bucket] = events
        errors.extend(f"{bucket}: {e}" for e in errs)
    snapshot = render_snapshot(buckets, args.max_per_feed)
    payload = json.dumps(snapshot, ensure_ascii=False, indent=2) + "\n"
    out = ROOT / args.out
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(payload, encoding="utf-8")
    print(f"wrote {out.relative_to(ROOT)}: "
          + ", ".join(f"{k}={len(v['events'])}" for k, v in snapshot.items()))
    if errors:
        print("soft failures:", "; ".join(errors))
    return 0 if any(buckets.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
