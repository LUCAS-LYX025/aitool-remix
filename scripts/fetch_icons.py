"""Fetch local icons for entries that have none.

For every card without a local icon, download one from icon.horse and store it
as ``icons/<host-slug>.png`` so the generic host->slug mapping in
``specific_icon_override`` picks it up without any code change.

Usage:
    python3 scripts/fetch_icons.py            # fetch icons for missing entries
    python3 scripts/fetch_icons.py --dry-run  # list what would be fetched

A response is only accepted when it looks like a real image (magic bytes +
minimum size); failures are reported and simply leave the entry on the online
favicon fallback chain.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ICON_DIR = ROOT / "icons"
DATA = ROOT / "data.json"

SECTIONS = ["aiTools", "aiResources", "techResources", "testTools", "learningSites",
            "devResources", "archResources", "opsResources",
            "embeddedResources", "securityResources", "dataAiResources", "mobileNetworkResources"]
UA = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Chrome/126"}


def host_slug(url: str) -> str:
    from urllib.parse import urlparse

    host = urlparse(url).netloc.lower()
    if host.startswith("www."):
        host = host[4:]
    return re.sub(r"[^a-z0-9]+", "-", host).strip("-")


def looks_like_image(raw: bytes) -> bool:
    if len(raw) < 500:
        return False
    if raw[:8] == b"\x89PNG\r\n\x1a\n":
        return True
    if raw[:3] == b"GIF" or raw[:2] == b"\xff\xd8" or raw[:4] == b"RIFF":
        return True
    return raw[:4] == b"<svg" or b"<svg" in raw[:512]


def local_stems() -> set[str]:
    return {p.stem.lower() for p in ICON_DIR.iterdir() if p.is_file()} if ICON_DIR.exists() else set()


def entry_local_hit(item: dict, stems: set[str], overrides: dict[str, str]) -> bool:
    from urllib.parse import urlparse

    host = urlparse(item.get("url", "")).netloc.lower()
    base = host[4:] if host.startswith("www.") else host
    slug = re.sub(r"[^a-z0-9]+", "-", base).strip("-")
    if slug and slug in stems:
        return True
    mapped = overrides.get(str(item.get("name", "")).strip(), "")
    return bool(mapped) and mapped in stems


def fetch(host: str, dest: Path) -> str:
    url = f"https://icon.horse/icon/{host}"
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=15) as resp:
        raw = resp.read()
    if not looks_like_image(raw):
        return "not-an-image"
    dest.write_bytes(raw)
    return f"ok {len(raw)}B"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    d = json.loads(DATA.read_text(encoding="utf-8"))
    stems = local_stems()
    overrides = {}
    ovp = ICON_DIR / "name_overrides.json"
    if ovp.exists():
        overrides = {str(k).strip(): str(v).strip().lower() for k, v in json.loads(ovp.read_text(encoding="utf-8")).items()}

    targets: dict[str, str] = {}
    for section in SECTIONS:
        for item in d.get(section, []):
            if entry_local_hit(item, stems, overrides):
                continue
            url = str(item.get("url", "")).strip()
            slug = host_slug(url)
            if slug and slug not in targets:
                targets[slug] = item.get("name", url)

    print(f"{len(targets)} entries without a local icon")
    if args.dry_run:
        for slug, name in sorted(targets.items(), key=lambda x: x[1]):
            print(f"  {name} -> icons/{slug}.png")
        return 0

    def work(kv: tuple[str, str]) -> tuple[str, str, str]:
        slug, name = kv
        dest = ICON_DIR / f"{slug}.png"
        try:
            return slug, name, fetch(host_slug_rev(slug), dest)
        except Exception as exc:  # noqa: BLE001
            return slug, name, f"fail:{type(exc).__name__}"

    # icon.horse wants the bare host; slug keeps the same alphabet so reverse it.
    def host_slug_rev(slug: str) -> str:
        return slug.replace("-", ".")

    ok = fail = 0
    with ThreadPoolExecutor(max_workers=8) as ex:
        for slug, name, status in ex.map(work, list(targets.items())):
            if status.startswith("ok"):
                ok += 1
                print(f"  ✓ {name} -> {slug}.png ({status})")
            else:
                fail += 1
                print(f"  ✗ {name}: {status}")
    print(f"done: {ok} fetched, {fail} skipped/failed — rerun validate_data.py to confirm coverage")
    return 0


if __name__ == "__main__":
    sys.exit(main())
