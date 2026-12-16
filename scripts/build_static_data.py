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
# #195: 顶栏两个工具栏目合并——「AI资源库」= 场景化的 AI 工具 + 提示词/模型/MCP/Skill，
# 「技术资源库」= 软件测试工具 + 学习网站 + 与 AI 无关的开发工具与数据文档。
STATIC_TABS = [
    # #240: 静态站自己渲染快报（news.js 由 scripts/build_static_news.py 生成），
    # 不再外链到 Streamlit 专页——那个域名国内被污染，外链等于断了。
    "🚀 前线快报",
    "AI资源库",
    "技术资源库",
    "开源项目探索",
    "方案中心",
    "我的工作台",
    "关于我们",
]
# #OSS: 开源项目探索是独立图文 tab，数据不并入 ITEM_KEYS（避免污染站点总计数），
# 单独随静态载荷下发。
OSS_KEYS = ["ossProjects", "ossCategories"]

ITEM_KEYS = ["aiTools", "aiResources", "techResources", "testTools", "learningSites",
             "devResources", "archResources", "opsResources",
             "embeddedResources", "securityResources", "dataAiResources", "mobileNetworkResources"]
CATEGORY_KEYS = ["aiCategories", "resourceCategories", "techCategories", "testCategories",
                 "learningSitesCategories", "techGroups", "devCategories", "archCategories", "opsCategories",
                 "embCategories", "secCategories", "daiCategories", "mnCategories"]
ICON_SUFFIXES = {".png", ".ico", ".svg", ".jpg", ".jpeg", ".gif", ".webp"}


def brotli_compress(raw: bytes) -> bytes | None:
    """Compress with the optional python module, else fall back to Node's zlib.

    Without the fallback a machine lacking `brotli` silently leaves an old
    .js.br behind while data.js moves on (#112 follow-up).
    """
    if _brotli is not None:
        return _brotli.compress(raw, quality=11)
    import subprocess

    script = (
        "const z=require('zlib'),f=require('fs');"
        "process.stdout.write(z.brotliCompressSync(f.readFileSync(0),"
        "{params:{[z.constants.BROTLI_PARAM_QUALITY]:11}}));"
    )
    try:
        proc = subprocess.run(
            ["node", "-e", script], input=raw, capture_output=True, check=True
        )
        return proc.stdout
    except (OSError, subprocess.CalledProcessError):
        return None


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
        # #156: hero 搜索区「分组标签 + 组内搜索目标」和站点数据同源。
        "searchGroups": data.get("searchGroups", []),
    }
    for key in ITEM_KEYS:
        payload[key] = data.get(key, [])
    for key in CATEGORY_KEYS:
        payload[key] = data.get(key, [])
    for key in OSS_KEYS:
        payload[key] = data.get(key, [])
    # 键名沿用栏目改名前的 announcement（栏目「公告」→「关于我们」），
    # 保持 data.json / data.js / ?ann= 深链三处共用同一标识。
    payload["announcement"] = data.get("announcement", {})
    payload["recipes"] = data.get("recipes", [])
    # #200: 平替雷达（商业工具 → 开源/免费替代）与 Streamlit 端同源。
    payload["alternatives"] = data.get("alternatives", [])
    payload["learningPaths"] = data.get("learningPaths", [])
    # #128: the toolkit tab is static content, so the static build renders the
    # same copy as the Streamlit app instead of dropping the tab entirely.
    payload["toolset"] = data.get("toolset", {})
    # #118: single source of truth for tab -> data-key routing. Both the
    # Streamlit section_payload and the static getTabPayload derive from this.
    payload["tabSources"] = data.get("tabSources", {})
    # #154: 侧栏子分类树需要这份配置
    payload["categorySubs"] = data.get("categorySubs", {})
    # #188: 热点 Skill 搬进 AI工具 热门看板；静态端用同一份种子数据渲染，
    # 定时拉取仍只在 Streamlit 端做（静态站没有服务端）。
    payload["skillHotspots"] = data.get("skillHotspots", [])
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
    br_bytes = brotli_compress(raw)
    if br_bytes is not None:
        DATA_JS.with_suffix(".js.br").write_bytes(br_bytes)
        line += f" brotli -> {len(br_bytes)//1024}KB."
    print(line)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
