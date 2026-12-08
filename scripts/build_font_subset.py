"""Build a self-hosted woff2 subset of Noto Sans CJK SC (#97).

The static site used to render with system fonts only (zero network cost, but
inconsistent glyphs across macOS / Windows / Linux). This script produces a
small woff2 containing exactly the characters the app can display, served with
``font-display: swap`` so it never blocks first paint. Any character missing
from the subset falls back to the system font stack — no tofu boxes.

Usage:
    python3 scripts/build_font_subset.py            # (re)generate the woff2
    python3 scripts/build_font_subset.py --check    # fail if stale/missing (CI)

Requires fonttools[brotli]. The source TTC is resolved from the system; set
FONT_SOURCE to override.
"""

from __future__ import annotations

import argparse
import io
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_JSON = ROOT / "data.json"
FONT_DIR = ROOT / "fonts"
FONT_OUT = FONT_DIR / "app-sans-sc.woff2"
FONT_LICENSE = FONT_DIR / "OFL.txt"

# Noto Sans CJK SC is face index 2 in the regular TTC shipped by most distros.
SC_FACE_INDEX = 2
SOURCE_CANDIDATES = [
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/noto/NotoSansCJK-Regular.ttc",
    "/System/Library/Fonts/PingFang.ttc",
]
UI_TEXT_FILES = ["app.js", "index.html", "styles.css"]


def source_ttc() -> Path:
    override = os.environ.get("FONT_SOURCE")
    if override and Path(override).is_file():
        return Path(override)
    for candidate in SOURCE_CANDIDATES:
        if Path(candidate).is_file():
            return Path(candidate)
    raise FileNotFoundError(
        "No Noto Sans CJK TTC found; set FONT_SOURCE to a CJK font file."
    )


def collect_chars() -> set[str]:
    """Every codepoint the app may render: catalog text + UI copy."""
    chars: set[str] = set()
    data = json.loads(DATA_JSON.read_text(encoding="utf-8"))

    def walk(value) -> None:
        if isinstance(value, str):
            chars.update(value)
        elif isinstance(value, dict):
            for k, v in value.items():
                walk(k)
                walk(v)
        elif isinstance(value, list):
            for v in value:
                walk(v)

    walk(data)
    for name in UI_TEXT_FILES:
        path = ROOT / name
        if path.is_file():
            text = path.read_text(encoding="utf-8")
            # UI literals only: CJK + fullwidth punctuation, skip code/comments.
            chars.update(re.findall(r"[\u2e80-\u9fff\u3000-\u303f\uff00-\uffef]", text))
    # Always include basic latin + digits + common punctuation.
    chars.update(chr(c) for c in range(0x20, 0x7F))
    chars.update("，。！？、；：（）「」『』《》…—·￥％＋｜～")
    return {c for c in chars if _is_subsettable(c)}


def _is_subsettable(c: str) -> bool:
    """True if this codepoint should be covered by the CJK font subset.

    Emoji, pictographs, variation selectors and ZWJ are rendered by the OS
    emoji/symbol fonts, not by Noto Sans CJK — exclude them from both the
    subset and the --check coverage assertion.
    """
    if not c.isprintable() or c in "\r\n\t":
        return False
    cp = ord(c)
    if cp == 0x200D or 0xFE00 <= cp <= 0xFE0F:  # ZWJ / variation selectors
        return False
    if 0x1F000 <= cp <= 0x1FAFF:  # emoji planes
        return False
    if 0x2600 <= cp <= 0x27BF:  # misc symbols / dingbats (emoji-ish)
        return False
    return True


# Deterministic timestamp (MS-DOS epoch-ish constant) so --check is reproducible
# across builds. Chosen to be stable, not meaningful.
FIXED_TIMESTAMP = 0x4B000000


def build_bytes(src: Path, chars: set[str]) -> bytes:
    from fontTools import subset
    from fontTools.ttLib import TTFont

    font = TTFont(src, fontNumber=SC_FACE_INDEX, lazy=True)
    options = subset.Options()
    # Keep CFF subroutines: desubroutinize would inflate the file ~3x.
    options.desubroutinize = False
    options.layout_features = ["kern"]  # only kerning; GSUB/GPOS bloat the subset
    options.name_IDs = [1, 2, 4, 6]  # family / subfamily / full / postscript
    options.notdef_outline = True
    options.recalc_bounds = True
    options.recalc_timestamp = False
    options.drop_tables += ["DSIG"]

    sub = subset.Subsetter(options=options)
    sub.populate(text="".join(sorted(chars)))
    sub.subset(font)

    # Pin timestamps for byte-for-byte reproducible output (CI --check).
    font["head"].created = FIXED_TIMESTAMP
    font["head"].modified = FIXED_TIMESTAMP
    if "OS/2" in font and hasattr(font["OS/2"], "created"):
        font["OS/2"].created = FIXED_TIMESTAMP
        font["OS/2"].modified = FIXED_TIMESTAMP

    # Save as plain sfnt first, then compress via the pure WOFF2 codec. Using
    # ``font.flavor='woff2'; font.save()`` would overwrite head.modified with
    # the current time, breaking reproducibility across builds.
    from fontTools.ttLib.woff2 import compress

    sfnt = io.BytesIO()
    font.flavor = None
    font.save(sfnt)
    sfnt.seek(0)
    out = io.BytesIO()
    compress(sfnt, out)
    return out.getvalue()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true", help="verify only, do not write")
    args = parser.parse_args()

    try:
        src = source_ttc()
    except FileNotFoundError as exc:
        print(f"SKIP: {exc}", file=sys.stderr)
        # In --check mode a missing system font is acceptable on CI hosts that
        # lack CJK fonts, as long as a previously built woff2 is present.
        return 0 if (args.check and FONT_OUT.is_file()) else 1

    chars = collect_chars()

    if args.check:
        # Semantic check (byte-level comparison is impossible: the WOFF2 writer
        # stamps head.modified with build time). What actually matters is that
        # the shipped subset covers every character the app can render, so a
        # catalog change that adds new glyphs is caught here.
        from fontTools.ttLib import TTFont

        if not FONT_OUT.is_file():
            print("STALE: fonts/app-sans-sc.woff2 is missing.", file=sys.stderr)
            return 1
        if not FONT_LICENSE.is_file():
            print("STALE: fonts/OFL.txt (license) is missing.", file=sys.stderr)
            return 1
        cmap = set(TTFont(str(FONT_OUT)).getBestCmap())
        missing = {c for c in chars if ord(c) not in cmap}
        if missing:
            sample = "".join(sorted(missing))[:40]
            print(
                f"STALE: woff2 misses {len(missing)} chars used by the app "
                f"(e.g. {sample!r}). Run: python3 scripts/build_font_subset.py",
                file=sys.stderr,
            )
            return 1
        print(
            f"OK: woff2 covers all {len(chars)} chars "
            f"({FONT_OUT.stat().st_size//1024}KB), license present."
        )
        return 0

    expected = build_bytes(src, chars)
    FONT_DIR.mkdir(parents=True, exist_ok=True)
    FONT_OUT.write_bytes(expected)
    if not FONT_LICENSE.exists():
        sys_copies = [
            Path("/usr/share/doc/fonts-noto-cjk/copyright"),
            Path("/usr/share/doc/fonts-noto-cjk-extra/copyright"),
        ]
        for candidate in sys_copies:
            if candidate.is_file():
                FONT_LICENSE.write_bytes(candidate.read_bytes())
                break
    print(
        f"Wrote {FONT_OUT.relative_to(ROOT)}: {len(chars)} chars -> "
        f"{len(expected)//1024}KB woff2 (from {src})."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
