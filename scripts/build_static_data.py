"""Generate the static build's data.js from the canonical data.json.

The static frontend used to be a hand-maintained snapshot and silently drifted
37 entries behind the Streamlit app. This script makes data.json the single
source of truth.

Usage:
    python3 scripts/build_static_data.py            # regenerate data.js
    python3 scripts/build_static_data.py --check    # fail if data.js is stale
"""

from __future__ import annotations

import argparse
import gzip
import json
import sys
from pathlib import Path

try:  # brotli is optional; gzip is always available.
    import brotli as _brotli
except ImportError:  # pragma: no cover - depends on host packages
    _brotli = None

ROOT = Path(__file__).resolve().parent.parent
DATA_JSON = ROOT / "data.json"
DATA_JS = ROOT / "data.js"
ICON_DIR = ROOT / "icons"
OVERRIDES = ICON_DIR / "name_overrides.json"

# Tabs the static frontend can actually render (see getTabPayload in app.js).
STATIC_TABS = [
    "AI工具",
    "Prompt",
    "Skill",
    "MCP",
    "OpenClaw",
    "软件测试工具",
    "软件测试学习网站",
    "测试工程师常用工具集",
    "场景配方",
    "选型决策器",
    "我的工作台",
    "公告",
]

ITEM_KEYS = ["aiTools", "prompts", "skills", "mcps", "testTools", "learningSites", "openClaw"]
CATEGORY_KEYS = ["aiCategories", "promptCategories", "skillCategories", "mcpCategories", "testCategories", "openClawCategories", "learningSitesCategories"]
ICON_SUFFIXES = {".png", ".ico", ".svg", ".jpg", ".jpeg", ".gif", ".webp"}


def icon_files() -> dict[str, str]:
    """stem -> path relative to the static site root."""
    if not ICON_DIR.is_dir():
        return {}
    return {
        p.stem.lower(): f"icons/{p.name}"
        for p in sorted(ICON_DIR.iterdir())
        if p.is_file() and p.suffix.lower() in ICON_SUFFIXES
    }


def build_payload() -> dict:
    data = json.loads(DATA_JSON.read_text(encoding="utf-8"))
    by_stem = icon_files()

    overrides: dict[str, str] = {}
    if OVERRIDES.exists():
        raw = json.loads(OVERRIDES.read_text(encoding="utf-8"))
        for name, stem in raw.items():
            path = by_stem.get(str(stem).strip().lower())
            if path:
                overrides[str(name)] = path

    payload = {
        "siteMeta": data.get("siteMeta", {}),
        "tabs": [t for t in STATIC_TABS if t in data.get("tabs", [])],
        "aiUpcomingEvents": data.get("aiUpcomingEvents", []),
    }
    for key in ITEM_KEYS:
        payload[key] = data.get(key, [])
    for key in CATEGORY_KEYS:
        payload[key] = data.get(key, [])
    payload["announcement"] = data.get("announcement", {})
    payload["recipes"] = data.get("recipes", [])
    # #128: the toolkit tab is static content, so the static build renders the
    # same copy as the Streamlit app instead of dropping the tab entirely.
    payload["toolset"] = data.get("toolset", {})
    # #118: single source of truth for tab -> data-key routing. Both the
    # Streamlit section_payload and the static getTabPayload derive from this.
    payload["tabSources"] = data.get("tabSources", {})
    payload["iconOverrides"] = overrides
    payload["iconByStem"] = by_stem
    return payload


def render(payload: dict) -> str:
    return "window.APP_DATA = " + json.dumps(payload, ensure_ascii=False, indent=2) + ";\n"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true", help="only verify, do not write")
    args = parser.parse_args()

    expected = render(build_payload())
    if args.check:
        actual = DATA_JS.read_text(encoding="utf-8") if DATA_JS.exists() else ""
        if actual != expected:
            print("STALE: data.js does not match data.json / icons/.", file=sys.stderr)
            print("Run: python3 scripts/build_static_data.py", file=sys.stderr)
            return 1
        print("OK: data.js is in sync with data.json / icons/.")
        return 0

    DATA_JS.write_text(expected, encoding="utf-8")
    payload = build_payload()
    total = sum(len(payload[k]) for k in ITEM_KEYS)
    raw = expected.encode("utf-8")

    # #112: ship precompressed copies so hosts that don't compress on-the-fly
    # can serve them directly. Text compresses ~70-80%, cutting the 559KB
    # data.js transfer to ~100KB. See DEPLOY.md for server config.
    gz_bytes = gzip.compress(raw, compresslevel=9)
    DATA_JS.with_suffix(".js.gz").write_bytes(gz_bytes)
    line = (f"Wrote {DATA_JS.relative_to(ROOT)}: {total} entries, "
            f"{len(payload['iconOverrides'])} name overrides, "
            f"{len(payload['iconByStem'])} icon files. "
            f"gzip {len(raw)//1024}KB -> {len(gz_bytes)//1024}KB "
            f"({100 - len(gz_bytes)*100//len(raw)}% smaller).")
    if _brotli is not None:
        br_bytes = _brotli.compress(raw, quality=11)
        DATA_JS.with_suffix(".js.br").write_bytes(br_bytes)
        line += f" brotli -> {len(br_bytes)//1024}KB."
    print(line)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
