"""Build browser-cacheable assets for the Streamlit app.

Streamlit serves files from ``static/`` at ``/app/static/``. The previous
implementation inlined every icon as a base64 data URI into the HTML of every
script rerun, which cost ~4.5 MB per interaction on the AI-tools tab. This
script produces small thumbnails (and copies SVGs verbatim) so the Streamlit
app can emit short, cacheable URLs instead.

Run from the repository root:

    python scripts/build_static_icons.py
    python scripts/build_static_icons.py --check
"""

from __future__ import annotations

import argparse
import hashlib
import shutil
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
SOURCE_ICONS = ROOT / "icons"
SOURCE_ASSETS = ROOT / "assets"
TARGET = ROOT / "static"
ICON_TARGET = TARGET / "icons"
RASTER_EXTS = {".png", ".ico", ".jpg", ".jpeg", ".webp", ".gif"}
SVG_EXTS = {".svg"}
THUMB_SIZE = (64, 64)
# #198: 品牌 SVG 也是 /app/static/ 资源，改名后必须像图标 CSS 一样带内容指纹，
# 否则 CDN 会一直吐旧字（线上「AI工具集」迟迟不变就是这个原因）。
BRAND_SVGS = ("logo-remix.svg", "sidebar-logo.svg", "sidebar-logo-dark.svg")


def build() -> tuple[int, int]:
    ICON_TARGET.mkdir(parents=True, exist_ok=True)
    copied = 0
    skipped = 0

    # Deterministic order; mirrors load_local_icon_paths()'s setdefault stem
    # collision behaviour by keeping the first file seen for a lowercase stem.
    seen: set[str] = set()
    for path in sorted(SOURCE_ICONS.iterdir(), key=lambda p: p.name.lower()):
        if not path.is_file() or path.suffix.lower() not in RASTER_EXTS | SVG_EXTS:
            continue
        stem = path.stem.lower()
        if stem in seen:
            skipped += 1
            continue
        seen.add(stem)

        out = ICON_TARGET / f"{stem}.svg" if path.suffix.lower() in SVG_EXTS else ICON_TARGET / f"{stem}.webp"
        if path.suffix.lower() in SVG_EXTS:
            if not out.exists() or out.stat().st_size != path.stat().st_size:
                shutil.copyfile(path, out)
        else:
            with Image.open(path) as image:
                image.thumbnail(THUMB_SIZE, Image.Resampling.LANCZOS)
                rgba = image.convert("RGBA")
                rgba.save(out, format="WEBP", quality=82, method=6)
        copied += 1

    # Hero backgrounds, sidebar logos/icons stylesheet and the QA Toolkit logo
    # are served from the same cacheable directory.
    if SOURCE_ASSETS.exists():
        for path in sorted(SOURCE_ASSETS.iterdir()):
            if path.is_file():
                shutil.copyfile(path, TARGET / path.name)

    # The sidebar icon rules are keyed by the option *index*, so a stale copy is
    # not a cosmetic issue: categories appended after the cached rule count fall
    # back to bare grey squares. Serve the stylesheet under a content hash so a
    # rewrite changes the URL and the browser/CDN cannot keep the old one.
    icons_css = TARGET / "sidebar-icons.css"
    if icons_css.is_file():
        digest = hashlib.md5(icons_css.read_bytes()).hexdigest()[:8]
        fingerprint = TARGET / f"sidebar-icons.{digest}.css"
        shutil.copyfile(icons_css, fingerprint)
        for stale in TARGET.glob("sidebar-icons.*.css"):
            if stale.name != fingerprint.name:
                stale.unlink()

    # #198: brand SVGs (hero wordmark + sidebar logos) are also served from
    # /app/static/ and were the last un-fingerprinted assets. After a rename
    # (AI工具集 → AI资源库) the CDN kept serving the old bytes long after every
    # other asset refreshed. Fingerprint them the same way as the icon CSS so
    # a content change always changes the URL and busts the browser/CDN cache.
    for name in BRAND_SVGS:
        brand = TARGET / name
        if not brand.is_file():
            continue
        digest = hashlib.md5(brand.read_bytes()).hexdigest()[:8]
        stem, ext = name.rsplit(".", 1)
        fingerprint = TARGET / f"{stem}.{digest}.{ext}"
        shutil.copyfile(brand, fingerprint)
        for stale in TARGET.glob(f"{stem}.*.{ext}"):
            if stale.name != fingerprint.name:
                stale.unlink()

    return copied, skipped


def check() -> int:
    problems: list[str] = []
    if not ICON_TARGET.is_dir():
        return 1
    seen: set[str] = set()
    for path in sorted(SOURCE_ICONS.iterdir(), key=lambda p: p.name.lower()):
        if not path.is_file() or path.suffix.lower() not in RASTER_EXTS | SVG_EXTS:
            continue
        stem = path.stem.lower()
        if stem in seen:
            continue
        seen.add(stem)
        expected = ICON_TARGET / (f"{stem}.svg" if path.suffix.lower() in SVG_EXTS else f"{stem}.webp")
        if not expected.is_file():
            problems.append(str(expected.relative_to(ROOT)))
    for name in ("blury-shape-bg-light.png", "blury-shape-bg-dark.png", "sidebar-icons.css", "logo-remix.svg"):
        if not (TARGET / name).is_file():
            problems.append(f"static/{name}")
    icons_css = TARGET / "sidebar-icons.css"
    if icons_css.is_file():
        digest = hashlib.md5(icons_css.read_bytes()).hexdigest()[:8]
        if not (TARGET / f"sidebar-icons.{digest}.css").is_file():
            problems.append(f"static/sidebar-icons.{digest}.css")
    for name in BRAND_SVGS:
        brand = TARGET / name
        if brand.is_file():
            digest = hashlib.md5(brand.read_bytes()).hexdigest()[:8]
            stem, ext = name.rsplit(".", 1)
            if not (TARGET / f"{stem}.{digest}.{ext}").is_file():
                problems.append(f"static/{stem}.{digest}.{ext}")
    if problems:
        print("Missing static assets:")
        for item in problems[:20]:
            print(" -", item)
        print(f"({len(problems)} total) run: python scripts/build_static_icons.py")
        return 1
    print("static assets OK")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true", help="verify generated assets exist")
    args = parser.parse_args()
    if args.check:
        return check()
    copied, skipped = build()
    print(f"static assets built: {copied} icons, {skipped} stem collisions")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
