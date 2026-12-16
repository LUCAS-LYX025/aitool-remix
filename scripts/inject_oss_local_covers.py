"""Add a `localCover` field to each OSS project that has a bundled cover.

Derives the filename with the same slug rule as fetch_oss_covers.py, and only
sets localCover when the corresponding WebP actually exists in static/oss-covers.
Idempotent: safe to re-run.

Usage:
    python3 scripts/fetch_oss_covers.py   # first download covers
    python3 scripts/inject_oss_covers.py  # then inject localCover into data.json
"""

from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data.json"
COVER_DIR = ROOT / "static" / "oss-covers"


def slug(url: str, fallback: str) -> str:
    m = re.search(r"githubassets\.com/\d+/(.+)", url)
    raw = m.group(1) if m else fallback
    safe = re.sub(r"[^A-Za-z0-9._-]+", "-", raw).strip("-") or fallback
    return safe[:80]


def main() -> None:
    raw = DATA.read_text(encoding="utf-8")
    data = json.loads(raw)
    changed = 0
    for item in data.get("ossProjects", []):
        url = str(item.get("cover") or "").strip()
        if not url.startswith("https://opengraph.githubassets.com/"):
            item.pop("localCover", None)
            continue
        name = slug(url, str(item.get("id") or "cover"))
        webp = COVER_DIR / f"{name}.webp"
        if webp.exists():
            new = f"oss-covers/{name}.webp"
            if item.get("localCover") != new:
                item["localCover"] = new
                changed += 1
        else:
            # No local asset yet: clear any stale field so the remote cover is used.
            item.pop("localCover", None)

    DATA.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"injected localCover into {changed} projects ({len(data.get('ossProjects', []))} total)")


if __name__ == "__main__":
    main()
