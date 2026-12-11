#!/usr/bin/env python3
"""把 app.py 的主 CSS 外置成带内容指纹的静态文件。

每次 Streamlit rerun 原本都要把 ~98 KB 的 <style> 通过 st.markdown 整块重发，
服务端还要用 markdown-it 解析一遍（实测 ~7.7 ms/次）。这里把样式本体写成
static/header.<md5>.css（走 /app/static/ 浏览器缓存），页面只注入一行
@import；CSS 不变时跨 rerun 零重传。用法：

    python3 scripts/build_header_css.py            # 重新生成
    python3 scripts/build_header_css.py --check    # CI 校验是否陈旧
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STATIC_DIR = ROOT / "static"
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def _load_header_css() -> str:
    """执行 app.py 顶层以拿到经过占位符替换后的最终 CSS。"""
    spec = importlib.util.spec_from_file_location("aitool_header_build", ROOT / "app.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module._HEADER_CSS


def _css_body(css: str) -> str:
    """从 <style>...</style> 取出样式本体。

    关键：把 sidebar-icons 的 @import 展开成本文件内容，做成**自包含**样式表。
    CSS 规范要求 @import 必须出现在所有规则之前，而 Streamlit 通过
    `st.markdown` 把 `<style>@import url(header.css)</style>` 注入到页面时，
    header.css 内部再 @import sidebar-icons（二级 @import）在部分部署环境
    （Cloud 代理/CDN）下不会生效，导致 `--side-icon` 未定义、侧栏图标变灰块。
    内联后只剩一层 @import，图标规则与主样式一定同时生效。
    """
    if "<style>" in css and "</style>" in css:
        body = css.split("<style>", 1)[1].split("</style>", 1)[0]
    else:
        body = css

    # 找到 fingerprinted 的 sidebar-icons 文件并展开进 body 首位。
    icons = sorted(STATIC_DIR.glob("sidebar-icons.*.css"))
    if not icons:
        icons = sorted(STATIC_DIR.glob("sidebar-icons.css"))
    if icons:
        icon_css = icons[-1].read_text(encoding="utf-8")
        # 移除 body 里原有的 @import sidebar-icons 那一行，换成文件本体。
        body = re.sub(
            r'@import\s+url\([^)]*sidebar-icons[^)]*\)\s*;',
            icon_css,
            body,
            count=1,
        )
    return body


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true", help="仅检查外置包是否与当前 CSS 一致")
    args = parser.parse_args()

    body = _css_body(_load_header_css())
    digest = hashlib.md5(body.encode("utf-8")).hexdigest()[:8]
    target = STATIC_DIR / f"header.{digest}.css"

    if args.check:
        existing = sorted(STATIC_DIR.glob("header.*.css"))
        ok = (
            existing == [target]
            and target.is_file()
            and target.read_text(encoding="utf-8") == body
        )
        state = "fresh" if ok else "STALE"
        print(f"{state}: expected {target.name}, found {[p.name for p in existing]}")
        return 0 if ok else 1

    for old in STATIC_DIR.glob("header.*.css"):
        old.unlink()
    target.write_text(body, encoding="utf-8")
    print(f"wrote {target.relative_to(ROOT)} ({target.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
