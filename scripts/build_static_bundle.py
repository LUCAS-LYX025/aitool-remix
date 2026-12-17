"""Stage the static bundle (the files the static site actually serves).

背景：静态站的数据、样式、图标分散在多个目录里，Pages 工作流和云托管各拷一份，
很容易漏（#241：漏了 `icons/`，国内版整片卡片变成字母占位块）。这里把「静态产物
到底包含什么」收敛成一份清单，两边都按它打包。

Usage:
    python3 scripts/build_static_bundle.py                 # 打包到 dist/
    python3 scripts/build_static_bundle.py --out /tmp/x    # 打包到指定目录
"""

from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# 入口与前端资源（顺序无关，缺一个页面就坏一块）。
FILES = [
    "index.html",
    "favicon.ico",
    "cloud.js",
    "app.js",
    "styles.css",
    "data.js",
    "data.js.gz",
    "data.js.br",
    "news.js",
    "sw.js",
    "link-status.json",
    "_headers",
]

# 目录：assets 放品牌 svg / 背景图 / 侧栏图标 css，fonts 是子集化字体，
# icons 是资源站点的本地图标（缺了整片卡片会退化成字母块），static 只取封面。
DIRS = ["assets", "fonts", "icons"]
STATIC_SUBDIRS = ["static/oss-covers"]

# 缺了这些，页面虽然能开但会大面积「缺图」。
REQUIRED = FILES + DIRS + STATIC_SUBDIRS


def build(out: Path) -> list[str]:
    missing = [name for name in REQUIRED if not (ROOT / name).exists()]
    if missing:
        raise SystemExit(f"静态产物缺源文件/目录：{missing}")

    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)

    for name in FILES:
        shutil.copy2(ROOT / name, out / name)
    for name in DIRS:
        shutil.copytree(ROOT / name, out / name)
    for rel in STATIC_SUBDIRS:
        target = out / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(ROOT / rel, target)

    staged = sorted(p.name for p in out.iterdir())
    return staged


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", default=str(ROOT / "dist"), help="输出目录，默认 dist/")
    args = parser.parse_args(argv)

    out = Path(args.out).resolve()
    staged = build(out)
    total = sum(p.stat().st_size for p in out.rglob("*") if p.is_file())
    print(f"静态产物已打包到 {out}")
    print(f"  顶层：{', '.join(staged)}")
    print(f"  文件数：{sum(1 for p in out.rglob('*') if p.is_file())}，体积 {total / 1024 / 1024:.1f} MB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
